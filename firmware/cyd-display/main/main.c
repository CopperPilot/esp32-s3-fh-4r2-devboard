/*
 * CYD LLM display + touch controls  -  ESP32-2432S032C (3.2" 320x240 ST7789, GT911)
 *
 * Shows the story streamed by the ESP32-S3 and lets you control it by touch:
 *   - Settings: creativity (temperature), story length, auto stories on/off
 *   - New: start a new story right now
 *   - Prompt: type the start of a story on an on-screen keyboard
 *
 * Wiring (connector P3 on the CYD):
 *   S3 GPIO17 (TX) -> CYD IO35 (RX)    story text  S3 -> CYD
 *   CYD IO22 (TX)  -> S3 GPIO18 (RX)   commands    CYD -> S3
 *   GND            -> GND
 *
 * S3 -> CYD protocol:
 *   0x01 <text> '\n'   status line
 *   0x02               new story starts
 *   printable / '\n'   story text
 *   0x03 <tok/s> '\n'  story finished
 * CYD -> S3 protocol (text lines):
 *   "T0.9"  temperature      "L256"  story length (tokens)
 *   "A1"    auto stories on  "A0"    off
 *   "N"     new story now    "P<text>" new story starting with <text>
 */
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "driver/uart.h"
#include "driver/i2c_master.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_vendor.h"
#include "esp_lcd_panel_ops.h"
#include "esp_heap_caps.h"
#include "esp_log.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "font10x20.h"

static const char *TAG = "CYD";

/* ---------------- Board pins (ESP32-2432S032C) ---------------- */
#define LCD_HOST SPI2_HOST
#define PIN_LCD_SCLK 14
#define PIN_LCD_MOSI 13
#define PIN_LCD_MISO 12
#define PIN_LCD_CS 15
#define PIN_LCD_DC 2
#define PIN_LCD_BL 27
#define LCD_PCLK_HZ (24 * 1000 * 1000)

#define PIN_TP_SDA 33
#define PIN_TP_SCL 32
#define PIN_TP_RST 25
#define PIN_TP_INT 21

#define LINK_UART UART_NUM_2
#define PIN_LINK_RX 35 /* P3, input-only: text from the S3 */
#define PIN_LINK_TX 22 /* P3: commands to the S3 */
#define LINK_BAUD 115200

/* ---------------- Orientation / colour knobs ----------------
 * Picture upside down?        LCD_ROTATE_180 1   (touch follows automatically)
 * Touch left/right reversed?  TOUCH_FLIP_X 1
 * Touch up/down reversed?     TOUCH_FLIP_Y 1
 * Light background?           LCD_INVERT 0
 * Red and blue swapped?       LCD_BGR 1                                    */
#define LCD_ROTATE_180 0
#define TOUCH_FLIP_X 0
#define TOUCH_FLIP_Y 0
#define LCD_INVERT 1
#define LCD_BGR 0

#define SCR_W 320
#define SCR_H 240

/* ---------------- Layout ---------------- */
#define HEADER_H 24
#define BAR_H 40
#define TEXT_X 5
#define TEXT_Y (HEADER_H + 4)
#define COLS ((SCR_W - 2 * TEXT_X) / FONT_W)                 /* 31 */
#define ROWS ((SCR_H - HEADER_H - BAR_H - 6) / FONT_H)      /* 8  */
#define BUF_H 60 /* tallest strip we render at once */

/* RGB565 colours */
#define RGB(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))
#define C_BG RGB(10, 12, 20)
#define C_TEXT RGB(235, 235, 225)
#define C_HDR_BG RGB(255, 196, 0)
#define C_HDR_FG RGB(20, 20, 20)
#define C_BTN RGB(40, 46, 66)
#define C_BTN_FG RGB(230, 235, 245)
#define C_BTN_HI RGB(255, 196, 0)
#define C_BTN_HI_FG RGB(20, 20, 20)
#define C_ACCENT RGB(110, 220, 255)
#define C_GO RGB(30, 140, 80)
#define C_STOP RGB(150, 50, 50)
#define C_HINT RGB(140, 140, 150)
#define C_FIELD RGB(24, 28, 42)

/* ---------------- State ---------------- */
typedef enum { SCR_STORY, SCR_SETTINGS, SCR_PROMPT } screen_t;
static screen_t screen = SCR_STORY;

static esp_lcd_panel_handle_t panel;
static SemaphoreHandle_t flush_done;
static uint16_t *fb; /* SCR_W x BUF_H render buffer */
static int fb_w, fb_h;

static char grid[ROWS][COLS + 1];
static int cur_row, cur_col;
static int story_num;
static char status_text[40] = "waiting for S3";
static char speed_text[16] = "";

