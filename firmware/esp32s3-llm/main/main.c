/*
 * ESP32-S3 LLM <-> CYD touch display
 *
 * Runs the stories260K tinyllama model (llama2.c port), streams every
 * generated word to an ESP32-2432S032C "Cheap Yellow Display", and takes
 * commands back from its touchscreen.
 *
 * Wiring:
 *   S3 GPIO17 (TX) -> CYD IO35   story text
 *   S3 GPIO18 (RX) <- CYD IO22   commands
 *   GND            -  GND
 *
 * S3 -> CYD:  0x01 <status>\n | 0x02 (new story) | text | 0x03 <tok/s>\n
 * CYD -> S3:  "T0.9" temperature, "L256" length, "A1"/"A0" auto stories,
 *             "N" new story now, "P<text>" new story starting with <text>
 */
#include <stdio.h>
#include <stdlib.h>
#include <inttypes.h>
#include <string.h>
#include "esp_spiffs.h"
#include "sdkconfig.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_random.h"
#include "driver/uart.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "llm.h"

static const char *TAG = "MAIN";

#define LINK_UART UART_NUM_1
#define MSG_STATUS 0x01
#define MSG_NEW_STORY 0x02
#define MSG_DONE 0x03
#define PROMPT_MAX 80

volatile int llm_abort = 0;

/* settings, changed from the touchscreen */
static volatile float s_temperature = 1.0f;
static volatile int s_steps = 256;
static volatile int s_auto = 1;

/* a pending request for a story (from "N" or "P") */
static SemaphoreHandle_t s_wake;     /* given when the main loop should start a story now */
static portMUX_TYPE s_lock = portMUX_INITIALIZER_UNLOCKED;
static char s_prompt[PROMPT_MAX + 1];
static volatile bool s_has_prompt = false;

