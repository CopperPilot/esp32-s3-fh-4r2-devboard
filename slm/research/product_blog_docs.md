# CopperPilot facts: blog, docs, enterprise, careers (fetched 2026-12-15)
Base: https://copperpilot.ai . Vendor claims unless noted. Note: /changelog returned HTTP 404. /documentation?page=2 returned the same 10 articles (all dated June 10, 2026) as page 1 (possible fetch/pagination quirk). Blog pages 2-5 each fetched fine; "page 3/4/5" results did not match each tool's own comments, but content order is consistent (newest to oldest).

## Company / team / events / funding
- CopperPilot, Inc., 8080 Westpark Dr, Houston, TX 77063. (blog posts)
- Joined NVIDIA Inception (approved Dec 2026; post Dec 8, 2026). Inception = free benefits: technical resources, training, developer ecosystem, go-to-market. https://copperpilot.ai/blog/copperpilot-joins-nvidia-inception
- Co-founder quoted: Aditya NG ("Anyone can make a render look right"; hard part is knowing a board works when it returns from fab). Same post.
- Won Accel Anthropic Dev Day (post Nov 15, 2025); hundreds of participants; criteria: workflow integration depth, output quality on real examples, daily-infrastructure potential. https://copperpilot.ai/blog/accel-anthropic-dev-day-winner ; showcase video: /blog/accel-anthropic-dev-day-showcase (Nov 16, 2025)
- VibeCon Bengaluru (post May 10, 2025): selected from 20,000+ applicants as one of top 300 teams; demoed Research and Review flows (component comparisons, sourcing briefs, pre-fab checks). https://copperpilot.ai/blog/vibecon-bengaluru-2025
- RuntimeBRT show appearance (Mar 20, 2025): fragmented hardware context, specific prompts, earlier reviews (compliance/thermal/errata). https://copperpilot.ai/blog/runtimebrt-march-2025
- Founding-era post (Jan 15, 2025) "CopperPilot is the AI Copilot for Hardware Design": four surfaces Research, Design, Review, Run; company "still early". No funding/investor info anywhere fetched. https://copperpilot.ai/blog/ai-copilot-hardware-design
- Social: Discord, LinkedIn, Instagram, X, YouTube.
- Careers: no open roles listed, no locations; "small team", ships weekly, "feedback first"; values clarity, conviction, curiosity; wants people passionate about EDA agents; apply to careers@copperpilot.ai. https://copperpilot.ai/careers
- Blog post about fixing a stuck car horn via fuse-box help (Sep 12, 2026): /blog/copperpilot-stuck-car-horn-fuse

## Product basics from posts
- AI design agent for hardware engineers, works inside KiCad and Altium: researches parts, draws schematics, places/routes, reviews before ordering. Works in KiCad 10 and Altium Designer, plus Altium 365 and CircuitStudio. Launched with Ctrl+K inside the tool. Desktop app for macOS, Windows, Linux. Open-source CLI `pip install copper-pilot-cli` and an MCP server. Zero data retention. Sources: NVIDIA Inception post; https://copperpilot.ai/blog/altium-to-kicad-migration-with-ai
- Zero data retention; customer data not used for training; free to try in KiCad or Altium. (Inception post)
- Turnkey product design from $5,000 per design plus fabrication (smartwatch post FAQ); page https://copperpilot.ai/builder
- Three shifts (Inception post): engineers describe/agents build/engineers review; verification (ERC, DRC, netlist parity, readable reviews) is core; scope moving from single boards to whole products.
- FAQ: AI will not replace hardware engineers; takes over library work, wiring, placement, routing.
- Agent can ask a clarifying question and writes a plan that is approved before building (CM5 camera post).

