# CopperPilot public GitHub fact sheet

Source: `gh` CLI, public repos of org CopperPilot only (16 public repos), read 2026-12-15. Each fact cites its repo URL. Private repos were not read.
Note: `rea-hardware` is linked from rpi-ai-cam-lc README but is not in the public list (not read).

## Org profile (https://github.com/CopperPilot/.github, profile/README.md)
- Tagline: "We accelerate hardware design." "We design our own hardware with CopperPilot. In public." Schematics, layouts, review reports and fab files are open.
- Links: copperpilot.ai, LinkedIn company/copperpilot, YouTube @CopperPilot, Instagram copperpilot.ai, X @copperpilot_ai, Discord discord.gg/yecEmkaGs8.
- Pitch: "CopperPilot is the bolt-on copilot for the EDA tools you already love: KiCad, Altium, EasyEDA, Eagle and more. It's an agent that can read, edit and verify your design alongside you. With you in full control." Sign-off: "Because hardware shouldn't be hard."
- Review invitation: open an issue, send a PR, or build one. Each repo ships DRC/ERC reports and review renders.
- "Built in public" reach figures (LinkedIn/Instagram): smallest ESP32 board (ESP32-PICO-MINI-02 dev board from one sentence) 91K impressions/532 likes; CM5 AI camera smaller than a credit card (about 30 min from one reference image) 36K; RP2350 board booting Linux + HDMI 46K; drone power electronics 45K; W5500 Ethernet board (Bob Smith termination, 100 ohm diff) 26K; Pi Compute Module motherboard 43K; Jetson carrier 26K; smart stabilizing spoon 337K Instagram views; air mouse 500K+ Instagram views.
- Org repo (.github) README says org profile lives in profile/README.md. https://github.com/CopperPilot/.github

## copper-pilot-cli  https://github.com/CopperPilot/copper-pilot-cli
- What: "CopperPilot in your terminal: a thin, open-source client for CopperPilot electronics design agent, the best AI for PCB Design." Also an MCP server for Claude Code, Cursor and Codex. Textual TUI client (attribution in UPSTREAM.md/NOTICE).
- License: MIT (README, pyproject). Optional `easyeda` extra is AGPL-3.0. Stars: 38 (as of read). Latest release tag: 1.0.8. PyPI package `copper-pilot-cli`.
- Python: 3.11 or newer (`requires-python >=3.11`). Needs a CopperPilot account for login. KiCad 10 on PATH only to run examples/001_esp32 or examples/002_cm5_camera.
- Executables: `copper-pilot` and `copper-pilot-cli` run the same program.
- Install:
  - `pip install copper-pilot-cli` then `copper-pilot`
  - `uv tool install copper-pilot-cli` (recommended for MCP), `pipx install copper-pilot-cli`, last resort `python3 -m pip install --user copper-pilot-cli`
  - easyeda extra (imports LCSC/EasyEDA parts: symbol, footprint, 3D model via `easyeda2kicad`): `pip install "copper-pilot-cli[easyeda]"` or `uv tool install "copper-pilot-cli[easyeda]"`
  - Other extras: `[claude]` (Claude Agent provider), `[acp]` (ACP server), `[dev]`.
  - If `copper-pilot` not found use full path printed by installer (usually `~/.local/bin/copper-pilot`).
