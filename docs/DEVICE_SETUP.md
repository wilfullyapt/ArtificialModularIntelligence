# DEVICE_SETUP — standard on-device configuration (AMI family)

**SoR repo:** ArtificialModularIntelligence  
**Audience:** every custom AMI device (glass, keep, pocket, kids)  
**Implement first here; sibling repos must mirror the same CLI nouns and config keys.**

---

## Two processes (do not reorder)

### Process A — after the repo is on the device

Standardize **headspaces** and **model downloads** before any SKU-specific features.

```bash
# Clone / install code, then:
ami config --profile glass --pull
ami doctor
ami run
```

What `setup --profile …` always does:

1. Ensure `~/.ami/` layout + `config.yaml` + `.env` scaffold  
2. Write **`device.profile`**, **`enabled_headspaces` / `entry_headspaces`**, and **`headspaces.{enabled,entry,sync}`** from the profile
2b. Seed **`audio.*`** defaults (USB mic/spk set later via `ami config audio`)  
3. Write default **`llm` / `stt`** for that profile  
4. Default **`sync.provider`** (glass=`none`, keep/pocket/kids=`lan`)  
5. Create `~/.ami/data/<headspace>/` dirs  
6. Optional **`--pull`**: download the configured Ollama chat model  
7. Optional **`ami doctor`**: READY / NOT READY gate  

### Process B — user links devices (headspace sync provider)

This is **not** first boot. It is when the household connects devices so headspaces/skills/lists stay aligned.

```bash
# Standalone (no multi-device):
ami config sync --provider none

# Home keep on LAN:
ami config sync --provider lan --url http://192.168.0.50:4179/v1

# Hosted / cloud headspace sync:
ami config sync --provider cloud --url https://sync.example.com/v1
# then put bearer in ~/.ami/.env as AMI_SYNC_TOKEN=…  (never printed by CLI)
ami doctor
```

---

## Config keys (stable contract)

```yaml
device:
  profile: glass          # glass | desk | keep | pocket | kids
  planned_headspaces: []  # north-star list (may exceed shipped builtins)

enabled_headspaces: []    # what this device loads
entry_headspaces: []      # human front doors ⊆ enabled

llm:
  backend: ollama         # ollama | xai | anthropic
  model: llama3.2:1b
  ollama_base_url: http://127.0.0.1:11434/v1

stt:
  backend: local
  model: tiny

sync:
  provider: none          # none | lan | cloud
  endpoint: ""            # required for cloud; recommended for lan
  token_env: AMI_SYNC_TOKEN
  scope: [headspaces, skills, markdown, hearth]
```

Secrets stay in `~/.ami/.env` — presence only in doctor/secrets check.

---

## Profiles

| id | Day-0 enable (this monorepo) | Intent |
|----|------------------------------|--------|
| **glass** | corespace, markdown, neighbors | Wall Magic Mirror / Alexa-class |
| **desk** | + company | Builder desk |
| **keep** | portable full list (ward/forge/…) | AMI-Stronghold — organs may warn until shipped |
| **pocket** | portable (courier/…) | mobile-ami |
| **kids** | portable teacher-first | AMI-Kids |

Glass/desk **only enable shipped builtins** so first boot never depends on unbuilt organs.  
`device.planned_headspaces` still records the family target.

---

## CLI map

| Command | Process |
|---------|---------|
| `ami setup --profile glass --pull` | A full |
| `ami setup device --profile glass` | A headspaces only |
| `ami setup models pull [name]` | A models |
| `ami setup provider --backend …` | A provider override |
| `ami setup sync --provider …` | B |
| `ami doctor` | Gate both |

---

## Sibling repo rule

Before per-SKU feature branches in AMI-Stronghold / mobile-ami / AMI-Kids:

1. Copy this contract (same keys, same process A/B order)  
2. Map `setup --profile keep|pocket|kids` to local package entrypoints  
3. Do **not** invent alternate enable-list shapes  

Runtime sync protocol bytes can land later; **config + setup UX must be standard first**.