/* settings (saved in NVS) */
static int temp10 = 10;        /* temperature x10, 0..15 */
static int len_idx = 2;        /* index into LENGTHS */
static int auto_on = 1;
static const int LENGTHS[] = {64, 128, 256, 512};
#define N_LENGTHS 4

/* prompt editor */
#define PROMPT_MAX 60
static char prompt[PROMPT_MAX + 1];
static int shift_on = 1; /* first letter capital */

/* touch */
static i2c_master_dev_handle_t tp_dev;
static bool tp_ok;
static int tp_xmax = 240, tp_ymax = 320;
static int last_tx = -1, last_ty = -1;

/* ===================================================================== */
/*                         Rendering primitives                          */
/* ===================================================================== */
static bool on_flush_done(esp_lcd_panel_io_handle_t io, esp_lcd_panel_io_event_data_t *e, void *ctx)
{
    BaseType_t woken = pdFALSE;
    xSemaphoreGiveFromISR(flush_done, &woken);
    return woken == pdTRUE;
}

static inline uint16_t swap16(uint16_t c) { return (c >> 8) | (c << 8); }

static uint16_t blend(uint16_t fg, uint16_t bg, int a /*0..15*/)
{
    int fr = fg >> 11, fgc = (fg >> 5) & 0x3F, fb_ = fg & 0x1F;
    int br = bg >> 11, bgc = (bg >> 5) & 0x3F, bb = bg & 0x1F;
    int r = br + (fr - br) * a / 15;
    int g = bgc + (fgc - bgc) * a / 15;
    int b = bb + (fb_ - bb) * a / 15;
    return (uint16_t)((r << 11) | (g << 5) | b);
}

static void r_begin(int w, int h, uint16_t bg)
{
    fb_w = w;
    fb_h = h;
    uint16_t c = swap16(bg);
    for (int i = 0; i < w * h; i++)
        fb[i] = c;
}

static void r_rect(int x, int y, int w, int h, uint16_t col)
{
    uint16_t c = swap16(col);
    for (int yy = y; yy < y + h; yy++)
    {
        if (yy < 0 || yy >= fb_h)
            continue;
        for (int xx = x; xx < x + w; xx++)
            if (xx >= 0 && xx < fb_w)
                fb[yy * fb_w + xx] = c;
    }
}

/* text drawn over a known solid background colour (for antialiasing) */
static void r_text(int tx, int ty, const char *text, uint16_t fg, uint16_t bg)
{
    uint16_t pal[16];
    for (int i = 0; i < 16; i++)
        pal[i] = swap16(blend(fg, bg, i));
    for (int n = 0; text && text[n]; n++)
    {
        unsigned char c = text[n];
        if (c < FONT_FIRST || c > FONT_LAST)
            c = '?';
        const uint8_t *g = font10x20[c - FONT_FIRST];
        int cx = tx + n * FONT_W;
        if (cx + FONT_W > fb_w)
            break;
        for (int py = 0; py < FONT_H; py++)
        {
            int yy = ty + py;
            if (yy < 0 || yy >= fb_h)
                continue;
            for (int px = 0; px < FONT_W; px++)
            {
                int idx = py * FONT_W + px;
                uint8_t byte = g[idx >> 1];
                int a = (idx & 1) ? (byte & 0x0F) : (byte >> 4);
                if (a && cx + px >= 0)
                    fb[yy * fb_w + cx + px] = pal[a];
            }
        }
    }
}

static void r_text_center(int x, int y, int w, int h, const char *text, uint16_t fg, uint16_t bg)
{
    int tw = strlen(text) * FONT_W;
    r_text(x + (w - tw) / 2, y + (h - FONT_H) / 2, text, fg, bg);
}

static void r_flush(int x, int y)
{
    esp_lcd_panel_draw_bitmap(panel, x, y, x + fb_w, y + fb_h, fb);
    xSemaphoreTake(flush_done, portMAX_DELAY);
}

/* a button drawn into the current buffer, coordinates relative to it */
static void r_button(int x, int y, int w, int h, const char *label, uint16_t bg, uint16_t fg)
{
    r_rect(x + 1, y + 1, w - 2, h - 2, bg);
    r_text_center(x, y, w, h, label, fg, bg);
}

