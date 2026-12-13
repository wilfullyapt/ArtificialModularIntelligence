# HEADSPACES — integration, storage, sync (excruciating detail)

**Config path SoR:** `~/.ami/config.yaml`  
(legacy `ami_config.yaml` still *read*; new writes always prefer `config.yaml`)

Related: [INSTALL_AND_CONFIG.md](INSTALL_AND_CONFIG.md) · [INSTALL_VS_CONFIG.md](INSTALL_VS_CONFIG.md) · [DEVICE_SETUP.md](DEVICE_SETUP.md)

---

## 1. What a headspace is

A **headspace** is an AMI **organ**: a first-class domain unit with:

| Piece | Location | Purpose |
|-------|----------|---------|
| **Code package** | `ami/builtin/<id>/` or `~/.ami/plugins/<id>/` | Python tools + optional GUI/Blueprint |
| **EXAMPLES** | package `__init__.py` | System-1 routing catalog (L1) |
| **@ami_tool methods** | `headspace.py` | Deterministic tools agent/RPC can call |
| **Filespace** | `~/.ami/data/<id>/` | Durable state owned by that organ |
| **Skills** | `…/skills/*.md` | Procedural markdown (seed once from builtin) |
| **Settings** | optional settings class | Typed knobs |

It is **not** a Hermes profile, not a Peerless Circuits subprocess, and not the VoxMetrica gallery.

---

## 2. Declared in `config.yaml` (used + synced)

Canonical block (written by `ami config --profile glass`):

```yaml
# ~/.ami/config.yaml

device:
  profile: glass
  planned_headspaces: [corespace, markdown, neighbors, keeper, hearth, teacher]

headspaces:
  enabled: [corespace, markdown, neighbors, keeper, hearth, teacher]
  entry: [corespace]
  planned: [corespace, markdown, neighbors, keeper, hearth, teacher]
  # organs whose filespace may sync across devices (Process B)
  sync: [markdown, hearth, teacher, corespace]
  filespace_root: ~/.ami/data

# Flat mirrors — Brain + PluginRegistry still read these today:
enabled_headspaces: [corespace, markdown, neighbors, keeper, hearth, teacher]
entry_headspaces: [corespace]

sync:
  provider: none          # none | lan | cloud
  endpoint: ""
  token_env: AMI_SYNC_TOKEN
  scope: [headspaces, skills, markdown, hearth]
```

| Key | Meaning |
|-----|---------|
| `headspaces.enabled` / `enabled_headspaces` | Organs **loaded** this boot |
| `headspaces.entry` / `entry_headspaces` | Human **front doors** (must be ⊆ enabled) |
| `headspaces.planned` | North-star list (may exceed enabled) |
| `headspaces.sync` | Organs allowed to participate in multi-device sync |
| `sync.provider` | Transport: `none` \| `lan` \| `cloud` |
| `sync.scope` | Payload classes (headspaces, skills, …) |

**Enable is config, not disk.** Discovering a builtin package does **not** activate it. Only the enable list does.

Keep `headspaces.enabled` and `enabled_headspaces` **aligned** (profile apply does this for you).

---

## 3. Glass production organ set

| id | Job | Filespace emphasis | Default glass |
|----|-----|--------------------|---------------|
| **corespace** | time, timers, reminders; adult default door | reminders JSON | ON + **entry** |
| **markdown** | lists, notes, QR | list markdown | ON |
| **neighbors** | LAN mesh + optional directory client | peer store | ON |
| **keeper** | system knower: doctor / releases / explain | `operator_notes.md` | ON |
| **hearth** | family coordination board | `board.json`, household notes | ON |
| **teacher** | child lessons / progress | `lessons/`, `state/<speaker_id>/` | ON |
| **media** | media intents | — | OFF |
| **company** | founder goals board | — | OFF (desk profile) |

Teacher is educational and guest-safe without Vox. When a Vox identity claim lands, pass `speaker_id` so progress is keyed per child.

---

## 4. One human turn — how headspaces are *used*

```text
USB mic  (audio.input_device_index / input_device_name from config.yaml)
   → Listener (ami/ai/listener.py)
   → Brain.query (ami/ai/brain.py)
        → System1Router.route  (pure; EXAMPLES + skill triggers)
        → high-conf tool?
              hub.call_tool + thin speak
        → else entry headspace.query (skills injected)
              → tools | ask | do | delegate_headspace_task
                   → System-1 again among ENABLED organs
        → speak (text path today; TTS out uses audio.output_* when wired)
        → TurnReceipt → ~/.ami/conversations/.../turns/
```

### Routing rules (shipped)

- `entry_headspaces ⊆ enabled_headspaces`
- Non-entry organs are reachable via **delegate** or high-conf direct tool
- `delegate_headspace_task` = **new** subtask string (strange loop, depth budget)
- Meta-tools cannot RPC-recurse through the hub

