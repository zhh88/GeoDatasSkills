---
name: geodata-ingest
description: Inspect, map, convert, validate and report heterogeneous spatial, multimodal and spatiotemporal data with the GeoDatasSkills deterministic engine. Use when asked to ingest CSV/TSV/JSON/GeoJSON/WKT/GPX, GeoPackage, GeoTIFF, LAS/LAZ point clouds, Shapefile, or KML/KMZ into a browser-ready unified spatiotemporal object model, or to draft and verify GeoDatasSkills field rules. Not for GIS editing/analysis or metadata-only formats (CityJSON/3D Tiles/glTF).
---

# GeoDatas ingest

You turn an unknown data source into a reviewed `RuleProfile` and then let the **deterministic engine** do the conversion.

> **Agent proposes rules, engine executes; engine reports, agent explains.**

Never write converted data, coordinates or attribute values yourself. Never call an LLM to "map" rows one by one. Execute the local CLI/engine and report its output.

## When to use

Use for: CSV / TSV / JSON records, GeoJSON, WKT, GPX, trajectory or sensor-series records, plus **GeoPackage, GeoTIFF, LAS/LAZ point clouds, Shapefile and KML/KMZ** that need to become GeoDatasSkills `UnifiedDataSet` objects (geometry, time, attributes, modality, semantic, render, quality).

Current limits (do not over-promise):

- Deep conversion: CSV/TSV/JSON/GeoJSON/WKT/GPX/trajectory/sensor-series. **GeoPackage** and **KML/KMZ** work without extra deps; **GeoTIFF** needs optional `rasterio`; **LAS/LAZ** needs optional `laspy` (+ `lazrs`); **Shapefile** needs optional `pyshp`; if a dependency is missing the adapter reports `metadata-only`, which you must tell the user.
- Still metadata-only: CityJSON / 3D Tiles / glTF.
- `--coordinate-system` is the **source CRS label**; by default no reprojection happens. Real transformation only via rules `crs` (`{"crs":{"source":"EPSG:4326","target":"EPSG:3857"}}`) with `pyproj` installed. Only horizontal 2D is transformed; z is preserved. Do not claim a CRS transform unless the rule is set and the result's `spatial_ref` shows the target.
- GeoTIFF objects are a footprint polygon with raster metadata/band stats (not the pixel payload). Point-cloud objects include only a bounded sample of points (default ≤5000, flagged in `attributes.sample`).
- Field inference is alias + numeric-range heuristics. Treat low-confidence results as questions for the user, not facts.
- Never upload data or call external services with data. Work locally.

## Workflow (inspect → plan → confirm → apply → validate)

Set `PYTHONPATH` to the GeoDatasSkills `src` directory or install it editable (`python -m pip install -e .`). Then run:

1. **Inspect** the source. Read only the bounded JSON summary; do not cat large data files.
   ```bash
   python -m geodataskills inspect <source> --coordinate-system EPSG:4326 --pretty
   ```
2. **Plan** a rule draft with per-role confidence and evidence.
   ```bash
   python -m geodataskills plan <source> --coordinate-system EPSG:4326 --rules <base-rules.json> --pretty
   ```
3. **Confirm before applying** when `needs_confirmation` is non-empty, or when the user's intent about CRS / units / required fields is unclear. Ask a short, specific question with the candidate options. If the user already gave explicit rules or delegated decisions, proceed and record the assumptions.
   - Save the reviewed `draft_rules` (after edits) as `<work>/rules.json`.
4. **Apply** into a job directory. This writes `dataset.json`, `report.html` (unless `--no-html`), and `manifest.json`.
   ```bash
   python -m geodataskills apply <source> --rules <work>/rules.json --out-dir <work>/job \
     --coordinate-system EPSG:4326 --dataset-id <stable-id> --pretty
   ```
   Read only the JSON summary it prints: `status`, `job_dir`, `artifacts`, `objects`, `invalid_objects`, `quality_warnings`.
5. **Validate** the dataset and its manifest hash.
   ```bash
   python -m geodataskills validate <work>/job/dataset.json --manifest <work>/job/manifest.json --pretty
   ```
   If validation fails, read `errors`, repair the rules, and re-run `apply`. At most **2 repair rounds**; then stop and report the blocking issue.
6. **Reply** with: what was produced (artifact paths), object/invalid/warning counts, the field mapping that was used, assumptions the user should confirm, and the next step. Do not paste `dataset.json` or the HTML into the chat.

## Batch mode (multiple sources)

Use the deterministic preflight before fanning out:

```bash
python -m geodataskills batch <batch.json|directory> --out-dir <out-dir> --pretty
```

- Default is **plan only** (`batch_report.json` + per-source `plan.json`). Add `--apply` only after user confirmation; it applies only sources with no `needs_confirmation` and leaves the rest in review.
- In DSH call the `geodata_batch` tool (`apply=false` by default).
- For each `needs_review` source, delegate a subagent with that source's `plan.json` path. Have it return questions + suggested rule changes only; the lead aggregates questions for the user, then applies after confirmation. Full protocol and prompt template: `references/batch.md`.
- Keep to at most 8 concurrent subagents; process larger batches in waves. Never let two writers share one output directory.
- If the DSH **geodata** agent preset is available (display name “GeoDatas analyst”), it bundles this workflow with the `geodata_*` tools for exactly this task.
- For large `needs_review` batches — and only when the user explicitly asks for a workflow or large multi-agent orchestration — use the repository template `dsh/workflows/geodata-batch-review.workflow.js` with the DSH `workflow` tool. Build its `args` from `batch_report.json` with `node dsh/workflows/build-args-from-batch.mjs <report.json> --out args.json`; details in `dsh/workflows/README.md`. The script fans out review-only child agents in waves of ≤8 and returns structured questions; it never applies.

## Useful commands

- Batch preflight: `python -m geodataskills batch <batch.json|dir> --out-dir <out-dir>`
- Export versioned JSON Schemas: `python -m geodataskills schemas --out <dir>`
- Regression check of the engine: `python evals/run_evals.py`
- Tests (in the GeoDatasSkills repo): `python -m pytest -q`

## Red lines

- Do not hand-edit `dataset.json` to "fix" results — change the rules (or report the engine bug).
- Do not invent field names; only use fields present in `inspect` / `schema`.
- Do not state a CRS or unit was applied when it wasn't.
- Do not claim metadata-only formats are deeply converted.
- Do not fabricate object counts; quote `validate` / `apply` output.
- Do not add hidden defaults (e.g. missing height = 0) unless the user's rules explicitly say so.

## References

Load these only when needed:

- `references/workflow.md` — detailed decision rules, confirmation policy, repair loop.
- `references/batch.md` — multi-source batch preflight, subagent prompts, lead aggregation.
- `references/rules.md` — RuleProfile fields, role names and allowed operations.
- `references/output.md` — output artifacts, JSON Schemas, manifest and validation semantics.