/* ===================================================================== */
/*                              Story screen                             */
/* ===================================================================== */
static void draw_header(void)
{
    r_begin(SCR_W, HEADER_H, C_HDR_BG);
    char buf[COLS + 1];
    if (screen == SCR_SETTINGS)
    {
        snprintf(buf, sizeof(buf), "Settings");
        r_text(TEXT_X, 2, buf, C_HDR_FG, C_HDR_BG);
        if (last_tx >= 0)
        {
            char t[20];
            snprintf(t, sizeof(t), "touch %d,%d", last_tx, last_ty);
            r_text(SCR_W - TEXT_X - strlen(t) * FONT_W, 2, t, C_HDR_FG, C_HDR_BG);
        }
    }
    else if (screen == SCR_PROMPT)
    {
        r_text(TEXT_X, 2, "Start your story:", C_HDR_FG, C_HDR_BG);
    }
    else
    {
        int right_len = strlen(speed_text);
        int max_left = COLS - right_len - (right_len ? 1 : 0);
        snprintf(buf, sizeof(buf), "%.*s", max_left, status_text);
        r_text(TEXT_X, 2, buf, C_HDR_FG, C_HDR_BG);
        if (right_len)
            r_text(SCR_W - TEXT_X - right_len * FONT_W, 2, speed_text, C_HDR_FG, C_HDR_BG);
    }
    r_flush(0, 0);
}

static void draw_row(int r)
{
    if (screen != SCR_STORY)
        return;
    r_begin(SCR_W, FONT_H, C_BG);
    r_text(TEXT_X, 0, grid[r], C_TEXT, C_BG);
    r_flush(0, TEXT_Y + r * FONT_H);
}

/* story-screen buttons */
#define BTN_Y (SCR_H - BAR_H)
static const struct { int x, w; const char *label; } bar_btns[3] = {
    {0, 107, "Settings"}, {107, 106, "New"}, {213, 107, "Prompt"}};

static void draw_bar(int pressed)
{
    r_begin(SCR_W, BAR_H, C_BG);
    for (int i = 0; i < 3; i++)
    {
        bool hi = (i == pressed);
        r_button(bar_btns[i].x + 2, 3, bar_btns[i].w - 4, BAR_H - 5, bar_btns[i].label,
                 hi ? C_BTN_HI : C_BTN, hi ? C_BTN_HI_FG : C_BTN_FG);
    }
    r_flush(0, BTN_Y);
}

static void draw_story_screen(void)
{
    draw_header();
    /* gap between header and text */
    r_begin(SCR_W, TEXT_Y - HEADER_H, C_BG);
    r_flush(0, HEADER_H);
    for (int r = 0; r < ROWS; r++)
        draw_row(r);
    int bottom = TEXT_Y + ROWS * FONT_H;
    if (BTN_Y > bottom)
    {
        r_begin(SCR_W, BTN_Y - bottom, C_BG);
        r_flush(0, bottom);
    }
    draw_bar(-1);
}

static void clear_story(void)
{
    memset(grid, 0, sizeof(grid));
    cur_row = cur_col = 0;
    for (int r = 0; r < ROWS; r++)
        draw_row(r);
}

static void new_line(void)
{
    cur_col = 0;
    cur_row++;
    if (cur_row >= ROWS)
    {
        memmove(grid[0], grid[1], sizeof(grid[0]) * (ROWS - 1));
        memset(grid[ROWS - 1], 0, sizeof(grid[0]));
        cur_row = ROWS - 1;
        for (int r = 0; r < ROWS; r++)
            draw_row(r);
    }
}

static void put_char(char c)
{
    if (c == '\r')
        return;
    if (c == '\n')
    {
        if (cur_col > 0)
            new_line();
        return;
    }
    if (c == ' ' && cur_col == 0)
        return;
    if (cur_col >= COLS)
    {
        if (c == ' ')
        {
            new_line();
            return;
        }
        char *line = grid[cur_row];
        char *sp = strrchr(line, ' ');
        char carry[COLS + 1] = {0};
        if (sp && sp != line)
        {
            strcpy(carry, sp + 1);
            *sp = '\0';
        }
        draw_row(cur_row);
        new_line();
        strcpy(grid[cur_row], carry);
        cur_col = strlen(carry);
    }
    grid[cur_row][cur_col++] = c;
    grid[cur_row][cur_col] = '\0';
    draw_row(cur_row);
}

static void show_idle_hint(void)
{
    const char *lines[] = {
        "Waiting for the ESP32-S3...",
        "",
        "Wiring (P3 connector):",
        " S3 GPIO17 -> CYD IO35",
        " CYD IO22  -> S3 GPIO18",
        " GND       -> GND",
    };
    for (int i = 0; i < 6 && i < ROWS; i++)
        strncpy(grid[i], lines[i], COLS);
    for (int r = 0; r < ROWS; r++)
        draw_row(r);
    memset(grid, 0, sizeof(grid));
    cur_row = cur_col = 0;
}

/* ===================================================================== */
/*                            Link to the S3                             */
/* ===================================================================== */
static void link_send(const char *line)
{
    uart_write_bytes(LINK_UART, line, strlen(line));
    uart_write_bytes(LINK_UART, "\n", 1);
    ESP_LOGI(TAG, "-> S3: %s", line);
}

