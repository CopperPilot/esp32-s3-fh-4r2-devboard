# Firmware: TinyLlama on the ESP32-S3FH4R2 + CYD touchscreen

This folder contains two ESP-IDF projects that turn the ESP32-S3FH4R2 dev board into a small story-writing machine:

| Project | Runs on | What it does |
|---|---|---|
| [`esp32s3-llm/`](./esp32s3-llm) | **ESP32-S3FH4R2** (this repo's board, or any ESP32-S3 with ≥ 2 MB PSRAM) | Runs a 260K-parameter Llama-2-style model ([`llama2.c`](https://github.com/karpathy/llama2.c), `stories260K`) on both CPU cores, streams the generated story over UART and takes commands back. |
| [`cyd-display/`](./cyd-display) | **ESP32-2432S032C** ("Cheap Yellow Display", 3.2" 320×240 ST7789 + GT911 capacitive touch) | Shows the story live (word-wrapped and scrolling) and gives you touch controls: **Settings**, **New** and **Prompt** with an on-screen keyboard. |

> **Status: working on hardware.** Tested end-to-end on the ESP32-S3FH4R2 board + ESP32-2432S032C with ESP-IDF v5.5.6 (macOS): stories generate on the S3 and stream to the touchscreen at **18.8 tok/s**.

The S3 project is based on [DaveBben/esp32-llm](https://github.com/DaveBben/esp32-llm), with several fixes that it needs to run on current ESP-IDF releases (see [Fixes compared with upstream](#fixes-compared-with-upstream)).

![CYD screens: story, settings and prompt keyboard (UI mockup)](./docs/cyd-ui-mockup.png)

*Mockup of the three CYD screens: story view, settings, prompt keyboard.*

---

## Contents

- [How it fits together](#how-it-fits-together)
- [Hardware you need](#hardware-you-need)
- [Wiring](#wiring)
- [Software setup (ESP-IDF)](#software-setup-esp-idf)
- [Build and flash](#build-and-flash)
- [Using it](#using-it)
- [How it works](#how-it-works)
- [Link protocol](#link-protocol)
- [Configuration](#configuration)
- [Fixes compared with upstream](#fixes-compared-with-upstream)
- [Troubleshooting](#troubleshooting)
- [Folder layout](#folder-layout)
- [Credits](#credits)

---

## How it fits together

```mermaid
flowchart LR
    subgraph S3["ESP32-S3FH4R2 (esp32s3-llm)"]
        F["SPIFFS (flash)<br/>stories260K.bin + tok512.bin"] --> P["PSRAM (2 MB)<br/>model weights + KV cache"]
        P --> C0["Core 0: forward pass,<br/>sampling, UART"]
        P --> C1["Core 1: second half of<br/>every matmul + attention heads"]
    end
    subgraph CYD["ESP32-2432S032C (cyd-display)"]
        R["UART RX → parser"] --> L["ST7789 320×240<br/>word-wrapped story"]
        T["GT911 touch"] --> U["Settings / New / Prompt"]
    end
    C0 -- "GPIO17 → IO35<br/>story text + status" --> R
    U -- "IO22 → GPIO18<br/>commands" --> C0
```

---

## Hardware you need

- **ESP32-S3FH4R2 board.** The board in this repo, or any ESP32-S3 with **at least 2 MB of PSRAM**. The model alone is about 1 MB, plus about 650 KB of KV cache, so it will **not** run on an S3 without PSRAM.
  - Check your chip with `esptool.py --chip esp32s3 flash_id`. You want a line like `Embedded PSRAM 2MB`.
- **ESP32-2432S032C** ("CYD 3.2", capacitive-touch version), classic ESP32-WROOM-32, ST7789, GT911.
- **3 jumper wires** (the CYD's P3 connector is a 4-pin JST 1.25 mm; a pre-crimped JST-to-Dupont lead is easiest).
- **2 USB cables.** Power each board from its own USB port or charger.

---

## Wiring

Three wires, all landing on the CYD's **P3** connector:

| ESP32-S3FH4R2 board | Header pin on this board | CYD **P3** | Direction | Carries |
|---|---|---|---|---|
| `GPIO17` (`U1TXD`) | **J2 pin 9** | `IO35` | S3 → CYD | story text and status |
| `GPIO18` (`U1RXD`) | **J2 pin 10** | `IO22` | CYD → S3 | touchscreen commands |
| `GND` | **J2 pin 20** | `GND` | — | common ground |

Rules:

- **Do not** connect `3V3` or `5V` between the boards. Each board gets its own USB power.
- Whenever the wires are connected, **keep both boards powered**. An idle UART line sits at 3.3 V and can back-power an unpowered board through its input pin.
- Both boards use 3.3 V logic, so no level shifter is needed.
- Leave CYD `IO21` alone: it is the GT911 touch interrupt on the capacitive ("C") version.
- `IO35` on the CYD is input-only, which is fine because the CYD only receives on it.

---

## Software setup (ESP-IDF)

Tested with **ESP-IDF v5.5** (v5.5.6 on macOS, Apple Silicon). Both projects should also build on v5.3 and later.

### 1. Install ESP-IDF (once)

```bash
mkdir -p ~/esp && cd ~/esp
git clone -b v5.5.6 --recursive https://github.com/espressif/esp-idf.git esp-idf-v5.5.6
cd esp-idf-v5.5.6
./install.sh esp32,esp32s3
```

On Windows, use the [ESP-IDF Tools Installer](https://dl.espressif.com/dl/esp-idf/) and pick v5.5.x.

### 2. Load the environment (every new terminal)

```bash
. ~/esp/esp-idf-v5.5.6/export.sh
```

> **Python got upgraded?** If `export.sh` says *"ESP-IDF Python virtual environment … not found"* (for example after Homebrew moved `python3` to a new version), run `./install.sh esp32,esp32s3` again from the ESP-IDF folder. It builds an environment for the new Python.

### 3. Clone this repo somewhere **without spaces** in the path

ESP-IDF builds can fail when the project path contains spaces.

```bash
cd ~
git clone https://github.com/CopperPilot/esp32-s3-fh-4r2-devboard.git
cd esp32-s3-fh-4r2-devboard/firmware
```

### 4. Find your serial ports

Plug in one board at a time and list ports:

```bash
ls /dev/cu.usb*        # macOS
ls /dev/ttyACM* /dev/ttyUSB*   # Linux
```

- The **ESP32-S3** (native USB-Serial/JTAG) usually appears as `/dev/cu.usbmodemXXXX` (macOS) or `/dev/ttyACM0` (Linux).
- The **CYD** (CH340 USB-UART) usually appears as `/dev/cu.usbserial-XXXX` or `/dev/cu.wchusbserial-XXXX` (macOS), or `/dev/ttyUSB0` (Linux).

---

## Build and flash

Flash the CYD first, so it is ready and listening when the S3 starts.

### CYD display (`cyd-display`)

```bash
cd ~/esp32-s3-fh-4r2-devboard/firmware/cyd-display
idf.py set-target esp32
idf.py build
idf.py -p /dev/cu.usbserial-XXXX flash monitor
```

The screen should light up with a yellow header, *"Waiting for the ESP32-S3…"*, and the wiring printed on screen. Press `Ctrl + ]` to leave the monitor.

### ESP32-S3 model (`esp32s3-llm`)

```bash
cd ~/esp32-s3-fh-4r2-devboard/firmware/esp32s3-llm
idf.py build
idf.py -p /dev/cu.usbmodemXXXX flash monitor
```

- **Do not run `idf.py set-target`** for this project. The committed `sdkconfig` already targets the ESP32-S3 and holds the PSRAM (quad, 80 MHz), CPU (240 MHz) and partition settings. `set-target` would regenerate it from defaults and lose them.
- The first build downloads `espressif/esp-dsp` through the ESP-IDF component manager, so it needs internet access.
- `flash` also writes the 2 MB SPIFFS partition containing the model (`data/stories260K.bin`) and tokenizer (`data/tok512.bin`).

If the S3 doesn't enter download mode by itself: hold **BOOT**, tap **RESET**, release **BOOT**, then run the command again.

### What you should see

S3 monitor:

```
I (327) MAIN: Display link: TX GPIO 17, RX GPIO 18 @ 115200 baud
I (1377) LLM: Successfully read LLM into memory
I (1457) LLM: Sampler Successfully built
I (1467) MAIN: <- CYD: T1.0
I (1467) MAIN: <- CYD: L256
I (1467) MAIN: <- CYD: A1
I (1757) MAIN: Story: temp 1.0, 256 tokens, prompt ''
Once upon a time, there was a little girl named Lily. ...
achieved tok/s: ...
```

The `<- CYD:` lines confirm the command wire (CYD → S3) is working. The story streams onto the CYD at the same time, and the speed appears in its header when the story ends.

---

## Using it

The story screen has three buttons along the bottom:

| Button | What it does |
|---|---|
| **Settings** | **Creativity** (sampling temperature, 0.0–1.5): 0.0 gives the same story every time, about 1.0 is normal, and above 1.0 gets wild. **Length** (64 / 128 / 256 / 512 tokens). **Auto stories** ON (a new story every 8 s) or OFF (only when you ask). Tap **Done** to save; settings are stored in the CYD's NVS and survive a reboot. |
| **New** | Stops the current story immediately and starts a fresh one. |
| **Prompt** | Opens an on-screen keyboard. Type the start of a story (for example `Bo the robot found a`) and tap **Go!**; the model continues from your words. **Aa** toggles capitals (the first letter and the letter after a full stop are capitalised automatically). An empty prompt gives a random story. |

The model was trained on [TinyStories](https://huggingface.co/datasets/roneneldan/TinyStories), simple children's stories, so prompts in that style work best.

---

## How it works

### The model

`stories260K.bin` is a Llama-2-architecture transformer trained by Andrej Karpathy on TinyStories:

| Parameter | Value |
|---|---|
| Parameters | ~260K (~1 MB as float32) |
| Layers | 5 |
| Model dim / FFN hidden dim | 64 / 172 |
| Attention heads / KV heads | 8 / 4 (grouped-query attention) |
| Vocabulary | 512 tokens (`tok512.bin`) |
| Context length | 512 tokens |

### On the ESP32-S3 (`esp32s3-llm`)

1. **Boot:** the model and tokenizer are read from the SPIFFS partition into **PSRAM** (about 1 MB). The KV cache (about 650 KB) also lives in PSRAM. Small activation buffers stay in internal RAM.
2. **Generation loop:** each step runs one token through the 5 layers (RMSNorm → QKV matmuls → RoPE → attention → output matmul → SwiGLU FFN), produces 512 logits, and **samples** the next token using temperature + top-p (nucleus, p = 0.9). The token is decoded to text, printed to USB and sent to the CYD over UART1.
3. **Both cores:** every matrix-vector multiply is split in half. Core 0 computes rows `0 … d/2` while a FreeRTOS task pinned to core 1 computes `d/2 … d`. Attention heads are split the same way. Each worker has its own *start* and *done* semaphores.
4. **SIMD:** row dot products use `dsps_dotprod_f32_aes3` from [esp-dsp](https://github.com/espressif/esp-dsp), which uses the S3's vector instructions when the data is 16-byte aligned and falls back to a scalar path when it isn't.
5. **Commands:** a separate task reads command lines from the CYD (`GPIO18`) and changes temperature, length and auto mode, or interrupts the current story for **New** / **Prompt**.

Measured on this board: **18.8 tok/s** (240 MHz CPU, 80 MHz quad PSRAM, ESP-IDF v5.5.6), close to the ~19 tok/s upstream reported.

### On the CYD (`cyd-display`)

- **Display:** ST7789 over SPI (`esp_lcd`), landscape 320×240. Text uses a 10×20 anti-aliased monospace font (generated from DejaVu Sans Mono) blended per pixel. Each change redraws a single strip in one DMA transfer.
- **Text flow:** a 31×8 character grid with whole-word wrapping and scrolling.
- **Touch:** GT911 over I²C (SDA 33, SCL 32, RST 25, INT 21), using the new `i2c_master` driver. The controller's resolution is read at start-up and mapped to screen coordinates.
- **Link:** UART2, RX on `IO35` and TX on `IO22`, 115200 8N1.

---

## Link protocol

**S3 → CYD** (UART, 115200 8N1):

| Bytes | Meaning |
|---|---|
| `0x01` `<text>` `\n` | Status line (e.g. `Loading model...`, `Model ready`) shown in the CYD header |
| `0x02` | A new story starts (the CYD clears the story area) |
| printable bytes / `\n` | Story text, streamed as it is generated |
| `0x03` `<tok/s>` `\n` | Story finished, followed by the speed as text |

**CYD → S3** (text lines ending in `\n`):

| Line | Meaning |
|---|---|
| `T0.9` | Set temperature (0.0–2.0) |
| `L256` | Set story length in tokens (16–1024, capped at the model's 512) |
| `A1` / `A0` | Auto stories on / off |
| `N` | Stop the current story and start a new one |
| `P<text>` | Stop the current story and start one that begins with `<text>` |

The CYD re-sends its saved settings whenever it sees a status containing `ready`, so the two boards stay in sync if either one reboots.

---

## Configuration

### S3 (`idf.py menuconfig` → **LLM display link**)

| Option | Default | Meaning |
|---|---|---|
| `LLM_LINK_TX_GPIO` | `17` | UART TX to the CYD |
| `LLM_LINK_RX_GPIO` | `18` | UART RX from the CYD |
| `LLM_LINK_BAUD` | `115200` | Link baud rate (change both sides together) |
| `LLM_STORY_PAUSE_MS` | `8000` | Pause between auto stories |

Other notable settings already in `sdkconfig`: CPU 240 MHz, quad PSRAM at 80 MHz, `SPIRAM_MALLOC_ALWAYSINTERNAL=16384`, main task stack 8 KB, console on USB-Serial/JTAG, custom partition table (1 MB app + 2 MB SPIFFS).

### CYD (top of `cyd-display/main/main.c`)

| Symptom | Change |
|---|---|
| Picture upside down | `LCD_ROTATE_180 1` (touch follows automatically) |
| Taps mirrored left/right | `TOUCH_FLIP_X 1` |
| Taps mirrored up/down | `TOUCH_FLIP_Y 1` |
| Light background / inverted colours | `LCD_INVERT 0` |
| Red and blue swapped | `LCD_BGR 1` |

Tip: the **Settings** screen shows the raw touch position in its header (`touch x,y`). Top-left should read about `0,0` and bottom-right about `319,239`.

---

## Fixes compared with upstream

Upstream `esp32-llm` crashed on this setup (ESP-IDF 5.5, GCC 14) right after printing the first word. These are the changes:

1. **`v4sf` type: compiler ABI mismatch (the crash).**
   Upstream defines `typedef float v4sf __attribute__((aligned(16)));` and uses it for function parameters. With the Xtensa GCC 14 toolchain, a caller and its callee disagreed about which registers such over-aligned `float` arguments use. `sample()` passed `topp`/`probindex` in `a4`/`a5`, while `sample_topp()` read them from `a6`/`a7`. `sample_topp()` then used a stale register as its buffer pointer and wrote 512 `{prob, index}` pairs over the heap, destroying the FreeRTOS semaphores stored next to `logits`. It also garbled `topp` and the RNG seed in `build_sampler()`.
   **Fix:** `typedef float v4sf;`. esp-dsp checks alignment at run time, so nothing depended on the attribute.
   *Found with heap poisoning + `heap_caps_check_integrity_all()` checkpoints, then a hardware watchpoint on the word past `logits`, which halted on the offending store in `sample_topp`.*
2. **Two-core handoff race.** Upstream used one binary semaphore in both directions (main → worker *and* worker → main) plus event groups. The main core could take back its own "start" signal, leaving the worker idle (deadlock), or running late with the next call's parameters. Each worker now has separate `start` and `done` semaphores, and the event groups are gone. Verified race-free with ThreadSanitizer on a desktop build using a pthread shim.
3. **Larger stacks.** Main task 3.5 KB → 8 KB; worker tasks 2 KB → 4 KB.
4. **Better randomness.** Seeded with `esp_random()` instead of `time(NULL)` (which is near zero right after boot), so every boot tells different stories.
5. **OLED removed, UART link + commands added.** The SSD1306/u8g2 code was replaced by the CYD link described above. Generation can be interrupted (`llm_abort`), and temperature and length can change between stories.
6. **Kconfig moved into `main/`,** so ESP-IDF actually picks up the project options.

---

## Troubleshooting

| Problem | Cause / fix |
|---|---|
| `idf.py: command not found` | New terminal: run `. ~/esp/esp-idf-v5.5.6/export.sh` first. |
| `ESP-IDF Python virtual environment … not found` | Python was upgraded. Run `./install.sh esp32,esp32s3` in the ESP-IDF folder. |
| Build fails with odd path errors | Move the repo to a path without spaces. |
| S3 log shows `Failed to init external RAM` or the model fails to load | Your S3 has no PSRAM. Check with `esptool.py --chip esp32s3 flash_id`. |
| S3 restarts and the USB monitor disconnects (`Device not configured`) | That's a crash restart. Panics print to the USB console; paste the `Backtrace:` block into an issue. |
| CYD shows random characters (`v...EEEE`) | Noise on IO35: the S3 is rebooting, unpowered, or GND isn't connected. |
| CYD stuck on *"Waiting for the ESP32-S3…"* | Check GND, and that S3 `GPIO17` goes to CYD `IO35`. |
| Buttons do nothing; no `<- CYD:` lines in the S3 log | Check the CYD `IO22` → S3 `GPIO18` wire. |
| Taps land in the wrong place | See the `TOUCH_FLIP_*` / `LCD_ROTATE_180` knobs above. |
| Story text in Terminal but not on the CYD | TX wire missing or on the wrong pin; or baud rates differ. |

---

## Folder layout

```
firmware/
├── README.md                  ← this file
├── docs/
│   └── cyd-ui-mockup.png
├── esp32s3-llm/               ← ESP32-S3FH4R2: model + link
│   ├── CMakeLists.txt
│   ├── sdkconfig              ← PSRAM / CPU / partitions / console (do not regenerate)
│   ├── partitions.csv         ← 1 MB app + 2 MB SPIFFS "data"
│   ├── linker.lf              ← places main component code in IRAM
│   ├── data/
│   │   ├── stories260K.bin    ← model weights (flashed into SPIFFS)
│   │   └── tok512.bin         ← tokenizer
│   └── main/
│       ├── main.c             ← app: link, commands, story loop
│       ├── llm.c / llm.h      ← llama2.c inference, dual-core matmul/attention
│       ├── Kconfig.projbuild  ← "LLM display link" menuconfig options
│       ├── CMakeLists.txt
│       └── idf_component.yml  ← espressif/esp-dsp dependency
└── cyd-display/               ← ESP32-2432S032C: display + touch UI
    ├── CMakeLists.txt
    ├── sdkconfig.defaults     ← ESP32, 4 MB flash, 240 MHz
    └── main/
        ├── main.c             ← ST7789 + GT911 + UI + link
        ├── font10x20.h        ← anti-aliased 10×20 font
        └── CMakeLists.txt
```

---

## Credits

- [DaveBben/esp32-llm](https://github.com/DaveBben/esp32-llm): the original ESP32-S3 port and dual-core optimisations this firmware builds on.
- [karpathy/llama2.c](https://github.com/karpathy/llama2.c) (MIT): inference code, plus the `stories260K` model and `tok512` tokenizer from [karpathy/tinyllamas](https://huggingface.co/karpathy/tinyllamas).
- [TinyStories](https://huggingface.co/datasets/roneneldan/TinyStories): training dataset.
- [espressif/esp-dsp](https://github.com/espressif/esp-dsp): SIMD dot products.
- CYD font rendered from DejaVu Sans Mono (Bitstream Vera / DejaVu licence).