## Epsilon (ε) benchmark (Oct 16, 2026)
Source: https://copperpilot.ai/blog/epsilon-pcb-design-complexity-cliff
- ε = CopperPilot's PCB design agent; keeps step-relevant context, carries intent across long sessions, has research engine for datasheets/reference designs. "Not formally announced yet."
- 341 real KiCad tasks from 49 designs (USB-C breakout up to 8-layer Jetson Nano carrier with 370 components). Graded by KiCad (ERC, DRC, netlist export, scripted checks), no AI judge. Same LLM/tasks/limits as a general-purpose agent.
- Avg score 83.2 vs 54.7; ε wins/ties 320 of 341; perfect 100 on 197 tasks vs 91.
- By stage: end-to-end 78.0 vs 18.6; schematic 83.3 vs 36.4; layout 82.7 vs 48.7.
- General agent loses ~8 pts per 10x components; >100 components avg ~35 and no end-to-end builds. ε: 86-89 for 10-100 components, 73 above 100; 97/100 end-to-end on largest designs.
- Efficiency: general agent ~2x tool calls and input tokens, 32 timeouts; ε 4 timeouts, ~half the tokens.
- Caveats: single evaluation seed; routing on largest boards still hard; open-source PCB releases promised "soon".

## Showcase designs (layers, size, parts)
- Smartwatch (Nov 9, 2026): 2 layers, 34x40 mm, 1.0 mm FR-4, KiCad 10, 120 parts, 1,522 tracks, 151 vias; ESP32-S3-MINI-1, 1.9" 170x320 ST7789V2 display, MAX30102 heart-rate, 220 mAh LiPo, MCP73832 charger, TPS63031 buck-boost, rotary crown; case 45x49x15 mm; 13 agent runs from 3 photos + short prompt; 0 ERC/DRC errors, 46 gates pass/2 warn/0 fail, judge 8/10; reviewer agent caught two buttons shorted to ground; 32 cosmetic DRC warnings, 32 JLCPCB extended parts; not fabricated, no firmware, no water resistance; rugged CNC 6061 aluminium version announced Nov 30; GitHub CopperPilot/smartwatch. https://copperpilot.ai/blog/ai-agent-designed-a-smartwatch
- Laptop (Nov 8, 2026): 13-inch, Raspberry Pi CM5; main board 160x44 mm 4-layer, 285 parts, 5,693 tracks, 856 vias; left USB-C PD board 36x38 mm 4-layer 67 parts; right headphone/mic board 36x38 mm 2-layer 74 parts; CH224A PD, BQ25798 charger, 2S2P 7.4V 9Ah 66.6Wh pack, 13" 2560x1600 DSI panel; CNC 6061 aluminium case, 13.45 mm thick vs 12.7 target; ~136 hours across 25 launches; judge score 3/10 first attempt, 8/10 final; 0 ERC, 0 DRC, 0 unconnected; 46 pass/2 warn/0 fail; 245 DRC warnings, 84 JLCPCB extended parts; targets JLCPCB, all LCSC parts; not built; no thermal analysis; open under CERN-OHL-S-2.0 at github.com/CopperPilot/laptop. https://copperpilot.ai/blog/ai-agent-designed-a-laptop
- CM5 AI camera board (Nov 15, 2026): 6 layers, 55x40 mm, two 100-pin 0.4 mm Hirose DF40 connectors, 45 footprints, 0 ERC, 0 hand-routed traces, MIPI/HDMI pairs at 100 ohm; described in 3 sentences via Ctrl+K; not fabricated. Repo CM5-AI-Cam-CopperPilot: JLCPCB JLC06161H-7628 stackup, 90 ohm USB, 29 pytest checks, 0 DRC/ERC. rpi-ai-cam-lc variant: 12MP camera, 45 pass/3 warn/0 fail. https://copperpilot.ai/blog/raspberry-pi-cm5-ai-camera-board-routed-by-ai
- Drone PCB frame (Nov 9, 2026): 100x100 mm, 2 layers, 69 parts, JLCPCB standard process; 0 ERC/DRC; ~2 hours to schematic + routed board + 21 passing tests; 70 automated tests (board, case, firmware); ESP32-S3-WROOM-1-N8R8 (native USB, replaces CP2102N of ESP-Drone reference); found dead short across battery connector, replaced 1N4148W flyback diodes with 1A 1N5819WS Schottkys + RC snubbers; caught enable pin shorted by Aditya's hand edit; not built or flown; repo CopperPilotDronePCB. https://copperpilot.ai/blog/ai-agent-designed-a-drone-pcb-frame
- Open-source Jetson stereo carrier (Oct 25, 2026): 8 layers, 82.26x55.00 mm, JLC08161H-3313 stackup, 1.61 mm, ENIG; 260-pin SODIMM for Jetson Nano/Xavier NX/TX2 NX; two Sony IMX219 cameras 39 mm apart; Mini DisplayPort + Micro-HDMI, USB 3.0-C, CAN; 5V/6A buck; 7-sheet hierarchical schematic; 0 ERC/DRC, 21-point pytest + 11-point acceptance; 222 commits; CERN-OHL-P; KiCad 10 (opens in 9); not fabricated; v2 vote options: 4 cameras, Orin, GMSL, drone board. https://copperpilot.ai/blog/open-source-jetson-carrier-board-stereo-cameras
- Jetson carrier (Aug 23, 2026): 8 layers, 370 footprints, 794 vias, 48 zones, DRC clean, "a few real hours" of back-and-forth. https://copperpilot.ai/blog/jetson-carrier-board-with-copperpilot
- Altium to KiCad migration (Oct 20, 2026): RP3A0 Pico (Jonathan Clark, Pi Zero 2W processor on Pico-size board) ported from Altium to native KiCad 10.0.4 in ~30 minutes; 60x20.35 mm, 6 layers, 323-ball BGA; 34 symbols, 23 footprints project-local; 93 SMT parts in CPL; 0 DRC, 100% routed, 16/16 pytest; netlist matches net-for-net; fixes: crystal load caps 18->30 pF, 5V neck widened 0.15->0.50 mm; discontinued parts swapped to JLCPCB-stocked; not fabricated. https://copperpilot.ai/blog/altium-to-kicad-migration-with-ai
- CM5 carrier (Aug 6, 2026): 6 layers, 158 nets, 21 components, 125 vias, 7 zones, 9 length-matched diff pairs (GbE, HDMI), USB-C. /blog/cm5-carrier-built-with-copperpilot
- RP2350 HDMI/Wi-Fi board (Aug 19, 2026): 4 layers, HSTX for HDMI, SD, battery charging; "a few nudges"; design only. /blog/rp2350-hdmi-wifi-board-with-copperpilot
- MPPT solar charger (Sep 10, 2026): 3A, 34 components, 115 wires, 137 stitching vias, 5 zones, 0 fatal DRC, 0 unconnected. /blog/mppt-solar-charger-with-copperpilot
- CM4 AI camera from one photo (Sep 20, 2026): rebuilt closed-source Waveshare camera, 6 layers, DRC clean to JLCPCB constraints, not fabricated. /blog/pcb-from-a-photo-raspberry-pi-cm4-ai-camera
- Other small boards: PCF85063A RTC (~10 min), CM5 dual camera (15 min), ESP32-S3 AI camera with PIR, GPS PPS breakout, W5500 Ethernet breakout, MCP23017 expander, smallest ESP32 (ESP32-PICO-MINI-02, from one prompt), PIR sensor, drone motor traces sized to IPC-2221, light sensor (LM393), 3.5mm jack breakout, relay board (10A, IPC-2221, zero DRC), ESP32-S3 reference redesign (Mar 10, 2026). Slugs end in -with-copperpilot.
- Chips/modules seen: ESP32, ESP32-S3, ESP32-PICO-MINI-02, RP2350, RP3A0, CM4, CM5, Jetson Nano/Xavier NX/TX2 NX, W5500, XIAO ESP32S3 Sense (KiCad 10 remake, Nov 18, 2026). RK3566, STM32 not found in these posts.

