# INSTALL vs CONFIG — AMI glass (production)

**Sudo boundary:** install may need root for apt; **config never needs sudo**.  
**Path SoR:** `~/.ami/config.yaml` (legacy `ami_config.yaml` still read).

**Excruciating detail:** [INSTALL_AND_CONFIG.md](INSTALL_AND_CONFIG.md) · [HEADSPACES.md](HEADSPACES.md)

---

## Layer 1 — Install (system)

**May use `sudo`** only for OS packages (build tools, PortAudio, GL).

```bash
# On Pi (recommended):
AMI_BRANCH=prod bash rpi_install.sh
# or:
ami install --branch prod          # wraps same script; apt may prompt sudo
ami install --skip-apt             # deps already present
```

Install does:

- apt deps (optional skip)
- clone/fetch repo @ **prod**
- `uv sync` / package so `ami` is on PATH
- optional STT extra, optional user systemd unit

Install does **not**:

- write LLM keys
- choose headspaces
- set USB mic/speaker
- set cloud provider / sync

---

## Layer 2 — Config (AMI product — no sudo)

**SoR file:** `~/.ami/config.yaml`  
**Secrets:** `~/.ami/.env` only

```bash
ami config --profile glass
ami config provider --backend xai --open-console --api-key '…'
ami config audio --list
ami config audio --input-name USB --output-name USB
ami doctor
ami run
```

`ami setup` is an **alias** of `ami config`.

### What `ami config --profile glass` writes

| Key | Glass production default |
|-----|--------------------------|
| `device.profile` | `glass` |
| `enabled_headspaces` / `headspaces.enabled` | corespace, markdown, neighbors, **keeper**, **hearth**, **teacher** |
| `entry_headspaces` / `headspaces.entry` | `corespace` |
| `headspaces.sync` | markdown, hearth, teacher, corespace |
| `device.planned_headspaces` | same family set |
| `llm.backend` | **`xai`** |
| `llm.model` | `grok-2-latest` |
| `stt.backend` / `model` | `local` / `tiny` |
| `audio.*` | defaults; fill via `ami config audio` |
| `sync.provider` | `none` |

### USB mic + speaker

```bash
ami config audio --list
ami config audio --input-index N --output-index M
# or:
ami config audio --input-name USB --output-name USB
# verify hardware:
ami config audio --test-speaker
ami config audio --test-mic
ami config audio --test
```

Writes `audio.input_device_*` / `audio.output_device_*` into **config.yaml**.  
Listener opens the mic with `input_device_index`. WAV playback helper uses `output_device_index`.

### Providers (console OAuth → API key)

| Backend | Env key | Console |
|---------|---------|---------|
| **xai** (default glass) | `XAI_API_KEY` | https://console.x.ai/ |
| openai | `OPENAI_API_KEY` | platform.openai.com |
| anthropic | `ANTHROPIC_API_KEY` | console.anthropic.com |
| ollama | (none) | local pull |

```bash
ami config provider --backend xai --open-console
ami config provider --backend xai --api-key 'xai-…'
```

True in-CLI OAuth device flow is **not** shipped. Browser console + API key is supported.

---

## Headspaces — which, where, how

See **[HEADSPACES.md](HEADSPACES.md)** for full lifecycle (discover → load → route → filespace → sync).

### Which (glass production)

| id | Role | Enabled day-0 |
|----|------|----------------|
| **corespace** | time / adult entry | yes |
| **markdown** | lists / notes / QR | yes |
| **neighbors** | LAN mesh | yes |
| **keeper** | system knower / doctor explain | yes |
| **hearth** | family coordination board | yes |
| **teacher** | child lessons | yes |
| media / company | optional | no |

### Store where

```text
~/.ami/config.yaml              # enable + sync + audio + llm (SoR)
~/.ami/data/<headspace_id>/     # filespace: skills, state, organ data
~/.ami/data/<hs>/skills/        # active skill markdown (seeded from builtin)
~/.ami/plugins/<id>/            # third-party headspaces
ami/builtin/<id>/               # first-party code (git)
```

### How initialized

1. `ami config --profile glass` sets `enabled_headspaces` **and** `headspaces.{enabled,entry,sync}` in **config.yaml**
2. Creates `~/.ami/data/<id>/` for each enabled id
3. Runtime `PluginRegistry` loads builtins whose names are enabled
4. Skills copy-once from `ami/builtin/<id>/skills/` into filespace on first use

---

## Metal order (home glass)

```bash
# 1) install (sudo only for apt)
AMI_BRANCH=prod bash rpi_install.sh
# 2) config (no sudo)
ami config --profile glass
ami config provider --backend xai --open-console --api-key "$XAI_API_KEY"
ami config audio --list
ami config audio --input-name USB --output-name USB
ami doctor
ami run
```

---

## Fork later

Sibling SKUs keep the same split and keys; only default `--profile keep|pocket|kids` and enable lists change.
