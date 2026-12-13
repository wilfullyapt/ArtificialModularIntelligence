# Artificial Modular Intelligence

**AMI** is an in-home AI companion (typically Raspberry Pi + monitor) built around **Headspaces**: modular plugins that can provide LLM tools, a PyQt glass widget, and/or a Flask blueprint.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Product form:** Magic Mirror / Google Home / Alexa–class **wall glass** (standalone day-0).  
**Family:** [EXPERIENCE.md](EXPERIENCE.md) · [mobile-ami](https://github.com/wilfullyapt/mobile-ami) · [AMI-Stronghold](https://github.com/wilfullyapt/AMI-Stronghold) · [AMI-Kids](https://github.com/wilfullyapt/AMI-Kids)  
Hermes doorway (narthex) is a separate path.

---

## Device setup (native CLI) — start here

**Two layers** (full detail: [docs/INSTALL_AND_CONFIG.md](docs/INSTALL_AND_CONFIG.md) · [docs/HEADSPACES.md](docs/HEADSPACES.md) · [docs/INSTALL_VS_CONFIG.md](docs/INSTALL_VS_CONFIG.md)):

| Layer | Command | sudo? | Writes |
|-------|---------|-------|--------|
| **Install** | `ami install` / `rpi_install.sh` | apt only | code + system deps |
| **Config** | **`ami config`** (`setup` = alias) | **never** | `~/.ami/config.yaml` + `.env` |

### Config SoR

| Path | Role |
|------|------|
| **`~/.ami/config.yaml`** | Live device config (legacy `ami_config.yaml` still read) |
| **`~/.ami/.env`** | Secrets only (API keys — never printed) |
| `~/.ami/data/<headspace>/` | Headspace filespace |
| `config.yaml` in repo | Template seed |

### First boot (glass production)

```bash
# Layer 1 — install (may sudo apt)
AMI_BRANCH=prod bash rpi_install.sh
# or: ami install --branch prod

# Layer 2 — config (NO sudo)
ami config --profile glass
ami config provider --backend xai --open-console --api-key '…'
ami config audio --list
ami config audio --input-name USB --output-name USB
ami config audio --test-speaker
ami config audio --test-mic
ami doctor
ami run
```

Glass defaults: headspaces `corespace`, `markdown`, `neighbors`, `keeper`, `hearth`, `teacher`; LLM **xAI** `grok-2-latest`; USB via `audio.*` in **config.yaml**.

```bash
ami config show
ami config device --profile glass
ami config provider --backend xai|openai|anthropic|ollama
ami config audio --list
ami config audio --test-speaker          # hear a 440 Hz beep
ami config audio --test-mic              # capture ~2s; levels + ~/.ami/logs/mic-test.wav
ami config audio --test                  # speaker then mic
ami config sync --provider none|lan|cloud
ami doctor
```

## What works today (code truth)

| Area | Status |
|------|--------|
| Device setup | Native `ami config` / `doctor` — profiles, providers, audio, sync |
| Builtin headspaces | glass: corespace, markdown, neighbors, **keeper**, **hearth**, **teacher**; media/company optional |
| USB audio | `audio.*` in config.yaml; `ami config audio`; **`--test-mic` / `--test-speaker` / `--test`** |
| Peer routing | System-1 + `delegate_headspace_task` / ask/do/call + turn receipts |
| Skills | Per-headspace `~/.ami/data/<hs>/skills/` (markdown); draft/promote |
| Speak | `routing.speak: auto\|thin\|llm`; WAV play honors `audio.output_*` |
| Inference | `llm.backend: ollama \| xai \| openai \| anthropic` |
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
