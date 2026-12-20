# GeoDatasSkills DSH Host bundle

DeepSeek Harness bundle exposing deterministic GeoDatasSkills tools and a focused agent preset:

- Tools: `geodata_inspect` · `geodata_plan` · `geodata_apply` · `geodata_validate` · `geodata_batch`
- Agent preset: **GeoDatas analyst** (`id: geodata`, pick in a new session)

## Install

1. Install the engine into the Python used by DSH (add `[formats]` for GeoPackage/GeoTIFF/point-cloud/CRS support):

   ```bash
   python -m pip install -e ".[formats]"
   ```

2. Install this bundle directory from DSH Plugin Manager (“Add plugin” → local directory), or through `plugin_manager` `install_bundle` with this absolute directory as target.
3. Confirm the `geodata-skills-dsh` plugin is active and the five tools are listed.

## Test without DSH

```bash
node dsh/geodata-bundle/test/run.mjs
```

The test mocks the DSH tool registry, then exercises inspect → plan → apply → validate and batch preflight through the real Python CLI.

## Configuration

`cordis.patch.yml` inserts one Host row with defaults: `python: python`, `timeoutMs: 120000`, `applyTimeoutMs: 600000`. Set `workspaceRoot` there if you want relative paths resolved from a fixed directory.

## Limits

See `docs/DETAIL.md`. v0.10.0 adds deep Shapefile (optional `pyshp`) and KML/KMZ (stdlib) adapters and the `geodata` agent preset; CityJSON / 3D Tiles / glTF remain metadata-only. DSH workflow template for batch review lives in `dsh/workflows/` (repository).