- Auth: first interactive launch opens browser for CopperPilot device login. `copper-pilot auth [login|logout|status]`. Credentials in `~/.copper-pilot/.state/auth.json` (dir 0700, file 0600; override home with `COPPER_PILOT_CLI_HOME`). Non-interactive runs fail if not logged in. Sign in or create a free account with Google or email. Production API https://copperpilot.ai; dev override env `COPPER_PILOT_API_URL`. Project artifacts in `.copperpilot/`.
- Usage examples: `copper-pilot ./my-board`, `copper-pilot --resume`, `copper-pilot threads list`, `copper-pilot -n -m "Review this board" --json`, `copper-pilot -n -r`, `copper-pilot --mode plan --effort intelligence -m "Survey and plan this board"`. With no path the current directory is the workspace and a new chat starts.
- Flags (docs/cli.md): `-m/--message`, `-r/--resume [THREAD]`, `-n/--non-interactive`, `--quiet`, `--no-stream`, `--json`, `--mode {agent,plan,ask}` (default agent), `--effort {balanced,intelligence}` (default balanced; Intelligence needs paid plan), `--model` (currently disabled via ENABLE_MODEL_SELECTOR), `--provider {copperpilot,claude,codex}`, `--agent-model`, `--agent-effort {low,medium,high,xhigh,max}`, `--fast-mode`, `-y/--auto-approve`, `--yolo`, `--version`.
- Modes: agent, plan, ask. Effort: Balanced (default, Gemini 3.8 Flash per docs) and Intelligence (paid; default Gemini 4 Argon / server picks).
- Approval modes: Manual (default, interactive), Auto (`-y`), YOLO (`--yolo`, explicit only). Writes/edits/deletes/shell gated by Manual by default; out-of-workspace shell (find /, docker, sudo, ssh...) counts as dangerous.
- Subcommands: `auth`, `threads` (list/delete/compact-db), `mcp` (and `mcp install`), `acp`, `validate`, `update` (`update --check`; daily feature-update check).
- Turn durability: long turns survive dropped connections/rate limits ("High demand - waiting to continue"); `/resume` in TUI, `copper-pilot -n -r`, or say "continue".
- Validate: `copper-pilot validate ./my-board` runs a stage-gated read-only review (kicad-cli ERC, DRC, schematic parity, board rules, Gerbers + hosted reviewers). Output in `.copperpilot/validate/latest/` (REPORT.md, next_actions.json); `--emit-fix-prompt`; options `--profile dev|release`, `--gate stage|full|strict`, `--until`, `--only`, `--skip`, `--json`, `--junit`. Exit codes 0 pass, 1 fail, 2 config error, 3 incomplete, 4 not logged in/usage limit.
- Bring your own agent: `pip install "copper-pilot-cli[claude]"`; `copper-pilot --provider claude --agent-model claude-sonnet-5-5 --agent-effort low`; `copper-pilot --provider codex`; `/provider` in TUI. CopperPilot never reads your agent credentials or bills its tokens; adds design tools + playbook + optional `copperpilot_subagent`.
- MCP:
  - `copper-pilot mcp` serves "about 160" tools (design reads/edits for KiCad and Altium schematics, PCBs, libraries; ERC/DRC; autorouter; part research; `read_copperpilot_playbook`; optional `copperpilot_subagent`; local `copperpilot_status` and, while logged out, `copperpilot_login`). Exact count not stated; README says "about 160".
  - Claude Code: `uv tool install copper-pilot-cli` (or pipx) then `copper-pilot mcp install`. It runs `claude mcp add --scope user copperpilot -- <path> mcp`, opens browser login, waits ~90 s. Then restart Claude Code (`/exit`, rerun `claude`); `/mcp` shows `copperpilot`. If Claude Code blocks it, run `! copper-pilot mcp install`. Options `copper-pilot mcp install [--scope user|project|local] [--no-login]`.
  - Plugin marketplace (Claude Code): `/plugin marketplace add CopperPilot/copper-pilot-cli` then `/plugin install copper-pilot`. Adds `@copper-pilot` agent and `/copper-pilot-review` skill; CLI and login still needed. Local: `claude --plugin-dir plugins/copper-pilot`.
  - Cursor: `.cursor/mcp.json` with `{"mcpServers":{"copperpilot":{"command":"copper-pilot","args":["mcp"]}}}`.
  - Codex and other hosts: stdio command `copper-pilot mcp` (docs/harness.md).
  - Server flags: `copper-pilot mcp [--workspace DIR] [--approval auto|yolo] [--provider NAME]`; `--conductor` serves older delegating tools (status, models, ask, plan, run, resume, threads_list, validate).
  - If not logged in, server still starts with only `copperpilot_login` and `copperpilot_status`; login then loads tools without restart. Workspace = `--workspace`, else `CLAUDE_PROJECT_DIR`, else cwd.
  - ACP: `pip install "copper-pilot-cli[acp]"`, run `copper-pilot acp`; Zed config `{"agent_servers":{"CopperPilot":{"command":"copper-pilot","args":["acp"]}}}`.
  - Skill-based option: copy skills/copper-pilot-review/SKILL.md into the harness skill folder, then `copper-pilot -n -m "Review this board" --json --no-stream --mode ask`.
