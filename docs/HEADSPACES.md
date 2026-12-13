# HEADSPACES — glass storage & enablement

## Enable list (config SoR)

```yaml
# ~/.ami/config.yaml
device:
  profile: glass
  planned_headspaces: [corespace, markdown, neighbors, keeper, hearth, teacher]

enabled_headspaces:
  - corespace
  - markdown
  - neighbors

entry_headspaces:
  - corespace
```

Written by: `ami config --profile glass` or `ami config device --profile glass`  
Mutated later by: `ami plugin enable|disable <name>`

## On-disk layout

| Path | Owner | Contents |
|------|--------|----------|
| `ami/builtin/<id>/` | git | Headspace package code + seed `skills/*.md` |
| `~/.ami/data/<id>/` | device | Runtime filespace (created at config) |
| `~/.ami/data/<id>/skills/` | device | Active skills (copy-once from builtin) |
| `~/.ami/data/<id>/skills/drafts/` | device | Draft skills pending HITL promote |
| `~/.ami/plugins/<id>/` | device | Third-party installs |

## Glass production set

| id | Job | Default |
|----|-----|---------|
| corespace | timers, adult door | ON |
| markdown | lists/notes/QR | ON |
| neighbors | mesh peers | ON |

Planned (not enabled until code exists): keeper, hearth, teacher.

## Code path

Config `enabled_headspaces` → `PluginRegistry.update_from_config` → import `ami.builtin.<id>` → bind tools/GUI/blueprint → lazy filespace under `~/.ami/data/<id>`.