static void send_settings(void)
{
    char b[16];
    snprintf(b, sizeof(b), "T%d.%d", temp10 / 10, temp10 % 10);
    link_send(b);
    snprintf(b, sizeof(b), "L%d", LENGTHS[len_idx]);
    link_send(b);
    link_send(auto_on ? "A1" : "A0");
}

/* ===================================================================== */
/*                               Settings                                */
/* ===================================================================== */
static void settings_load(void)
{
    nvs_handle_t h;
    if (nvs_open("llm", NVS_READONLY, &h) != ESP_OK)
        return;
    uint8_t v;
    if (nvs_get_u8(h, "temp10", &v) == ESP_OK && v <= 15) temp10 = v;
    if (nvs_get_u8(h, "len", &v) == ESP_OK && v < N_LENGTHS) len_idx = v;
    if (nvs_get_u8(h, "auto", &v) == ESP_OK) auto_on = v ? 1 : 0;
    nvs_close(h);
}

static void settings_save(void)
{
    nvs_handle_t h;
    if (nvs_open("llm", NVS_READWRITE, &h) != ESP_OK)
        return;
    nvs_set_u8(h, "temp10", temp10);
    nvs_set_u8(h, "len", len_idx);
    nvs_set_u8(h, "auto", auto_on);
    nvs_commit(h);
    nvs_close(h);
}

/* settings screen geometry: 3 rows of 50px starting at y=30 */
#define SET_ROW_Y(i) (30 + (i) * 52)
#define SET_ROW_H 46
enum { SB_TEMP_DN, SB_TEMP_UP, SB_LEN_DN, SB_LEN_UP, SB_AUTO, SB_DONE, SB_COUNT };

static void draw_settings_row(int row, int pressed)
{
    r_begin(SCR_W, SET_ROW_H, C_BG);
    char val[24];
    const char *label;
    const char *hint;
    if (row == 0)
    {
        label = "Creativity";
        snprintf(val, sizeof(val), "%d.%d", temp10 / 10, temp10 % 10);
        hint = temp10 == 0 ? "same every time" : temp10 < 8 ? "careful" : temp10 <= 10 ? "normal" : "wild";
    }
    else if (row == 1)
    {
        label = "Length";
        snprintf(val, sizeof(val), "%d", LENGTHS[len_idx]);
        hint = "tokens";
    }
    else
    {
        label = "Auto stories";
        snprintf(val, sizeof(val), "%s", auto_on ? "ON" : "OFF");
        hint = auto_on ? "new one every 8s" : "only when asked";
    }
    r_text(TEXT_X, 2, label, C_TEXT, C_BG);
    r_text(TEXT_X, 24, hint, C_HINT, C_BG);
    if (row < 2)
    {
        int dn = row == 0 ? SB_TEMP_DN : SB_LEN_DN;
        r_button(170, 2, 46, 42, "-", pressed == dn ? C_BTN_HI : C_BTN, pressed == dn ? C_BTN_HI_FG : C_BTN_FG);
        r_text_center(216, 2, 50, 42, val, C_ACCENT, C_BG);
        r_button(266, 2, 46, 42, "+", pressed == dn + 1 ? C_BTN_HI : C_BTN, pressed == dn + 1 ? C_BTN_HI_FG : C_BTN_FG);
    }
    else
    {
        bool hi = pressed == SB_AUTO;
        r_button(170, 2, 142, 42, val, hi ? C_BTN_HI : (auto_on ? C_GO : C_STOP), hi ? C_BTN_HI_FG : C_BTN_FG);
    }
    r_flush(0, SET_ROW_Y(row));
}

static void draw_settings_done(int pressed)
{
    r_begin(SCR_W, BAR_H, C_BG);
    bool hi = pressed == SB_DONE;
    r_button(2, 3, SCR_W - 4, BAR_H - 5, "Done", hi ? C_BTN_HI : C_GO, hi ? C_BTN_HI_FG : C_BTN_FG);
    r_flush(0, BTN_Y);
}

static void draw_settings_screen(void)
{
    draw_header();
    r_begin(SCR_W, SET_ROW_Y(0) - HEADER_H, C_BG);
    r_flush(0, HEADER_H);
    for (int i = 0; i < 3; i++)
    {
        draw_settings_row(i, -1);
        int gap_y = SET_ROW_Y(i) + SET_ROW_H;
        int gap_h = (i < 2 ? SET_ROW_Y(i + 1) : BTN_Y) - gap_y;
        if (gap_h > 0)
        {
            r_begin(SCR_W, gap_h, C_BG);
            r_flush(0, gap_y);
        }
    }
    draw_settings_done(-1);
}

