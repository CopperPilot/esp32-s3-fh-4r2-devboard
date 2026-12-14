# Simulated customer queries (5 personas x 60)

Format: `category | query`. Typed on a tiny ESP32 touchscreen, so ~60% are <=5 words.

## Persona 1: Hobbyist / student maker on a budget

greeting | hi
greeting | hello
greeting | hey there
greeting | yo
identity | who are you
identity | what r u
identity | who made u
identity | are you a bot
identity | what is your name
what_it_does | what is copperpilot
what_it_does | what does it do
what_it_does | copperpilot?
what_it_does | can it design a pcb for me
what_it_does | explain like im 12
pricing_free_tier | is it free
pricing_free_tier | free?
pricing_free_tier | price
pricing_free_tier | how much
pricing_free_tier | student discount
pricing_free_tier | whats the hobbyist plan
pricing_free_tier | do i need a credit card
pricing_free_tier | free forever or trial
pricing_plans | pro plan price
pricing_plans | cheapest paid plan
pricing_plans | what do i get for $50
pricing_plans | yearly discount
pricing_plans | what is ultra
usage_limits | free limits
usage_limits | how many designs per month
usage_limits | what is 5x usage
usage_limits | what happens when i run out
eda_support | kicad support?
eda_support | does it work with kicad
eda_support | kicad 10?
eda_support | eagle
eda_support | easyeda
eda_support | fusion 360 electronics
eda_support | which eda tools
eda_support | altium
getting_started | how do i start
getting_started | install
getting_started | sign up
getting_started | tutorial
getting_started | i am a beginner is this ok
getting_started | need to know kicad first
os_support | windows?
os_support | does it run on linux
os_support | mac
os_support | which os
showcase_designs | what boards has it made
showcase_designs | esp32 board
showcase_designs | can it make a quadcopter
showcase_designs | arduino shield
showcase_designs | raspberry pi hat
firmware | does it write firmware
firmware | esp32 code
firmware | arduino
simulation | can it simulate circuits
simulation | spice
fab_ordering | can i order the pcb
fab_ordering | jlcpcb
off_topic | tell me a joke
off_topic | whats the weather

## Persona 2: Hardware lead at a big enterprise

security_privacy | is my data safe
security_privacy | data retention
security_privacy | do you train on our designs
security_privacy | zero data retention?
security_privacy | where is data stored
security_privacy | what is your security posture
security_privacy | pentest reports available
compliance_certs | soc 2
compliance_certs | iso 27001
compliance_certs | gdpr compliant?
compliance_certs | are you certified yet
compliance_certs | ITAR
compliance_certs | do you have a DPA
deployment_airgap | air gapped
deployment_airgap | on prem
deployment_airgap | can we self host
deployment_airgap | dedicated inference endpoint
deployment_airgap | does it need internet
sso_admin | sso
sso_admin | saml okta
sso_admin | admin controls
sso_admin | spend limits
sso_admin | seat management
pricing_enterprise | enterprise pricing
pricing_enterprise | volume discount
pricing_enterprise | team plan cost
pricing_enterprise | how do i get a quote
procurement | procurement process
procurement | can we do a pilot
procurement | vendor questionnaire
procurement | purchase order
procurement | sla
procurement | support response time
capabilities_layers | layers
capabilities_layers | max layer count
capabilities_layers | can it do 8 layer boards
capabilities_layers | 12 layer hdi
high_speed | ddr4 routing
high_speed | differential pairs
high_speed | impedance control
high_speed | pcie gen4
high_speed | length matching
high_speed | signal integrity checks
eda_support | altium 365 support
eda_support | does it plug into altium designer
eda_support | cadence allegro
eda_support | mentor xpedition
eda_support | what file formats
integration_plm | integrate with our PLM
integration_plm | custom library support
integration_plm | use our component library
custom_integration | forward deployed engineer
design_review | can it review our existing designs
design_review | design rule checks
design_review | errata checking
does_it_replace_engineers | will it replace my engineers
does_it_replace_engineers | is output production ready
limitations | accuracy of routing
limitations | what cant it do
customers | which big companies use it
customers | do you work with bosch
customers | references
scale_performance | how large a board can it handle
scale_performance | how many components
scale_performance | team collaboration
contact_sales | talk to sales
contact_sales | book a demo