/* ------------------------------------------------------------------ */
static void link_init(void)
{
    const uart_config_t cfg = {
        .baud_rate = CONFIG_LLM_LINK_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(LINK_UART, 1024, 2048, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(LINK_UART, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(LINK_UART, CONFIG_LLM_LINK_TX_GPIO, CONFIG_LLM_LINK_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    /* keep RX quiet when the CYD isn't connected */
    gpio_pullup_en(CONFIG_LLM_LINK_RX_GPIO);
    ESP_LOGI(TAG, "Display link: TX GPIO %d, RX GPIO %d @ %d baud",
             CONFIG_LLM_LINK_TX_GPIO, CONFIG_LLM_LINK_RX_GPIO, CONFIG_LLM_LINK_BAUD);
}

static void link_send_byte(uint8_t b)
{
    uart_write_bytes(LINK_UART, (const char *)&b, 1);
}

static void link_send_status(const char *text)
{
    link_send_byte(MSG_STATUS);
    uart_write_bytes(LINK_UART, text, strlen(text));
    link_send_byte('\n');
}

/* Called by llm.c for every printable piece of generated text */
void llm_token_out(const char *piece)
{
    uart_write_bytes(LINK_UART, piece, strlen(piece));
}

static void generate_complete_cb(float tk_s)
{
    char buffer[32];
    snprintf(buffer, sizeof(buffer), "%.2f", tk_s);
    link_send_byte(MSG_DONE);
    uart_write_bytes(LINK_UART, buffer, strlen(buffer));
    link_send_byte('\n');
}

/* ------------------------------------------------------------------ */
/* Commands from the touchscreen                                        */
static void handle_command(char *line)
{
    ESP_LOGI(TAG, "<- CYD: %s", line);
    switch (line[0])
    {
    case 'T':
    {
        float t = strtof(line + 1, NULL);
        if (t >= 0.0f && t <= 2.0f)
            s_temperature = t;
        break;
    }
    case 'L':
    {
        int l = atoi(line + 1);
        if (l >= 16 && l <= 1024)
            s_steps = l;
        break;
    }
    case 'A':
        s_auto = (line[1] == '1');
        if (s_auto)
            xSemaphoreGive(s_wake); /* start right away if idle */
        break;
    case 'N':
    case 'P':
        portENTER_CRITICAL(&s_lock);
        if (line[0] == 'P' && line[1])
        {
            strncpy(s_prompt, line + 1, PROMPT_MAX);
            s_prompt[PROMPT_MAX] = 0;
            s_has_prompt = true;
        }
        else
        {
            s_has_prompt = false;
        }
        portEXIT_CRITICAL(&s_lock);
        llm_abort = 1; /* stop the current story, if any */
        xSemaphoreGive(s_wake);
        break;
    default:
        break;
    }
}

static void command_task(void *arg)
{
    char line[PROMPT_MAX + 8];
    int len = 0;
    uint8_t b;
    for (;;)
    {
        if (uart_read_bytes(LINK_UART, &b, 1, portMAX_DELAY) != 1)
            continue;
        if (b == '\n' || b == '\r')
        {
            if (len > 0)
            {
                line[len] = 0;
                handle_command(line);
                len = 0;
            }
        }
        else if (b >= 0x20 && b < 0x7F && len < (int)sizeof(line) - 1)
        {
            line[len++] = (char)b;
        }
    }
}

/* ------------------------------------------------------------------ */
static void init_storage(void)
{
    ESP_LOGI(TAG, "Initializing SPIFFS");
    esp_vfs_spiffs_conf_t conf = {
        .base_path = "/data",
        .partition_label = NULL,
        .max_files = 5,
        .format_if_mount_failed = false};

    esp_err_t ret = esp_vfs_spiffs_register(&conf);
    if (ret != ESP_OK)
    {
        ESP_LOGE(TAG, "Failed to mount SPIFFS (%s)", esp_err_to_name(ret));
        link_send_status("ERROR: no model storage");
        return;
    }
    size_t total = 0, used = 0;
    if (esp_spiffs_info(NULL, &total, &used) == ESP_OK)
        ESP_LOGI(TAG, "Partition size: total: %d, used: %d", total, used);
}

void app_main(void)
{
    s_wake = xSemaphoreCreateBinary();
    link_init();
    vTaskDelay(pdMS_TO_TICKS(500)); /* give the display a moment to boot */
    link_send_status("Loading model...");
    init_storage();

    char *checkpoint_path = "/data/stories260K.bin";
    char *tokenizer_path = "/data/tok512.bin";
    float topp = 0.9f;
    unsigned long long rng_seed = esp_random();

    char prompt_buf[PROMPT_MAX + 1];
    Transformer transformer;
    build_transformer(&transformer, checkpoint_path);

    Tokenizer tokenizer;
    build_tokenizer(&tokenizer, tokenizer_path, transformer.config.vocab_size);

    Sampler sampler;
    build_sampler(&sampler, transformer.config.vocab_size, s_temperature, topp, rng_seed);

    xTaskCreate(command_task, "cmd", 4096, NULL, 5, NULL);
    link_send_status("Model ready");
    vTaskDelay(pdMS_TO_TICKS(300)); /* let the CYD send its settings */

    if (!s_auto)
    {
        link_send_status("tap New or Prompt");
        xSemaphoreTake(s_wake, portMAX_DELAY);
    }

    while (1)
    {
        /* take any pending prompt */
        char *prompt = NULL;
        portENTER_CRITICAL(&s_lock);
        if (s_has_prompt)
        {
            strcpy(prompt_buf, s_prompt);
            s_has_prompt = false;
            prompt = prompt_buf;
        }
        portEXIT_CRITICAL(&s_lock);
        xSemaphoreTake(s_wake, 0); /* clear a request we are now serving */
        llm_abort = 0;

        int steps = s_steps;
        if (steps > transformer.config.seq_len)
            steps = transformer.config.seq_len;
        sampler.temperature = s_temperature;
        ESP_LOGI(TAG, "Story: temp %.1f, %d tokens, prompt '%s'",
                 sampler.temperature, steps, prompt ? prompt : "");

        link_send_byte(MSG_NEW_STORY);
        generate(&transformer, &tokenizer, &sampler, prompt, steps, &generate_complete_cb);

        if (llm_abort)
            continue; /* interrupted by New/Prompt: start the next one now */

        if (s_auto)
        {
            /* pause, but wake early for New/Prompt */
            if (xSemaphoreTake(s_wake, pdMS_TO_TICKS(CONFIG_LLM_STORY_PAUSE_MS)) == pdTRUE || s_auto)
                continue;
        }
        /* auto stories off: wait for New/Prompt from the touchscreen */
        link_send_status("tap New or Prompt");
        xSemaphoreTake(s_wake, portMAX_DELAY);
    }
}