static int settings_hit(int x, int y)
{
    if (y >= BTN_Y)
        return SB_DONE;
    for (int row = 0; row < 3; row++)
    {
        int ry = SET_ROW_Y(row);
        if (y < ry || y >= ry + SET_ROW_H)
            continue;
        if (row == 2)
            return x >= 160 ? SB_AUTO : -1;
        if (x >= 160 && x < 216)
            return row == 0 ? SB_TEMP_DN : SB_LEN_DN;
        if (x >= 262)
            return row == 0 ? SB_TEMP_UP : SB_LEN_UP;
    }
    return -1;
}

static int settings_row_of(int b)
{
    return (b == SB_TEMP_DN || b == SB_TEMP_UP) ? 0 : (b == SB_LEN_DN || b == SB_LEN_UP) ? 1 : 2;
}

/* ===================================================================== */
/*                            Prompt keyboard                            */
/* ===================================================================== */
#define FIELD_Y HEADER_H
#define FIELD_H 54
#define KB_Y (FIELD_Y + FIELD_H + 2)
#define KEY_H 38
static const char *KB_ROWS[3] = {"qwertyuiop", "asdfghjkl\b", "\x01zxcvbnm,."};
enum { K_SHIFT = 1, K_DEL = '\b', K_CANCEL = 0x10, K_SPACE = ' ', K_SEND = 0x11 };

typedef struct
{
    int x, y, w, h;
    int code;
} key_t_;

static int kb_keys(key_t_ *keys)
{
    int n = 0;
    for (int r = 0; r < 3; r++)
        for (int c = 0; c < 10; c++)
            keys[n++] = (key_t_){c * 32, KB_Y + r * KEY_H, 32, KEY_H, KB_ROWS[r][c]};
    int y = KB_Y + 3 * KEY_H;
    keys[n++] = (key_t_){0, y, 80, SCR_H - y, K_CANCEL};
    keys[n++] = (key_t_){80, y, 160, SCR_H - y, K_SPACE};
    keys[n++] = (key_t_){240, y, 80, SCR_H - y, K_SEND};
    return n;
}

static void key_label(int code, char *out)
{
    switch (code)
    {
    case K_SHIFT: strcpy(out, "Aa"); break;
    case K_DEL: strcpy(out, "Del"); break;
    case K_CANCEL: strcpy(out, "Cancel"); break;
    case K_SPACE: strcpy(out, "space"); break;
    case K_SEND: strcpy(out, "Go!"); break;
    default:
        out[0] = (shift_on && code >= 'a' && code <= 'z') ? code - 32 : code;
        out[1] = 0;
    }
}

static void draw_field(void)
{
    r_begin(SCR_W, FIELD_H, C_BG);
    r_rect(2, 2, SCR_W - 4, FIELD_H - 4, C_FIELD);
    if (prompt[0] == '\0')
    {
        r_text(TEXT_X + 2, 6, "e.g. Lily found a tiny", C_HINT, C_FIELD);
        r_text(TEXT_X + 2, 27, "Empty = random story", C_HINT, C_FIELD);
    }
    else
    {
        char l1[COLS + 1] = {0}, l2[COLS + 2] = {0};
        int len = strlen(prompt);
        int per = COLS - 1;
        strncpy(l1, prompt, per);
        if (len > per)
            strncpy(l2, prompt + per, per);
        /* cursor */
        if (len < per)
            strcat(l1, "_");
        else
            strcat(l2, "_");
        r_text(TEXT_X + 2, 6, l1, C_TEXT, C_FIELD);
        r_text(TEXT_X + 2, 27, l2, C_TEXT, C_FIELD);
    }
    r_flush(0, FIELD_Y);
}

static void draw_kb_row(int row, int pressed_code)
{
    key_t_ keys[40];
    int n = kb_keys(keys);
    int y0 = KB_Y + row * KEY_H;
    int h = row < 3 ? KEY_H : SCR_H - y0;
    r_begin(SCR_W, h, C_BG);
    for (int i = 0; i < n; i++)
    {
        if (keys[i].y != y0)
            continue;
        char lab[8];
        key_label(keys[i].code, lab);
        uint16_t bg = C_BTN, fg = C_BTN_FG;
        if (keys[i].code == K_SEND) bg = C_GO;
        if (keys[i].code == K_CANCEL) bg = C_STOP;
        if (keys[i].code == K_SHIFT && shift_on) { bg = C_ACCENT; fg = C_HDR_FG; }
        if (keys[i].code == pressed_code) { bg = C_BTN_HI; fg = C_BTN_HI_FG; }
        r_button(keys[i].x, 0, keys[i].w, keys[i].h, lab, bg, fg);
    }
    r_flush(0, y0);
}

