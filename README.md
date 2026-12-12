# Artificial Modular Intelligence

**AMI** is an in-home AI companion (typically Raspberry Pi + monitor) built around **Headspaces**: modular plugins that can provide LLM tools, a PyQt glass widget, and/or a Flask blueprint.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Product form:** Magic Mirror / Google Home / Alexa–class **wall glass** (standalone day-0).  
**Family:** [EXPERIENCE.md](EXPERIENCE.md) · [mobile-ami](https://github.com/wilfullyapt/mobile-ami) · [AMI-Stronghold](https://github.com/wilfullyapt/AMI-Stronghold) · [AMI-Kids](https://github.com/wilfullyapt/AMI-Kids)  
Hermes doorway (narthex) is a separate path.

---

## Device setup (native CLI) — start here

Setup is the **native operator CLI** (`ami` → `ami.cli:main`).  
**Shared family contract:** [docs/DEVICE_SETUP.md](docs/DEVICE_SETUP.md)  
**Full operator map:** [docs/SETUP.md](docs/SETUP.md)

### Config SoR

| Path | Role |
|------|------|
| **`~/.ami/ami_config.yaml`** | Live device config (or `$AMI_HOME/ami_config.yaml`) |
| `config_template.yaml` (repo) | Seed only — copied once by setup |
| **`~/.ami/.env`** | Secrets (never printed by CLI) |
| `~/.ami/data/<headspace>/` | Per-organ filespace |
| Ollama library | LLM weights when `llm.backend: ollama` |

### Process A — first boot (headspaces + models)

After code is on the device (clone / install / `rpi_install.sh`):

```bash
# Python 3.11 — install package so `ami` is on PATH
pip install -e .          # or: uv sync
# optional voice STT:
# pip install -e '.[stt]'

ami setup --profile glass --pull
ami doctor
ami run
```

Same commands via module form: `python -m ami.cli setup …`

That writes **glass** headspaces (`corespace`, `markdown`, `neighbors`), model defaults, optional Ollama pull, and runs the health gate.

**Profiles:** `glass` · `desk` · `keep` · `pocket` · `kids`  
(`keep` / `pocket` / `kids` are portable intent for sibling SKUs.)

### Process B — link devices (headspace sync)

```bash
ami setup sync --provider none
# household keep on LAN:
ami setup sync --provider lan --url http://KEEP_IP:4179/v1
# hosted / cloud headspace sync:
ami setup sync --provider cloud --url https://sync.example.com/v1
# then set AMI_SYNC_TOKEN=… in ~/.ami/.env  (CLI never prints secrets)
ami doctor
```

### Setup CLI map

```bash
ami setup --profile glass --pull     # full Process A
ami setup device --profile glass     # headspaces + model defaults only
ami setup models list
ami setup models pull llama3.2:1b
ami setup provider --backend ollama --model llama3.2:1b --pull
ami setup sync --provider none|lan|cloud
ami doctor                           # READY / NOT READY
ami doctor --no-probe
ami run                              # full glass appliance
ami-kiosk                            # alias → ami.main (glass processes)
```

---

## What works today (code truth)

| Area | Status |
|------|--------|
| Device setup | Native `ami setup` / `doctor` — profiles, models, sync provider |
| Builtin headspaces | `corespace`, `markdown`, `neighbors` (glass default); `media`/`company` present |
| Peer routing | System-1 + `delegate_headspace_task` / ask/do/call + turn receipts |
| Skills | Per-headspace `~/.ami/data/<hs>/skills/` (markdown); draft/promote |
| Speak | `routing.speak: auto\|thin\|llm` |
| Inference | `llm.backend: ollama \| xai \| anthropic` |
| STT | `stt.backend: local` (faster-whisper extra) or `google` |
| Hardware | [ASSEMBLY.md](ASSEMBLY.md) · [I2S HAT brief](docs/hardware/PCB_BRIEF_I2S_AUDIO.md) |
| CI | `.github/workflows/headless.yml` |

---

## Dev quickstart

```bash
git clone https://github.com/wilfullyapt/ArtificialModularIntelligence.git
cd ArtificialModularIntelligence
# Python 3.11
uv sync   # or: pip install -e .

# Headless unit tests
PYTHONPATH=. pytest tests/unit -q

# Device config + health (no glass required)
ami setup --profile glass --no-doctor
ami doctor --no-probe

# Full appliance (needs display + mic)
ami run
# or: make dev
```

Entry points:

- **`ami`** — operator CLI (setup, doctor, plugin, release, run)
- **`ami-kiosk` / `python -m ami.main`** — full three-process glass
- `python -m ami.dev` — dev runner with `--ai/--gui/--server/--debug`

### More operator commands

```bash
ami plugin list
ami plugin enable neighbors
ami plugin install user/repo@v1.0.0 --enable
ami plugin validate ./my-plugin
ami release install v0.2.0
ami release activate v0.2.0
ami release rollback
ami secrets check
ami systemd install
ami directory serve
```

Optional C launcher (`make cli`) can wrap the same surface; **prefer Python `ami` for setup**.

---

## Third-party headspaces

1. `ami plugin install <user/repo|url|path>@<tag> [--enable]`
2. Or place a package under `~/.ami/plugins/<id>/` with `plugin.toml` + `__init__.py` exporting `Headspace`
3. Registry expects a **git tag** on third-party dirs (install creates one)
4. Restart AMI after enable

Authoring: [docs/HEADSPACE_PLUGIN.md](docs/HEADSPACE_PLUGIN.md) · template `templates/headspace/` · public [ami-headspace-template](https://github.com/wilfullyapt/ami-headspace-template)

---

## Layout

```text
~/.ami/
  ami_config.yaml          # device SoR
  .env                     # secrets (presence-only in doctor)
  plugins/                 # third-party headspaces
  releases/                # CURRENT, PREVIOUS, <tag>/
  data/<headspace>/        # filespace + skills/
  conversations/           # turn receipts
  resources/models/        # local cache (not Ollama weights)
ami/
  builtin/                 # corespace, markdown, neighbors, …
  builtin/old/             # attic — not loaded
  day0/                    # bootstrap, device profiles, provider setup
  lifecycle/               # plugin contract, install, release plane
  headspace/               # Primitive, hub, skills
  ai/                      # Brain, Listener, System-1, speak
  cli.py                   # native operator CLI
```

---

## Docs

| Doc | What |
|-----|------|
| [docs/DEVICE_SETUP.md](docs/DEVICE_SETUP.md) | **Shared** Process A/B + config keys (family SoR) |
| [docs/SETUP.md](docs/SETUP.md) | Full install / first run |
| [docs/APPLIANCE_SPINE.md](docs/APPLIANCE_SPINE.md) | Lifecycle roadmap (A–E, P0, S1, Ops) |
| [docs/NEIGHBORS_CONTRACT.md](docs/NEIGHBORS_CONTRACT.md) | Mesh + directory |
| [EXPERIENCE.md](EXPERIENCE.md) | Organ BOM per SKU |

---

## Inspired by

e/acc community · MagicMirror2 · Obsidian (files > app)