## Persona 3: Startup founder who wants a product designed for them

builder_service | do you design hardware for us
builder_service | turnkey design
builder_service | builder
builder_service | what is turnkey product design
builder_service | design service
builder_service | i have an idea can you build it
builder_service | how does it work
builder_service | what do i need to give you
builder_pricing | how much for design services
builder_pricing | cost to design a board
builder_pricing | 5000?
builder_pricing | is fab included
builder_pricing | any hidden fees
builder_pricing | can i pay in installments
builder_timeline | how long does it take
builder_timeline | timeline
builder_timeline | turnaround
builder_timeline | can you do it in 2 weeks
builder_deliverables | what do i get
builder_deliverables | gerbers
builder_deliverables | do i own the ip
builder_deliverables | source files
builder_deliverables | bom
builder_deliverables | firmware included
builder_deliverables | enclosure design
builder_bringup | hardware bring up
builder_bringup | do you test the boards
builder_bringup | what if the board doesnt work
builder_bringup | revisions included
builder_comm | slack channel
builder_comm | who will i talk to
builder_comm | book a call
fab_manufacturing | do you manufacture
fab_manufacturing | which fab
fab_manufacturing | assembly
fab_manufacturing | production volumes
fab_manufacturing | prototype quantity
fab_manufacturing | certifications fcc ce
nda_ip | nda
nda_ip | is my idea safe
showcase_designs | examples of past work
showcase_designs | have you done iot
showcase_designs | can you do a wearable
showcase_designs | smartwatch
showcase_designs | motor controller
capabilities_special | flex pcb
capabilities_special | rf design
capabilities_special | battery powered low power
capabilities_special | usb c power
fpga_chip | fpga
fpga_chip | can you design a chip
comparisons | vs hiring a contractor
comparisons | why not fiverr
comparisons | cheaper than an agency
customers | who else did you build for
testimonials | reviews
contact | how do i contact you

## Persona 4: Software / AI developer (Claude Code, Cursor)

cli | cli?
cli | install cli
cli | pip install
cli | copper-pilot command
cli | cli commands
cli | how do i log in
cli | headless mode
cli | run in ci
cli | json output
cli | plan mode
cli | ask mode
cli | yolo flag
cli | is the cli open source
cli | what license
cli | python version
mcp | mcp
mcp | mcp server
mcp | claude code setup
mcp | how to use with claude code
mcp | cursor setup
mcp | codex
mcp | windsurf
mcp | how many tools
mcp | what tools does the mcp have
mcp | what is copperpilot_subagent
mcp | conductor flag
mcp | does mcp need login
mcp | stdio or http
mcp | claude skill
langchain | langchain
langchain | langgraph
langchain | CopperPilotAgent
langchain | use as subagent
api | is there an api
api | rest api
api | api key
api | rate limits
api | sdk
api | webhooks
automation | github actions
automation | automate pcb review in ci
automation | batch run
automation | scripting
automation | run overnight
automation | agent loop
pricing_dev | does cli cost money
pricing_dev | is mcp free
pricing_dev | usage based billing
models | which llm do you use
models | is it claude
models | can i bring my own key
models | local model
models | open weights
eda_support | kicad python api
eda_support | headless kicad
eda_support | kicad 9 or 10
eda_support | git friendly
file_formats | what file formats
file_formats | kicad_sch
file_formats | export gerber
os_support | windows cli
os_support | docker
os_support | wsl
security_privacy | does cli send my code
security_privacy | what does it upload
offline | offline mode
offline | works without internet
docs | docs
docs | github repo
docs | changelog
docs | examples
jokes_name | why is it called copperpilot
jokes_name | copilot but for copper lol
off_topic | write me python code
off_topic | whats 2+2
what_it_does | what does the agent do
what_it_does | can it autoroute