- LangChain: `from copper_pilot_cli.langchain import CopperPilotAgent`; `CopperPilotAgent(workspace="esp32", effort=CopperEffort.INTELLIGENCE, model=...)`; `from copper_pilot_cli.copper_protocol import CopperEffort, CopperMode`. It is a `Runnable` (a whole hosted agent run), not a chat model; `as_langgraph()` and `as_compiled_subagent()` for composition; pinned `deepagents` runtime.
- Examples folder: `examples/001_esp32` (runnable LangChain snippet building an ESP32 dev board; main.py, helper.py) and `examples/002_cm5_camera` (phased CM5 camera carrier; assembly_spec.json, generate_3d_models.py).
- Not in package: computer use, local model execution, LangSmith tracing, content telemetry, MCP host/plugin runtime, server implementation code.
- Dev: `pip install -e ".[dev]"`, `make fmt lint test`. Security: SECURITY.md. FAQ: no FAQ section in README or docs/cli.md; support in SUPPORT.md.
- Usage limits: hosted service owns limits; `/tokens` in TUI shows usage window percent.

## Retro handheld, ESP32-S3  https://github.com/CopperPilot/retro-handheld-copperpilot
- ESP32-S3 game console on one 63 x 80 mm 4-layer board; 2.4" 320x240 ILI9341 TFT, 14 buttons, USB-C charging while playing, snap-fit printable case (enclosure STLs). Lion Circuits turnkey ready. License: CERN-OHL-P v2 per README (GitHub shows "Other"). Stars 1.
- Status: hardware only (schematic, PCB, enclosure CAD, manufacturing outputs). No firmware yet. No fabricated-board claim. DRC 0 errors, 100% routed.

## Micro quadcopter  https://github.com/CopperPilot/CopperPilotDronePCB
- 2-layer ESP32-S3 micro quad, one board is flight controller and airframe: 100 x 100 mm, 118.8 mm wheelbase, ESP32-S3-WROOM-1-N8R8, MPU-6500 IMU, 4 SI2302 MOSFETs driving 8520 brushed motors at 20 kHz, MCP73833 USB-C LiPo charger (303 mA), TPS79633 3.3 V LDO, 69 SMT parts. Own Wi-Fi AP + web app over WebSockets (fly from phone). Traces sized to IPC-2221 for about 3 A. Firmware (ESP-IDF 5.1+) included. KiCad 10.0.3, DRC 0 errors, JLCPCB/Lion Circuits compatible. Improves on Circuit-Digest ESP-Drone reference.
- License: CERN-OHL-P v2 hardware, MIT firmware. Stars 1. README makes no fabricated claim.

## CM5 AI Camera carrier  https://github.com/CopperPilot/CM5-AI-Cam-CopperPilot
- Raspberry Pi CM5 carrier, 6-layer, 55.0 x 40.0 mm (CM5 footprint), JLCPCB JLC06161H-7628 stackup. 100 ohm MIPI/HDMI pairs, 90 ohm USB. IMX219 camera connector, mini-HDMI, DSI, microSD, USB-A x2 + USB-C via FSUSB42UMX mux, 40-pin GPIO, MP1658 3.3 V buck + RT9193/RT9013 LDOs, Hirose DF40C mezzanine. KiCad 10, DRC/ERC zero errors, 29/29 pytest, 42-line verified LCSC BOM. Based on Waveshare CM4/CM5 Nano Base Board (C) with documented fixes.
- License: CERN-OHL-S-2.0 (README; GitHub shows "Other"). Stars 0. No fabricated claim in README.

