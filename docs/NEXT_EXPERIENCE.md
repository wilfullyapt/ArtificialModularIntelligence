# NEXT — experience family craft (AMI glass repo)

**Priority lock (Wil 2026-12-12):** standardize **device setup** (headspaces + model downloads + sync provider) in this monorepo **before** per-SKU feature branches.

1. ~~Standard Process A/B setup~~ — `docs/DEVICE_SETUP.md` + `ami setup --profile` / `setup sync`
2. Mirror DEVICE_SETUP into AMI-Stronghold / mobile-ami / AMI-Kids entrypoints (same keys)
3. Runtime `ami.sync/v1` protocol implementing `sync.*` config (after UX is stable)
4. Vox claim consumer + keeper/hearth/teacher stubs
5. Real Pi glass smoke

Out of tree but blocked on (2): keep ward host · kids pair · pocket courier.