static void draw_prompt_screen(void)
{
    draw_header();
    draw_field();
    r_begin(SCR_W, KB_Y - FIELD_Y - FIELD_H, C_BG);
    r_flush(0, FIELD_Y + FIELD_H);
    for (int r = 0; r < 4; r++)
        draw_kb_row(r, -1);
}

static int kb_hit(int x, int y, int *row)
{
    key_t_ keys[40];
    int n = kb_keys(keys);
    for (int i = 0; i < n; i++)
        if (x >= keys[i].x && x < keys[i].x + keys[i].w && y >= keys[i].y && y < keys[i].y + keys[i].h)
        {
            *row = (keys[i].y - KB_Y) / KEY_H;
            return keys[i].code;
        }
    return -1;
}

/* ===================================================================== */
/*                        Screen switching / actions                     */
/* ===================================================================== */
static void go_screen(screen_t s)
{
    screen = s;
    if (s == SCR_STORY) draw_story_screen();
    else if (s == SCR_SETTINGS) draw_settings_screen();
    else draw_prompt_screen();
}

/* pressed: highlight only. released: perform action */
static int pressed_id = -1, pressed_row = -1;

static void on_press(int x, int y)
{
    if (screen == SCR_STORY)
    {
        if (y < BTN_Y) return;
        for (int i = 0; i < 3; i++)
            if (x >= bar_btns[i].x && x < bar_btns[i].x + bar_btns[i].w)
                pressed_id = i;
        draw_bar(pressed_id);
    }
    else if (screen == SCR_SETTINGS)
    {
        pressed_id = settings_hit(x, y);
        draw_header(); /* shows touch coordinates */
        if (pressed_id == SB_DONE) draw_settings_done(pressed_id);
        else if (pressed_id >= 0) draw_settings_row(settings_row_of(pressed_id), pressed_id);
    }
    else
    {
        pressed_id = kb_hit(x, y, &pressed_row);
        if (pressed_id >= 0) draw_kb_row(pressed_row, pressed_id);
    }
}

static void on_release(void)
{
    int id = pressed_id;
    pressed_id = -1;
    if (id < 0) return;

    if (screen == SCR_STORY)
    {
        draw_bar(-1);
        if (id == 0) go_screen(SCR_SETTINGS);
        else if (id == 1) link_send("N");
        else { prompt[0] = 0; shift_on = 1; go_screen(SCR_PROMPT); }
    }
    else if (screen == SCR_SETTINGS)
    {
        switch (id)
        {
        case SB_TEMP_DN: if (temp10 > 0) temp10--; break;
        case SB_TEMP_UP: if (temp10 < 15) temp10++; break;
        case SB_LEN_DN: if (len_idx > 0) len_idx--; break;
        case SB_LEN_UP: if (len_idx < N_LENGTHS - 1) len_idx++; break;
        case SB_AUTO: auto_on = !auto_on; break;
        case SB_DONE:
            settings_save();
            send_settings();
            go_screen(SCR_STORY);
            return;
        }
        draw_settings_row(settings_row_of(id), -1);
    }
    else
    {
        int len = strlen(prompt);
        bool redraw_kb = false;
        if (id == K_CANCEL) { go_screen(SCR_STORY); return; }
        if (id == K_SEND)
        {
            /* trim trailing spaces */
            while (len > 0 && prompt[len - 1] == ' ') prompt[--len] = 0;
            char line[PROMPT_MAX + 2];
            snprintf(line, sizeof(line), "P%s", prompt);
            go_screen(SCR_STORY);
            link_send(len ? line : "N");
            return;
        }
        if (id == K_SHIFT) { shift_on = !shift_on; redraw_kb = true; }
        else if (id == K_DEL) { if (len) prompt[len - 1] = 0; }
        else if (len < PROMPT_MAX)
        {
            if (id == ' ' && (len == 0 || prompt[len - 1] == ' ')) { /* no double spaces */ }
            else
            {
                char c = (shift_on && id >= 'a' && id <= 'z') ? id - 32 : id;
                prompt[len] = c;
                prompt[len + 1] = 0;
                if (shift_on && id >= 'a' && id <= 'z') { shift_on = 0; redraw_kb = true; }
                /* capital after a full stop */
                if (id == '.') { shift_on = 1; redraw_kb = true; }
            }
        }
        draw_field();
        if (redraw_kb)
            for (int r = 0; r < 3; r++) draw_kb_row(r, -1);
        else
            draw_kb_row(pressed_row, -1);
    }
}

/* ===================================================================== */
/*                              GT911 touch                              */
/* ===================================================================== */
static esp_err_t tp_read(uint16_t reg, uint8_t *buf, size_t len)
{
    uint8_t r[2] = {reg >> 8, reg & 0xFF};
    return i2c_master_transmit_receive(tp_dev, r, 2, buf, len, 50);
}