## Compact CM5 AI Camera (Lion Circuits)  https://github.com/CopperPilot/rpi-ai-cam-lc
- CM5 6-layer carrier 55x40 mm, 12MP AI Camera on 8 mm spacers, 50 mm fold-under 15-pin FFC on CAM0, USB-C PD/flashing, 2x USB-A 2.0, full-size HDMI, snap-fit two-part FDM enclosure; Lion Circuits fab package + build film. Generated from photos with rea-hardware. Verdict PASS: 45 pass, 3 warn, 0 fail (2026-11-04). 1.6 mm stackup with impedance control. No license file listed; no fabricated claim. Stars 0.

## Jetson Stereo AI Camera  https://github.com/CopperPilot/Jetson-AI-Cam-CopperPilot
- Carrier for NVIDIA Jetson Nano, Xavier NX, TX2 NX. 8-layer controlled impedance (JLC08161H-3313), two on-board IMX219 sensors with 39 mm stereo baseline (M12 lenses), dual 4K outputs, CAN, USB-C with HD3SS3220, FT232RQ UART console, PCA9547 I2C mux. DRC 0 errors, 100% routed, 21 pytest, 11-point acceptance script. Inspired by Antmicro Jetson Nano baseboard. License CERN-OHL-P. Stars 15 (most-starred hardware repo). No fabricated claim.

## RP3A0 Pico in KiCad  https://github.com/CopperPilot/rpi-zero-2w-kicad
- KiCad port of jonny12375/rp3a0 (Altium): Pi Zero 2W's RP3A0 SiP on a Pico-sized board; 6-layer 1.61 mm ENIG JLCPCB stackup; 0 DRC errors, 100% routed. Status: "has not been fabricated yet". Stars 1. No license file detected on GitHub.

## XIAO ESP32S3 Sense remake  https://github.com/CopperPilot/remake-xiao-esp32s3-sense-kicad
- Unofficial KiCad 10 remake, designed by AdityaNG and CopperPilot from six photos. Two 4-layer 1.0 mm ENIG boards: base 17.78 x 21.135 mm (ESP32-S3R8 with 8 MB octal PSRAM, 8 MB QSPI flash BY25Q64, 40 MHz crystal, U.FL antenna, USB-C) and Sense daughterboard 17.78 x 15.367 mm (24-pin OV3660 FPC, PDM MEMS mic, microSD) mated by 30-pin Hirose DF40 at 3.0 mm stack. Gates 52 pass, 1 warn, 0 fail. Pin-compatible with upstream XIAO ESP32S3 Sense firmware. Not built. License CERN-OHL-S-2.0. Stars 0.

## ESP32-S3FH4R2 Tiny-LLM dev board  https://github.com/CopperPilot/esp32-s3-fh-4r2-devboard
- 4-layer breadboard-friendly board, 27.00 x 56.20 mm, 0.9" row spacing, ESP32-S3FH4R2 (QFN-56 7x7, 4 MB in-package quad flash + 2 MB quad PSRAM, dual-core LX7 240 MHz, 38 usable GPIOs), 2.4 GHz ceramic chip antenna, Seiko 40 MHz crystal.
- Firmware: ESP-IDF projects run a 260K-parameter Llama-2 (llama2.c stories260K) on the board, streaming to an ESP32-2432S032C 3.2" "Cheap Yellow Display" touchscreen (UART GPIO17/18). Status: working on hardware at 18.8 tok/s (ESP-IDF v5.5.6). Validation: ERC 0, DRC 0, 54/54 footprints, JLCDFM 27/27, Lion Circuits DFM pass, 28/28 BOM rows in stock. No license on GitHub. Stars 0.