### Peer gears on every headspace (when hub bound)

| Gear | Tool |
|------|------|
| Universal | `delegate_headspace_task` |
| Fast | `call_headspace_tool(hs, tool, args_json)` |
| Judgment | `ask_headspace` / `do_headspace` |

---

## 5. Discover → load lifecycle

1. **Discover** — `PluginCache` scans `ami/builtin/*` (skip `old`) + `~/.ami/plugins/*`
2. **Activate** — name ∈ `enabled_headspaces`
3. **Import** — package `Headspace` export (lazy `__getattr__` OK)
4. **Bind** — Brain/hub attach turn + peer tools
5. **Filespace** — `Config.headspace_data_dir / <id>` = `~/.ami/data/<id>/`
6. **Skills** — `SkillStore` seeds from builtin `skills/` **copy-once** into filespace

Code pointers:

- Registry: `ami/core/registry.py`
- Headspace ABC: `ami/headspace/headspace.py`
- Hub/peers: `ami/headspace/hub.py`
- System-1: `ami/ai/routing/system1.py`
- Brain: `ami/ai/brain.py`
- Profiles: `ami/day0/device_setup.py`

---

## 6. On-disk layout

```text
~/.ami/
  config.yaml                 # SoR
  .env                        # secrets only
  data/
    corespace/                # reminders, soul
    markdown/                 # lists
    neighbors/                # peer_id, peer store
    keeper/operator_notes.md
    hearth/board.json
    hearth/household_notes.md
    teacher/lessons/*.md
    teacher/state/<speaker_id>/progress.json
    <id>/skills/              # active skills
    <id>/skills/drafts/       # HITL promote
  plugins/<id>/               # third-party organs
  conversations/              # turn receipts
  logs/
  releases/                   # CURRENT / PREVIOUS
```

Third-party install:

```bash
ami plugin install user/repo@tag
ami plugin enable <id>
```

---

## 7. Family organs fleshed on this branch

### keeper (system knower)

Tools: `doctor_summary`, `list_enabled_headspaces`, `release_status`, `explain_capabilities`, `write_keeper_note`  
Wall: **read-mostly** — no Proxmox / ClusterMCP mutate.

### hearth (family board)

Tools: `list_board`, `add_item`, `complete_item`, `household_note`  
Wall: **no bank secrets** / full account numbers.

### teacher (lessons)

Tools: `list_lessons`, `start_lesson`, `mark_lesson_done`, `progress_for`, `safe_quiz`  
Wall: educational allowlist; progress keyed by `speaker_id` (`guest` until Vox).

Packages:

- `ami/builtin/keeper/`
- `ami/builtin/hearth/`
- `ami/builtin/teacher/`

---

## 8. Sync policy (in config **now**; wire protocol next)

```yaml
headspaces:
  sync: [markdown, hearth, teacher, corespace]
sync:
  provider: none     # lan | cloud when keep/cloud exist
  endpoint: ""
  token_env: AMI_SYNC_TOKEN
  scope: [headspaces, skills, markdown, hearth]
```

| Syncs | Usually local-only |
|-------|--------------------|
| markdown, hearth, teacher, corespace reminders | keeper (device truth), neighbors peer_id |

`ami.sync/v1` bytes can land later. **Siblings must honor these keys** when forking.

CLI:

```bash
ami config sync --provider none
ami config sync --provider lan --url http://KEEP_IP:4179/v1
ami config sync --provider cloud --url https://sync.example/v1
```

---

## 9. How to change headspaces after first config

```bash
ami plugin list
ami plugin enable media
ami plugin disable teacher
# or hand-edit ~/.ami/config.yaml — keep headspaces.enabled ↔ enabled_headspaces aligned
ami doctor
# restart: ami run / systemctl --user restart ami.service
```

Reset glass production set:

```bash
ami config --profile glass
# re-apply provider + audio after reset if needed
```

---

## 10. Testing without glass hardware

```bash
PYTHONPATH=. python -c "from ami.builtin.keeper import Headspace, EXAMPLES; print(EXAMPLES[0])"
pytest tests/unit/test_family_organs_audio.py -q
```

Headless CI does not need PyQt for keeper/hearth/teacher (no GUI export required).

---

## 11. Diagram

```text
                 ~/.ami/config.yaml
           ┌────────────┴────────────┐
           │ enabled_headspaces
           │ headspaces.sync
           │ audio.*   llm.*   sync.*
           └────────────┬────────────┘
                        │
     ┌──────────────────┼──────────────────┐
     ▼                  ▼                  ▼
 ami/builtin/     ~/.ami/plugins/    ~/.ami/data/<id>/
 (code + seed)    (3rd party)        (state + skills)
     │                  │                  │
     └──────────────────┴────────┬─────────┘
                                 ▼
                    Brain + System-1 + Hub
                                 │
                    receipts → conversations/
```