## Persona 5: Investor / journalist / job seeker

founders | who founded copperpilot
founders | founders
founders | who is the ceo
founders | tell me about aditya
founders | anish harsha
founders | mohit bagur
founders | founder backgrounds
founders | are they hardware engineers
company_age_location | where are you based
company_age_location | headquarters
company_age_location | houston?
company_age_location | bengaluru office
company_age_location | when was it founded
company_age_location | how old is the company
company_age_location | which country
funding | how much funding
funding | funding
funding | who are your investors
funding | series a?
funding | valuation
funding | are you profitable
funding | are you raising
traction | how many users
traction | revenue
traction | traction
traction | customer count
traction | growth
traction | how many boards designed
customers | customers
customers | who uses it
customers | bosch
customers | any universities
customers | luxonis
testimonials | what do users say
testimonials | case study
events_awards | awards
events_awards | accel anthropic dev day
events_awards | inc42 30 startups
events_awards | vibecon
events_awards | hardware halloween
events_awards | nvidia inception
events_awards | any events coming up
team_size | how many employees
team_size | team size
hiring | are you hiring
hiring | jobs
hiring | careers
hiring | open roles
hiring | remote work
hiring | internships
hiring | how do i apply
hiring | what do you look for in hires
mission | mission
mission | why did you start this
mission | vision
competitors | competitors
competitors | how is it different from flux
competitors | vs diode
competitors | vs quilter
competitors | whats your moat
competitors | why not just use chatgpt
market | market size
market | who is the target customer
press | press kit
press | media contact
press | can i interview the founders
press | logo
contact | contact
contact | email
contact | support email
contact | phone number
social_media | twitter
social_media | linkedin
social_media | youtube
roadmap | whats next
roadmap | roadmap
roadmap | epsilon meaning
roadmap | what is copperpilot epsilon
does_it_replace_engineers | will ai replace hardware engineers
product_stats | how good is it
product_stats | 0 drc errors really
product_stats | do the boards actually work
product_stats | has any board been fabbed
open_source | open source
open_source | github

## Proposed category taxonomy

Format: `slug` - description. Example. FACT NEEDED (status: KNOWN = found on site; GAP = not public).