static esp_err_t tp_write8(uint16_t reg, uint8_t val)
{
    uint8_t w[3] = {reg >> 8, reg & 0xFF, val};
    return i2c_master_transmit(tp_dev, w, 3, 50);
}

static void touch_init(void)
{
    /* reset sequence selecting I2C address 0x5D (INT low during reset) */
    gpio_config_t io = {.pin_bit_mask = (1ULL << PIN_TP_RST) | (1ULL << PIN_TP_INT), .mode = GPIO_MODE_OUTPUT};
    gpio_config(&io);
    gpio_set_level(PIN_TP_INT, 0);
    gpio_set_level(PIN_TP_RST, 0);
    vTaskDelay(pdMS_TO_TICKS(10));
    gpio_set_level(PIN_TP_RST, 1);
    vTaskDelay(pdMS_TO_TICKS(60));
    gpio_set_direction(PIN_TP_INT, GPIO_MODE_INPUT);
    vTaskDelay(pdMS_TO_TICKS(50));

    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = PIN_TP_SDA,
        .scl_io_num = PIN_TP_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus;
    if (i2c_new_master_bus(&bus_cfg, &bus) != ESP_OK)
    {
        ESP_LOGE(TAG, "I2C bus init failed");
        return;
    }
    uint16_t addr = 0;
    if (i2c_master_probe(bus, 0x5D, 50) == ESP_OK) addr = 0x5D;
    else if (i2c_master_probe(bus, 0x14, 50) == ESP_OK) addr = 0x14;
    if (!addr)
    {
        ESP_LOGE(TAG, "GT911 not found on I2C");
        return;
    }
    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = 400000,
    };
    if (i2c_master_bus_add_device(bus, &dev_cfg, &tp_dev) != ESP_OK)
        return;

    uint8_t id[4] = {0}, res[4] = {0};
    tp_read(0x8140, id, 4);
    tp_read(0x8048, res, 4);
    int xm = res[0] | (res[1] << 8), ym = res[2] | (res[3] << 8);
    if (xm > 0 && ym > 0 && xm < 2000 && ym < 2000) { tp_xmax = xm; tp_ymax = ym; }
    ESP_LOGI(TAG, "GT911 at 0x%02X, id '%.4s', resolution %dx%d", addr, id, tp_xmax, tp_ymax);
    tp_ok = true;
}

/* returns 1 = touching (x,y set), 0 = released, -1 = no new data */
static int touch_poll(int *x, int *y)
{
    if (!tp_ok) return -1;
    uint8_t st = 0;
    if (tp_read(0x814E, &st, 1) != ESP_OK) return -1;
    if (!(st & 0x80)) return -1;
    int n = st & 0x0F;
    int ret = 0;
    if (n > 0)
    {
        uint8_t p[4];
        if (tp_read(0x8150, p, 4) == ESP_OK)
        {
            int rx = p[0] | (p[1] << 8), ry = p[2] | (p[3] << 8);
            int sx, sy;
            if (tp_xmax > tp_ymax)
            {
                /* controller already reports landscape */
                sx = rx * SCR_W / tp_xmax;
                sy = ry * SCR_H / tp_ymax;
            }
            else
            {
                /* portrait 240x320 -> landscape (matches the display rotation) */
                sx = ry * SCR_W / tp_ymax;
                sy = (SCR_H - 1) - rx * SCR_H / tp_xmax;
            }
            if (LCD_ROTATE_180 ^ TOUCH_FLIP_X) sx = SCR_W - 1 - sx;
            if (LCD_ROTATE_180 ^ TOUCH_FLIP_Y) sy = SCR_H - 1 - sy;
            if (sx < 0) sx = 0;
            if (sx >= SCR_W) sx = SCR_W - 1;
            if (sy < 0) sy = 0;
            if (sy >= SCR_H) sy = SCR_H - 1;
            *x = sx;
            *y = sy;
            ret = 1;
        }
    }
    tp_write8(0x814E, 0);
    return ret;
}

