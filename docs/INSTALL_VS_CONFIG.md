# INSTALL vs CONFIG — AMI glass (production)

**Branch intent:** `feat/install-config-align`  
**Sudo boundary:** install may need root for apt; **config never needs sudo**.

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
- set cloud provider

---

## Layer 2 — Config (AMI product — no sudo)

**SoR file:** `~/.ami/config.yaml`  
(legacy `~/.ami/ami_config.yaml` still read; migrated on write)

**Secrets:** `~/.ami/.env` only

```bash
ami config --profile glass
ami config provider --backend xai --open-console --api-key '…'
ami doctor
ami run
```

`ami setup` is an **alias** of `ami config`.

### What `ami config --profile glass` writes

| Key | Glass production default |
|-----|--------------------------|
| `device.profile` | `glass` |
| `enabled_headspaces` | `corespace`, `markdown`, `neighbors` |
| `entry_headspaces` | `corespace` |
| `device.planned_headspaces` | + keeper, hearth, teacher (future) |
| `llm.backend` | **`xai`** |
| `llm.model` | `grok-2-latest` |
| `stt.backend` / `model` | `local` / `tiny` |
| `sync.provider` | `none` |

### Providers (console OAuth → API key)

| Backend | Env key | Console |
|---------|---------|---------|
| **xai** (default glass) | `XAI_API_KEY` | https://console.x.ai/ |
| openai | `OPENAI_API_KEY` | platform.openai.com |
| anthropic | `ANTHROPIC_API_KEY` | console.anthropic.com |
| ollama | (none) | local pull |

```bash
ami config provider --backend xai --open-console
# log in at console, create key, then:
ami config provider --backend xai --api-key 'xai-…'
# value never printed by doctor/secrets
```

True in-CLI OAuth device flow is **not** shipped (no app client IDs). Browser console login + API key is the supported path.

---

## Headspaces — which, where, how

### Which (glass production)

| id | Role | Enabled day-0 |
|----|------|----------------|
| **corespace** | time / adult entry | yes |
| **markdown** | lists / notes / QR | yes |
| **neighbors** | LAN mesh | yes |
| media / company | optional | no (desk may enable company) |
| keeper / hearth / teacher | planned family OS | listed in `planned_headspaces` only until built |

### Store where

```text
~/.ami/config.yaml              # enable lists + llm/stt/sync (SoR)
~/.ami/data/<headspace_id>/     # filespace: skills, state, organ data
~/.ami/data/<hs>/skills/        # active skill markdown (seeded from builtin)
~/.ami/plugins/<id>/            # third-party headspaces
ami/builtin/<id>/               # first-party code (git)
```

### How initialized

1. `ami config --profile glass` sets `enabled_headspaces` in **config.yaml**  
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
# USB mic/spk: set OS default devices until ami config audio ships
ami doctor
ami run
```

---

## Fork later

Sibling SKUs keep the same split and keys; only default `--profile keep|pocket|kids` and enable lists change.