## CLI / MCP / integrations
- copper-pilot-cli: MIT, Python 3.11+, `pip install copper-pilot-cli`, browser device login, hosted agent needs account (free Hobbyist plan). Commands: `copper-pilot`, `copper-pilot ./my-board`, `--resume`, `-n -m "..." --json`, `--mode plan`, `validate ./board`, `mcp`. https://copperpilot.ai/blog/copper-pilot-cli-langchain
- Python: CopperPilotAgent(workspace=...), assert erc_errors()==0 and drc_violations()==0 (checked by KiCad on disk). Examples 001_esp32 (needs KiCad 10), 002_cm5_camera (6-layer).
- LangChain Runnable; as_langgraph(); as_compiled_subagent() for Deep Agents.
- validate: read-only staged review (kicad-cli ERC/DRC/parity/board rules/Gerbers + hosted AI reviewers); outputs REPORT.md, next_actions.json; exit codes 0/1/2/3/4.
- Safety: reads free; writes/edits/deletes/shell Manual by default; Auto; YOLO explicit; creds in auth.json 0600; zero data retention.
- Sep 18, 2026 post: skill, Claude Code plugin, MCP server; `claude mcp add copper-pilot -- copper-pilot mcp`; `/plugin marketplace add CopperPilot/copper-pilot-cli`; Cursor via .cursor/mcp.json; Codex same; six MCP tools: status, ask, plan, run, resume, threads_list; login must be done in a terminal (`copper-pilot auth login`); listed in official MCP Registry. https://copperpilot.ai/blog/copper-pilot-cli-skills-mcp

