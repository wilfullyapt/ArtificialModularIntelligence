# EXPERIENCE — AMI (home glass)

**SKU id:** `ami-glass` (repo: ArtificialModularIntelligence)  
**Form:** Pi + monitor / **Magic Mirror–class glass** + mic/speakers — **Google Home / Alexa competitor** for the wall  
**Role in family:** Primary **face** of the household companion OS — always-visible presence, voice + touch, modular Headspaces  

**Siblings**

| Product | Repo | Role |
|---------|------|------|
| AMI-Stronghold | [AMI-Stronghold](https://github.com/wilfullyapt/AMI-Stronghold) | Proxmox + AI keep / ward / deep sync SoR |
| mobile-ami | [mobile-ami](https://github.com/wilfullyapt/mobile-ami) | Parent / personal handheld |
| AMI-Kids | [AMI-Kids](https://github.com/wilfullyapt/AMI-Kids) | Screenless child device |

## Human experience

Walk up to the glass. Speak or glance. AMI routes through **System-1** into the right **headspace** (organ). It is not a single chatbot with plugins taped on — organs own household domains, can delegate to each other under depth budget, and keep skills in filespace.

Standalone day-0 works **without** Stronghold. When a keep exists, glass pairs for heavier inference, ward status, and multi-device sync.

## Headspaces — shipped today vs target

### Shipped in tree (`ami/builtin/`)

| id | Family default | Job on glass |
|----|----------------|--------------|
| **corespace** | ON | Time, timers, reminders, **default adult entry**, update |
| **markdown** | ON | Lists, notes, QR |
| **neighbors** | ON | LAN mesh peers + optional internet directory client |
| **media** | OFF | Media intents |
| **company** | OFF | Founder/goals board (lab) |

### Target family OS organs (craft next — see spine pack)

| id | Family default | Job on glass |
|----|----------------|--------------|
| **keeper** | ON | System knower: doctor, releases, mesh explain (read-mostly) |
| **hearth** | ON | Family coordination (+ later consented money *surface*) |
| **teacher** | ON (after Vox path) | Child entry + lessons; primary when claim = child |
| **builder** | OFF | Desk/craft only |
| **ward** | thin client | “Are we protected?” status from keep — full ward brain on AMI-Stronghold |
| **forge UX** | later on keeper | Promote/inspect skill & router drafts (HITL) |

**Never AMI headspaces:** Hermes profiles, VoxMetrica gallery, narthex/Portunus, ClusterMCP mutate, Tyche.

### Entry (target)

```yaml
enabled_headspaces: [corespace, markdown, neighbors, keeper, hearth, teacher]
entry_headspaces: [corespace]   # adult / unknown
# child Vox claim → runtime entry bias to teacher
```

Phased honesty: keep shipped three enabled until new organs load.

## Sync (glass)

| With | What |
|------|------|
| AMI-Stronghold | Household lists, hearth, teacher progress, promoted skills; optional offload LLM |
| mobile-ami | Personal vs household split; pair presence |
| AMI-Kids | Not direct primary — via keep/parent policy |
| Never | Secrets, biometrics gallery, drafts pre-promote |

## Crons (glass)

- corespace reminder tick  
- neighbors announce / TTL  
- keeper light doctor (if organ present)  
- no heavy forge train on Pi glass by default (keep owns nightly eval)

## Models / compute (glass)

- Optional local small LLM (Pi + AI HAT) **and/or** cloud **and/or** keep Ollama URL  
- STT local tiny/base · Piper TTS  
- S1 router = **rules** (no router weight download v1)  
- Audio: interim USB → custom I2S HAT (see `docs/hardware/`)

## Code truth vs this doc

Runtime today: Brain + S1 + corespace/markdown/neighbors (+ optional media/company).  
This EXPERIENCE file is the **product north star** for organ mix; implementation tracks `feat/ami-spine` and keep/kids repos.

## Next code

See [docs/NEXT_EXPERIENCE.md](docs/NEXT_EXPERIENCE.md).
