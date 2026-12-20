# GeoDatasSkills ingestion tools

DSH Host bundle that exposes GeoDatasSkills as deterministic, bounded tools. The agent proposes field rules with evidence and confidence; the Python engine performs every transformation. It never asks an LLM to map rows.

## Tools

| Tool | Purpose | Writes files? |
|---|---|---|
| `geodata_inspect` | Source type, schema profile, candidate mappings with confidence/evidence, bounded sample rows, warnings | No |
| `geodata_plan` | RuleProfile draft (`draft_rules`), per-role `field_plan`, `needs_confirmation`, warnings | No |
| `geodata_apply` | Deterministic ingestion into a job directory: `dataset.json`, `rules.json`, `manifest.json`, optional `report.html` | Yes |
| `geodata_validate` | Dataset structure + statistics consistency, JSON Schema when `jsonschema` is installed, optional manifest content-hash verification | No |
| `geodata_batch` | Conservative multi-source preflight (`batch_report.json` + per-source `plan.json`); `apply:true` applies only sources with no `needs_confirmation` | Yes (default only preflight) |

## Prerequisites

- GeoDatasSkills importable from the Python executable configured in `cordis.patch.yml` (`python` by default), e.g. `python -m pip install -e "<path-to-GeoDatasSkills>"` (install from the repository root).
- The bundle resolves relative paths from `workspaceRoot` if configured, else from the linked GeoDatasSkills checkout root (when installed as a local directory), else the DSH process directory.
- Config fields: `python`, `pythonArgs`, `timeoutMs` (default 120000), `applyTimeoutMs` (default 600000), `workspaceRoot`.

## Recommended flow

1. `geodata_inspect` → read `warnings` and `mapping_evidence`.
2. `geodata_plan` → if `needs_confirmation` is non-empty, ask the user (CRS, x/y fields, units, required fields...). Only proceed with explicit user-provided rules or clear delegation.
3. `geodata_apply` with the reviewed `draft_rules` (can be edited) → returns `job_dir` and counts.
4. `geodata_validate` with the job's `dataset.json` + `manifest.json` → report `valid`/errors.
5. On failure change rules and re-apply, at most 2 repair rounds.

Batch: `geodata_batch` with a manifest/directory/sources → `batch_report.json` lists each source as `ready`, `needs_review`, `failed` (and `applied` only when `apply:true` and no confirmations). Delegate `needs_review` sources to subagents for question extraction, aggregate questions for the user, then apply.

## Agent preset: geodata

This bundle also declares the DSH agent preset **GeoDatas analyst** (`id: geodata`, order 6). It uses a focused geodata persona and the tools needed for ingestion (files, shell, search, skills, subagents, workflow, todo, present) without web tools. Pick it in a new session's agent-preset selector to get the `geodata-ingest` skill workflow with the five `geodata_*` tools.

## DSH workflow template

Repository `dsh/workflows/geodata-batch-review.workflow.js` is a ready `workflow` tool script body that fans out `needs_review` sources to read-only review subagents in waves of ≤8, validates structured results, and aggregates questions. `dsh/workflows/build-args-from-batch.mjs` turns a `batch_report.json` into `args`. See `dsh/workflows/README.md`.

## Limits (v0.10.0)

- Deep conversion: CSV/TSV/JSON/GeoJSON/WKT/GPX/trajectory/sensor-series, **GeoPackage** (stdlib sqlite3 + WKB), **GeoTIFF** (optional `rasterio`), **LAS/LAZ** (optional `laspy` + `lazrs`), **Shapefile** (optional `pyshp`), **KML/KMZ** (standard library). Missing optional dependencies produce a metadata-only payload you must report to the user.
- Still metadata-only: CityJSON / 3D Tiles / glTF.
- `coordinate_system` is the source CRS label. Real reprojection happens only when rules include `crs.target` (e.g. `{"crs":{"target":"EPSG:3857"}}`) and `pyproj` is installed; only horizontal 2D is transformed, z is preserved.
- GeoTIFF yields a footprint polygon plus raster metadata and bounded band stats; point clouds include only a bounded point sample (default ≤5000, flagged in `attributes.sample`).
- Field inference is alias + numeric-range heuristics. Low-confidence mappings must be confirmed by the user.
- No data leaves the machine; tools only run the local CLI.

## Install and verify

Install this directory through DSH's Plugin Manager or the plugin manager `install_bundle` action. Then confirm the five `geodata_*` tools appear and call `geodata_inspect` on `examples/sample_points.csv`. The pure-JS tool test is `node dsh/geodata-bundle/test/run.mjs` (needs Python + GeoDatasSkills installed).
