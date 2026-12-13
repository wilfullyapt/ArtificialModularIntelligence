# INSTALL + CONFIG after cloning AMI (glass production) — full detail

**Path SoR:** live device config is always **`~/.ami/config.yaml`**.  
(Legacy `~/.ami/ami_config.yaml` is still *read* if present; new writes go to `config.yaml`.)

**Sudo rule:** only **install** may use sudo (apt). **config never uses sudo.**

---

## 0. Mental model (two layers)

```text
git clone / rpi_install / ami install     ← Layer 1 INSTALL (system + package)
        │
        ▼
ami config …                             ← Layer 2 CONFIG (product identity)
        │
        ▼
ami doctor → ami run / systemd           ← Layer 3 RUN
```

| Layer | Who | Needs root? | Artifact |
|-------|-----|-------------|----------|
| **Install** | OS + Python packaging | **apt only** | checkout, venv, `ami` on PATH |
| **Config** | AMI product | **no** | `~/.ami/config.yaml`, `.env`, `data/<hs>/` |
| **Run** | runtime | no | processes AI + Flask + GUI |

---

## 1. Layer 1 — Install (after you have a Pi / Linux glass)

### 1.1 What install is responsible for

- Build tools, PortAudio, OpenGL/X libs (apt)
- Git checkout of **prod** (or pinned branch)
- `uv sync` / installable package so console scripts exist:
  - `ami` → `ami.cli:main` (operator)
  - `ami-kiosk` → `ami.main:main` (glass)
- Optional `[stt]` (faster-whisper)
- Optional user systemd unit file (enable is still user choice)

### 1.2 What install is **not** responsible for

- XAI / OpenAI / Anthropic keys
- Which headspaces are on
- USB mic/speaker indices
- Sync provider URL

### 1.3 Commands

```bash
# Recommended on Pi (sudo only when apt runs):
AMI_BRANCH=prod bash rpi_install.sh

# Equivalent wrapper:
ami install --branch prod
ami install --skip-apt          # if deps already present
```

Env knobs on `rpi_install.sh`:

| Env | Default | Meaning |
|-----|---------|---------|
| `AMI_BRANCH` | **prod** | git branch |
| `AMI_REPO_DIR` | `~/ArtificialModularIntelligence` | checkout path |
| `AMI_REPO_URL` | official GH | origin |
| `AMI_SKIP_APT` | 0 | skip sudo apt |
| `AMI_WITH_STT` | 1 | install whisper extra |
| `AMI_INSTALL_SYSTEMD` | 1 | write user unit |
| `AMI_REQUIRE_PI` | 1 (script) / 0 via `ami install` | refuse non-Pi |

### 1.4 Success criteria for install

```bash
which ami
ami --help
# config file may not exist yet — that is OK
```

---

## 2. Layer 2 — Config (no sudo) — glass production path

### 2.1 Files written

| Path | Role |
|------|------|
| **`~/.ami/config.yaml`** | **SoR** — profile, headspaces, llm/stt, audio, sync, routing |
| **`~/.ami/.env`** | Secrets only (`XAI_API_KEY`, …) — never printed |
| `~/.ami/data/<headspace>/` | Per-organ filespace (skills, board, lessons, …) |
| `~/.ami/conversations/` | Turn receipts JSON |
| `~/.ami/logs/` | Logs |
| `~/.ami/plugins/` | Third-party headspaces |
| `~/.ami/releases/` | Side-by-side core releases |
| `~/.ami/resources/models/` | OWW / local cache (not Ollama weights) |

Repo seed templates: `config.yaml` and `config_template.yaml` (same content).

### 2.2 One-shot glass config

```bash
ami config --profile glass
# providers (xAI default already in profile):
ami config provider --backend xai --open-console
ami config provider --backend xai --api-key "$XAI_API_KEY"
# USB mic + speaker:
ami config audio --list
ami config audio --input-name USB --output-name USB
# or by PortAudio index:
# ami config audio --input-index 2 --output-index 2
ami doctor
ami config show
ami run
```

`ami setup` is a **full alias** of `ami config`.

### 2.3 Glass defaults in `config.yaml`