## Documentation index (all dated June 10, 2026)
FPV RC Car Tutorial; Pin Functions and Alternate Functions; Generate Reference Designs (Cmd+K hover in KiCad); Using CopperPilot with Altium Projects (Altium Designer, CircuitMaker); Sourcing Brief Generation (HS codes, regional suppliers, landed cost); Simplifying Component Sourcing; Referencing Components; Getting Started; CopperPilot Overview; Thermal Analysis. https://copperpilot.ai/documentation

## Enterprise (https://copperpilot.ai/enterprise)
- Agent not restricted by tier; enterprise differs in hosting: air-gap (private dedicated inference endpoint on CopperPilot infra) or on-premise (model runs in customer infrastructure).
- Custom paid integrations by forward-deployed engineers: inventory, design data/libraries, Linear/Git/Confluence/Jira/Notion, dashboards, checklists, CAD/CAM, simulation, CI/CD.
- OAuth or custom SSO; DPA. Compliance (SOC, GDPR, CCPA, ISO 27001) listed as only after authority issues them; not confirmed held. No SLA info.

## Other pages
- /demo is a "showcase" page ("Boards, not decks") linking six posts and GitHub org CopperPilot. Nav: Blog, Documentation, Research, Design, Review, Run, About, Pricing, MCP, CLI, For Enterprises, Turnkey Product Design, Contact, Careers, Demo.

## Blog index
p1 (known). p2: Oct 16 epsilon; Oct 12 designing-jetson-stereo-camera-pcb; Oct 8 nvidia-jetson-stereo-camera-carrier-board; Sep 21 cm5-camera-cli-example; Sep 20 pcb-from-a-photo-raspberry-pi-cm4-ai-camera; Sep 18 copper-pilot-cli-skills-mcp; Sep 17 copper-pilot-cli-langchain; Sep 12 copperpilot-stuck-car-horn-fuse; Sep 10 pi-cm-camera-board-with-copperpilot; Sep 10 mppt-solar-charger-with-copperpilot.
p3: Sep 7 pcf85063a-rtc-breakout; Sep 7 esp32-s3-ai-camera-pir; Sep 5 raspberry-pi-cm5-dual-camera-board-in-15-minutes; Sep 4 gps-pps-breakout; Aug 31 w5500-ethernet-breakout; Aug 23 jetson-carrier-board; Aug 19 rp2350-hdmi-wifi-board; Aug 13 mcp23017-i2c-expander; Aug 12 smallest-esp32-board; Aug 6 cm5-carrier-built.
p4: Jul 29 pir-sensor-built; Jul 17 drone-motor-power-traces; Apr 20 light-sensor-module; Apr 10 3-5mm-jack-breakout; Mar 20 relay-board-end-to-end; Mar 10 esp32-s3-reference-redesign; Nov 16 2025 accel-anthropic-dev-day-showcase; Nov 15 2025 accel-anthropic-dev-day-winner; May 10 2025 vibecon-bengaluru-2025; Mar 20 2025 runtimebrt-march-2025.
p5: Jan 15 2025 ai-copilot-hardware-design.
(Slugs under /blog/; page 1 contains Nov-Dec 2026 posts incl. NVIDIA Inception, smartwatch, laptop, drone, CM5 camera, XIAO remake.)