/* ===================================================================== */
/*                                 Setup                                 */
/* ===================================================================== */
static void lcd_init(void)
{
    gpio_config_t bl = {.pin_bit_mask = 1ULL << PIN_LCD_BL, .mode = GPIO_MODE_OUTPUT};
    gpio_config(&bl);
    gpio_set_level(PIN_LCD_BL, 0);

    spi_bus_config_t bus = {
        .sclk_io_num = PIN_LCD_SCLK,
        .mosi_io_num = PIN_LCD_MOSI,
        .miso_io_num = PIN_LCD_MISO,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = SCR_W * BUF_H * sizeof(uint16_t),
    };
    ESP_ERROR_CHECK(spi_bus_initialize(LCD_HOST, &bus, SPI_DMA_CH_AUTO));

    flush_done = xSemaphoreCreateBinary();
    esp_lcd_panel_io_handle_t io;
    esp_lcd_panel_io_spi_config_t io_cfg = {
        .dc_gpio_num = PIN_LCD_DC,
        .cs_gpio_num = PIN_LCD_CS,
        .pclk_hz = LCD_PCLK_HZ,
        .lcd_cmd_bits = 8,
        .lcd_param_bits = 8,
        .spi_mode = 3,
        .trans_queue_depth = 4,
        .on_color_trans_done = on_flush_done,
    };
    ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)LCD_HOST, &io_cfg, &io));

    esp_lcd_panel_dev_config_t dev = {
        .reset_gpio_num = -1,
        .rgb_ele_order = LCD_BGR ? LCD_RGB_ELEMENT_ORDER_BGR : LCD_RGB_ELEMENT_ORDER_RGB,
        .bits_per_pixel = 16,
    };
    ESP_ERROR_CHECK(esp_lcd_new_panel_st7789(io, &dev, &panel));
    ESP_ERROR_CHECK(esp_lcd_panel_reset(panel));
    ESP_ERROR_CHECK(esp_lcd_panel_init(panel));
    ESP_ERROR_CHECK(esp_lcd_panel_invert_color(panel, LCD_INVERT));
    ESP_ERROR_CHECK(esp_lcd_panel_swap_xy(panel, true));
    ESP_ERROR_CHECK(esp_lcd_panel_mirror(panel, !LCD_ROTATE_180, LCD_ROTATE_180));
    ESP_ERROR_CHECK(esp_lcd_panel_disp_on_off(panel, true));

    fb = heap_caps_malloc(SCR_W * BUF_H * sizeof(uint16_t), MALLOC_CAP_DMA);
    assert(fb);
}

static void link_init(void)
{
    const uart_config_t cfg = {
        .baud_rate = LINK_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(LINK_UART, 4096, 1024, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(LINK_UART, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(LINK_UART, PIN_LINK_TX, PIN_LINK_RX,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
}

static void set_status(const char *s)
{
    snprintf(status_text, sizeof(status_text), "%s", s);
    if (screen == SCR_STORY)
        draw_header();
}

/* ===================================================================== */
/*                               Main loop                               */
/* ===================================================================== */
void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND)
    {
        nvs_flash_erase();
        nvs_flash_init();
    }
    settings_load();

    lcd_init();
    draw_story_screen();
    show_idle_hint();
    gpio_set_level(PIN_LCD_BL, 1);
    touch_init();
    link_init();
    send_settings(); /* in case the S3 is already running */
    ESP_LOGI(TAG, "Ready: %d cols x %d rows", COLS, ROWS);

    enum { NORMAL, IN_STATUS, IN_DONE } state = NORMAL;
    char field[24];
    int flen = 0;
    uint8_t buf[128];
    bool touching = false;

    while (1)
    {
        /* ---- touch ---- */
        int tx, ty;
        int t = touch_poll(&tx, &ty);
        if (t == 1 && !touching)
        {
            touching = true;
            last_tx = tx;
            last_ty = ty;
            on_press(tx, ty);
        }
        else if (t == 0 && touching)
        {
            touching = false;
            on_release();
        }

        /* ---- text from the S3 ---- */
        int n = uart_read_bytes(LINK_UART, buf, sizeof(buf), pdMS_TO_TICKS(15));
        for (int i = 0; i < n; i++)
        {
            uint8_t b = buf[i];
            if (b == 0x01) { state = IN_STATUS; flen = 0; continue; }
            if (b == 0x03) { state = IN_DONE; flen = 0; continue; }
            if (b == 0x02)
            {
                state = NORMAL;
                story_num++;
                speed_text[0] = 0;
                set_status("writing...");
                clear_story();
                continue;
            }
            if (b >= 0x7F || (b < 0x20 && b != '\n' && b != '\r'))
                continue;

            if (state == NORMAL)
            {
                put_char((char)b);
                continue;
            }
            if (b == '\n' || flen >= (int)sizeof(field) - 1)
            {
                field[flen] = '\0';
                if (state == IN_STATUS)
                {
                    set_status(field);
                    /* the S3 just (re)booted: give it our settings */
                    if (strstr(field, "ready"))
                        send_settings();
                }
                else
                {
                    snprintf(speed_text, sizeof(speed_text), "%.5s t/s", field);
                    set_status(auto_on ? "done, next soon" : "done");
                }
                state = NORMAL;
                flen = 0;
            }
            else
            {
                field[flen++] = (char)b;
            }
        }
    }
}