## Open "designed end to end by CopperPilot" products (all KiCad 10, "not yet built", CERN-OHL-S-2.0, open for review)
Common claims: CopperPilot agents designed every board, schematic, layout and enclosure from one prompt and a few photos; nobody edited design files by hand; ERC 0 errors, DRC 0 errors, every part has an in-stock LCSC/JLCPCB number; "has not been fabricated, assembled or powered on yet"; expect a first revision to need changes.
- Laptop https://github.com/CopperPilot/laptop : 13-inch, 13.5 mm thin aluminium laptop on Raspberry Pi CM5; three KiCad boards (main carrier + two daughter boards: 2x USB-C left, headphone/mic right); CNC enclosure; 66 Wh 2S pack; repo description says 45-65 W USB-C charging (profile says 20 V charging); scissor keyboard, glass trackpad, webcam; gates 46 pass, 2 warn, 0 fail. Stars 2 (notable).
- Desktop https://github.com/CopperPilot/desktop-computer-retro : 1980s-style all-in-one on CM5, 8" 4:3 IPS (1024x768 MIPI DSI), front SD slot, brightness wheel; 3 modules/4 boards: desktop 4-layer CM5 carrier (247x300x346 mm) + front I/O board, 58-key MX keyboard on RP2040 (2-layer, 338x148x48 mm), one-button mouse with PMW3901 on STM32F042 (62x97x37 mm); 15 V USB-C PD power; gates 142 pass, 6 warn, 0 fail; prompt was two lines.
- Tablet https://github.com/CopperPilot/tablet : 8.4" Android-class, 134 x 198 x 9.4 mm, chip-down Rockchip RK3566 + 4 GB LPDDR4X + 64 GB eMMC, 8-layer 0.8 mm 28x125 mm mainboard + 25x12 mm USB-C daughter board, Sharp 1600x2560 dual-DSI display, 21 Wh battery, CNC aluminium shell; gates 45 pass, 3 warn. No software bring-up.
- Smartwatch https://github.com/CopperPilot/smartwatch : rugged 49 mm, ESP32-S3, 1.9" 170x320 IPS (ST7789V2), rotary crown, MAX30102 optical heart rate, magnetic pogo rear charging, 49 mm standard sport band; one 34 x 40 mm 2-layer 1.0 mm board in 45x49x15 mm CNC aluminium case; gates 46 pass, 2 warn.
- Retro handheld (vertical) https://github.com/CopperPilot/retro-handheld : 63 x 81 x 17 mm pocket console, STM32F412, 2.4" 320x240 IPS, D-pad/ABXY/Start/Select/4 shoulder buttons, 1200 mAh LiPo, USB-C charging, CNC metal case; one 2-layer board; designed from four photos and a two-line prompt; gates 45 pass, 2 warn.

## Other repos
- copperpilot-tpu-ttihp https://github.com/CopperPilot/copperpilot-tpu-ttihp : "CopperPilot TPU", Tiny Tapeout (IHP) project `tt_um_copperpilot_tpu`: 2x2 systolic array for signed 8-bit 2x2 matrix multiply, 16-bit accumulated results streamed out; control pins on uio_in (load_en, transpose, activation=ReLU); cocotb tests (`cd test && make -B`). License Apache-2.0. Not claimed taped out in README.
- tinyCore-hat https://github.com/CopperPilot/tinyCore-hat : MIT template for custom hats for the TinyCore (mr.industries) with pin headers, outline and KiCad project; walkie-talkie (ESP-NOW) tutorial at copperpilot.ai/documentation/tutorial/walkie-talkie-hat. Discord link in README.

## Status summary (fabbed or not, per READMEs)
- Verified working on hardware: esp32-s3-fh-4r2-devboard (18.8 tok/s).
- Explicitly "not built / not fabricated": laptop, desktop-computer-retro, tablet, smartwatch, retro-handheld, remake-xiao-esp32s3-sense-kicad, rpi-zero-2w-kicad.
- README is silent on fabrication (design/fab-ready claims only): CM5-AI-Cam-CopperPilot, rpi-ai-cam-lc, Jetson-AI-Cam-CopperPilot, CopperPilotDronePCB, retro-handheld-copperpilot (no firmware).