- `greeting` - hi/hello. Ex: "hi". Fact: persona/intro line + one-line pitch. KNOWN.
- `identity` - who/what is the bot. Ex: "who made u". Fact: bot is a tiny on-device model trained on CopperPilot facts, built by the CopperPilot team (Aditya NG). Needs internal confirmation.
- `what_it_does` - product summary. Ex: "what is copperpilot". Fact: AI hardware engineer agent inside KiCad/Altium; Ctrl+K; BOM sourcing, schematic, placement/routing, design review, firmware, SPICE. KNOWN.
- `pricing_free_tier` - free/price/student. Ex: "is it free". Fact: Hobbyist $0, desktop app + full loop, free indefinitely, usage limits; credit card requirement GAP.
- `pricing_plans` - paid individual tiers. Ex: "pro plan price". Fact: Pro $50, Pro+ $150 (10x), Ultra $300 (15x + 1:1 time), yearly saves 17%. KNOWN. (Homepage says Teams from $150/mo; pricing page omits team prices: conflict.)
- `pricing_enterprise` - team/enterprise cost. Ex: "enterprise pricing". Fact: custom pricing, contact sales; Teams "from $150/mo" (homepage). Volume discounts GAP.
- `pricing_dev` - cost of CLI/MCP. Ex: "is mcp free". Fact: uses same login/plan; CLI is MIT open source but agent usage is metered by plan. Exact metering GAP.
- `usage_limits` - what usage means. Ex: "what is 5x usage". Fact: limits only expressed as multipliers; absolute numbers GAP; overage/burst credits optional on Pro.
- `eda_support` - supported EDA tools. Ex: "kicad support?". Fact: KiCad (incl. 10), Altium Designer, Altium 365, CircuitStudio; NOT listed: Eagle, EasyEDA, Fusion, Allegro, Xpedition (say not listed). KNOWN.
- `file_formats` - formats in/out. Ex: "export gerber". Fact: KiCad/Altium native files, Gerbers, BOM/CPL (from blog). Full format list GAP.
- `os_support` - OS. Ex: "windows?". Fact: installers for macOS, Windows, Ubuntu (contact page); CLI OS list GAP.
- `getting_started` - onboarding. Ex: "how do i start". Fact: download desktop app / pip install copper-pilot-cli + auth login. Beginner prerequisites GAP.
- `cli` - CLI. Ex: "cli?". Fact: `pip install copper-pilot-cli`, Python 3.12+, `copper-pilot auth login`, modes agent/plan/ask, `-n -m "..." --json` headless, `-y/--yolo`, MIT. KNOWN.
- `mcp` - MCP server. Ex: "claude code setup". Fact: stdio, ~160 tools, `copper-pilot mcp install` / `claude mcp add copper-pilot -- copper-pilot mcp`, Cursor .cursor/mcp.json, Codex, `copperpilot_subagent`, `--conductor`, copper-pilot-review skill. KNOWN.
- `langchain` - LangChain/LangGraph. Ex: "langgraph". Fact: `CopperPilotAgent` LangChain Runnable usable as LangGraph subagent. KNOWN.
- `api` - REST API/SDK/webhooks/rate limits. Ex: "is there an api". Fact: GAP (only CLI/MCP/LangChain documented).
- `automation` - CI/scripting. Ex: "github actions". Fact: headless `-n -m --json` mode; CI recipe GAP.
- `models` - underlying LLM/BYOK/local. Ex: "which llm do you use". Fact: "frontier model access" on Pro; model vendor, BYOK, local GAP.
- `docs` - docs/changelog/github. Ex: "github repo". Fact: github.com/CopperPilot/copper-pilot-cli, docs and changelog pages exist; URLs partly KNOWN.
- `open_source` - what is open. Ex: "open source". Fact: CLI MIT; several design repos open-sourced (drone, Jetson carrier). Core agent closed? GAP.
- `offline` - offline use. Ex: "works without internet". Fact: needs hosted model unless enterprise on-prem/air-gap. Inferred.
- `security_privacy` - data handling. Ex: "do you train on our designs". Fact: zero data retention, no training, nothing stored after session. KNOWN.
- `compliance_certs` - SOC2/ISO/GDPR. Ex: "soc 2". Fact: SOC 2, GDPR, CCPA, ISO 27001 "in progress"/pending issuance, not certified. ITAR/export GAP.
- `deployment_airgap` - on-prem/air-gap. Ex: "can we self host". Fact: enterprise: dedicated private inference endpoint, or on-prem in customer infra. KNOWN.
- `sso_admin` - SSO/admin. Ex: "sso". Fact: Enterprise: OAuth/custom SSO, DPA, spend limits, admin member mgmt, central billing. SAML/Okta specifics GAP.
- `procurement` - buying process. Ex: "can we do a pilot". Fact: book working session via contact; POs, pilots, SLA, support times: GAP (support@ reply within 1 business day).
- `integration_plm` - PLM/libraries. Ex: "use our component library". Fact: attaches to existing tools and libraries, keeps conventions; PLM integrations are paid custom work by forward-deployed engineer.
- `custom_integration` - bespoke work. Ex: "forward deployed engineer". Fact: custom integrations = paid engagement. KNOWN.
- `capabilities_layers` - layer counts. Ex: "layers". Fact: showcase 2, 4, 6 and 8 layer boards; hard max GAP.
- `high_speed` - DDR/PCIe/diff pairs. Ex: "differential pairs". Fact: 100 ohm pairs on CM5 board, 9 diff pairs on 6-layer carrier, 8-layer Jetson carrier; DDR/PCIe/impedance claims GAP.
- `capabilities_special` - flex, RF, low power, USB-C. Ex: "flex pcb". Fact: GAP (none documented; do not claim).
- `scale_performance` - board size/complexity/teams. Ex: "how many components". Fact: laptop = 3 boards; 93-part and 69-part designs; limits GAP.
- `design_review` - review of existing designs. Ex: "errata checking". Fact: checks against manufacturer errata and design rules; ask mode read-only review. KNOWN.
- `firmware` - firmware generation. Ex: "esp32 code". Fact: register configs, init sequences, driver scaffolding; vendors TI, NXP, Espressif, Microchip, Arduino, RPi, NVIDIA. KNOWN.
- `simulation` - SPICE/VLSI. Ex: "spice". Fact: netlist, run, read back; LTspice, PSpice, Vivado, Icarus Verilog. KNOWN.
- `fpga_chip` - FPGA/ASIC. Ex: "can you design a chip". Fact: Vivado/Icarus support listed; chip design not claimed. Needs clarification.
- `showcase_designs` - example boards. Ex: "esp32 board". Fact: CM5 AI camera (6L), XIAO ESP32S3 Sense remake (2x4L), smartwatch (2L), ESP32-S3 drone frame-as-PCB (2L), CM5 laptop (3 boards), 8-layer Jetson carrier (not fabbed), RP2350 Linux board, Altium->KiCad Pico migration. KNOWN (blog).
- `product_stats` - quality claims. Ex: "0 drc errors really". Fact: blog claims 0 ERC/DRC, design gates (46-52), judge scores; fabbed/working status: only some (Jetson carrier explicitly not fabbed). Per-board fab status GAP.
- `fab_ordering` - ordering PCBs. Ex: "jlcpcb". Fact: drone designed for JLCPCB, LCSC BOMs; ordering integration GAP.
- `builder_service` - turnkey design. Ex: "turnkey design". Fact: team designs hardware from your requirements; book call via contact; page calls it "Turnkey Product Design" (task calls it Builder). KNOWN.
- `builder_pricing` - service cost. Ex: "how much for design services". Fact: from $5,000 per design plus fabrication. KNOWN; payment terms GAP.
- `builder_timeline` - duration. Ex: "timeline". Fact: GAP (not stated).
- `builder_deliverables` - what you get/IP. Ex: "do i own the ip". Fact: design + hardware bring-up, Slack channel, priority support; files list, IP ownership GAP.
- `builder_bringup` - bring-up/revisions. Ex: "what if the board doesnt work". Fact: bring-up included; revisions policy GAP.
- `builder_comm` - how you work with team. Ex: "slack channel". Fact: dedicated Slack channel; start by booking call at /contact.
- `fab_manufacturing` - fab/assembly/volume/cert. Ex: "which fab". Fact: fab billed separately; fab partner, assembly, FCC/CE: GAP.
- `nda_ip` - confidentiality. Ex: "nda". Fact: zero retention; NDA/IP terms for Builder GAP.
- `customers` - who uses it. Ex: "bosch". Fact: engineers at Bosch, BD, Hubble Network, Eight Sleep, Vast, Dexory, Bolt.Earth, Luxonis, U Michigan, Fraunhofer, Tractian, Wingtra, Monumental, Hayden AI (site says "engineers at"; not formal contracts).
- `testimonials` - reviews/case studies. Ex: "reviews". Fact: no quotes found; GAP.
- `traction` - users/revenue/growth. Ex: "how many users". Fact: only social metrics (3.9M impressions, 3.2M X views). Users/revenue GAP; likely decline politely.
- `founders` - founders. Ex: "who founded copperpilot". Fact: Aditya NG (tech/AI, ML researcher, self-driving), Anish Harsha (product/experience), Mohit Bagur (customers/brand, serial entrepreneur: AI, photonics, quantum optics). CEO titles GAP.
- `company_age_location` - where/when. Ex: "where are you based". Fact: Houston TX (8080 Westpark Dr) and Bengaluru (HSR Layout) offices; founding year GAP.
- `funding` - investors/raise. Ex: "who are your investors". Fact: GAP (none public); NVIDIA Inception member (not funding).
- `team_size` - headcount. Ex: "how many employees". Fact: GAP ("small team, ships weekly").
- `mission` - mission/vision. Ex: "mission". Fact: "make hardware easy for everyone"; built by hardware engineers for themselves.
- `hiring` - jobs. Ex: "are you hiring". Fact: careers@copperpilot.ai; send board/model/business story; no listed roles, remote policy GAP.
- `events_awards` - awards/events. Ex: "awards". Fact: 1st place Accel + Anthropic Dev Day; Inc42 30 Startups to Watch (Aug 2026); Top 20 Emergent VibeCon Bengaluru; NVIDIA Inception (Dec 8 2026); Hardware Halloween Bengaluru 31 Oct 2026.
- `competitors` - comparisons. Ex: "vs quilter". Fact: no official comparison page; GAP (answer generically: works inside KiCad/Altium rather than replacing them).
- `comparisons` - vs alternatives (contractor/agency). Ex: "vs hiring a contractor". Fact: GAP; position via $5k Builder and $0-$300 plans.
- `market` - TAM/target customer. Ex: "who is the target customer". Fact: GAP; infer hobbyists to enterprise.
- `press` - press kit/interviews. Ex: "press kit". Fact: GAP; route to contact.
- `contact` - contact. Ex: "email". Fact: support@copperpilot.ai (1 business day), careers@copperpilot.ai, /contact; sales booking link GAP.
- `contact_sales` - sales/demo. Ex: "book a demo". Fact: /contact, "Demo" in footer; no booking link public.
- `social_media` - socials. Ex: "linkedin". Fact: posts on LinkedIn and X; handles/URLs GAP.
- `roadmap` - future/naming. Ex: "what is copperpilot epsilon". Fact: current release "CopperPilot ε (Epsilon)"; roadmap GAP.
- `does_it_replace_engineers` - jobs/AI fear. Ex: "will it replace my engineers". Fact: positioning "AI hardware engineer", agent works alongside human in their tools; approval gates in CLI. Messaging decision needed.
- `limitations` - what it can't do. Ex: "what cant it do". Fact: no explicit list; derive from GAPs; honest-uncertainty policy needed.
- `jokes_name` - name jokes. Ex: "copilot but for copper lol". Fact: naming rationale GAP; light-touch reply.
- `off_topic` - unrelated chat. Ex: "tell me a joke". Fact: refusal/redirect template.

## Questions whose answers could not be found publicly

- Founding year / company age; headcount.
- Funding amount, investors, valuation, revenue, user count, paying customers.
- Founder titles (CEO/CTO); founder LinkedIn/X handles; company social URLs.
- Builder: timelines, deliverables list, IP ownership, revisions, fab partner, assembly, volumes, payment terms, NDA, example past client projects.
- Hard limits: max layer count, DDR/PCIe/impedance-controlled support, flex/RF/HDI.
- Exact usage allowances per plan (only 5x/10x/15x); overage pricing; Teams price (homepage $150 vs pricing page unlisted); name mismatch Individual "Free" vs "Hobbyist".
- CLI/desktop OS support matrix; REST API/SDK/webhooks; which underlying LLM; BYOK/local models.
- Compliance certification status (SOC 2/ISO 27001 pending); ITAR; SAML/Okta specifics; SLA.
- Whether any showcase board has been fabbed and verified (Jetson carrier explicitly not fabbed).
- Testimonials/case studies, formal customer contracts versus individual engineers.
- Open roles, remote policy, benefits; sales booking link; competitor comparisons; roadmap; rationale for the name.