```yaml
device:
  profile: glass

headspaces:
  enabled: [corespace, markdown, neighbors, keeper, hearth, teacher]
  entry: [corespace]
  planned: [corespace, markdown, neighbors, keeper, hearth, teacher]
  sync: [markdown, hearth, teacher, corespace]
  filespace_root: ~/.ami/data

enabled_headspaces:   # Brain/registry still read these flat keys
  - corespace
  - markdown
  - neighbors
  - keeper
  - hearth
  - teacher
entry_headspaces:
  - corespace

llm:
  backend: xai
  model: grok-2-latest

audio:
  sample_rate: 16000
  channels: 1
  chunk: 1280
  input_device_index: null    # set after `ami config audio`
  output_device_index: null
  input_device_name: ""
  output_device_name: ""

sync:
  provider: none             # none | lan | cloud
  endpoint: ""
  token_env: AMI_SYNC_TOKEN
```

### 2.4 Providers

| Backend | Env key | How you authenticate |
|---------|---------|----------------------|
| **xai** (glass default) | `XAI_API_KEY` | Browser OAuth at console.x.ai → create API key → `ami config provider --api-key` |
| openai | `OPENAI_API_KEY` | platform.openai.com keys |
| anthropic | `ANTHROPIC_API_KEY` | console.anthropic.com keys |
| ollama | — | local; `ami config models pull …` |

In-CLI OAuth device-code without app client IDs is **not** shipped. Console login + API key is intentional.

### 2.5 USB mic / speaker

```bash
ami config audio --list
ami config audio --input-index N --output-index M
ami config audio --input-name "USB" --output-name "USB"
# hardware self-tests (uses devices from config.yaml):
ami config audio --test-speaker              # 440 Hz beep on configured out
ami config audio --test-mic                  # 2s capture; peak/rms + mic-test.wav
ami config audio --test                      # speaker then mic
ami config audio --test-mic --seconds 3 --save /tmp/mic.wav
ami config audio --test-speaker --hz 880 --seconds 1
```

Writes `audio.*` in **`config.yaml`**. Listener opens PortAudio with `input_device_index` when set (else system default).

Speaker playback path still largely follows OS default until a dedicated TTS output binder uses `output_device_index` (index is stored for that next step).

### 2.6 Doctor gate

```bash
ami doctor              # probes provider readiness
ami doctor --no-probe   # paths only
```

Exit 1 if config missing, cloud key missing (when backend is cloud), ollama model missing (when ollama), etc.

---

## 3. Multi-device sync (Process B — still config, still no sudo)

```bash
ami config sync --provider none
ami config sync --provider lan --url http://KEEP_IP:4179/v1
ami config sync --provider cloud --url https://sync.example/v1
# AMI_SYNC_TOKEN in .env for cloud
```

**Which headspaces sync** is defined in config:

```yaml
headspaces:
  sync: [markdown, hearth, teacher, corespace]
sync:
  scope: [headspaces, skills, markdown, hearth]
```

Runtime wire protocol (`ami.sync/v1`) can land later; **policy is already in config.yaml**.

---

## 4. End-to-end after clone (copy-paste)

```bash
# --- INSTALL ---
git clone https://github.com/wilfullyapt/ArtificialModularIntelligence.git
cd ArtificialModularIntelligence
git checkout prod
# Pi full path:
AMI_BRANCH=prod bash rpi_install.sh
# Desk without apt:
# pip install -e '.[stt]' && hash -r

# --- CONFIG (no sudo) ---
ami config --profile glass
ami config provider --backend xai --open-console --api-key "$XAI_API_KEY"
ami config audio --list
ami config audio --input-name USB --output-name USB
ami doctor
ami config show

# --- RUN ---
ami run
# or: systemctl --user enable --now ami.service
```

---

## 5. Hand-edit rules

Allowed without CLI:

```bash
nano ~/.ami/config.yaml     # product settings
nano ~/.ami/.env            # secrets only
ami doctor                  # always re-validate
```

Never commit `.env` or a filled home `config.yaml`.

---

## 6. Fork story later

Sibling SKUs keep the same install/config split and the same `config.yaml` keys.  
Only default `device.profile` and `headspaces.enabled` change (`keep` / `pocket` / `kids`).
