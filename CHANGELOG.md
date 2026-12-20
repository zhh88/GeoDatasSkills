# Changelog

## 0.12.0 (2026-12-20)

### Added

- **Bounded-memory `stream-apply` for large CSV/TSV** (`stream_apply.py`, CLI `geodataskills stream-apply <csv|tsv> --out-dir <dir>`): streams rows through the shared per-record normalizer, writes `objects.ndjson` (canonical JSON lines) plus a standard-shape `dataset.json` (objects inline) and a manifest whose `output.content_sha256` equals the regular `apply` for the same input/rules/dataset_id. Also writes `rules.json` and `stream.json` (`format: geodataskills.stream-dataset`).
- **Streaming-safe report cap**: report events are limited to 500 retained entries; extra events are counted and a final `events_truncated` event is emitted. Return value carries `report_events_truncated`.
- **Streaming parity coverage**: fields/defaults/filters/unit conversions/attribute rules/validation/output modes compact-standard-full and CRS target; unsupported `modality_bindings` / `output.mode=debug` (and HTML/replay) raise a clear error and point to regular `apply`.
- **Benchmark upgrade**: `benchmarks/bench_streaming.py --stream-apply` measures 200k rows end-to-end (28.7 s untraced, ~6,970 rows/s; 200,000 objects; 185.7 MB dataset.json); optional `--stream-memory` tracemalloc pass measured a 41.4 MB peak. Baseline updated in `benchmarks/STREAMING_BASELINE.md`; usage/limits in `docs/STREAM_APPLY.md`.
- Refactors shared by both paths: `normalize.normalize_record()` (single-row unit), `output.object_to_dict()`, `crs.build_transformer()/transform_object()`, `gate.evaluate_quality_gate_metrics()`.
- New `tests/test_stream_apply_unittest.py` (parity, CRS/compact, event cap, gate_failed, unsupported features, CLI smoke).

### Changed

- Version bumped to `0.12.0`; model schema remains `1.2` (no schema change). Tests: `110 passed + 32 subtests`. Golden evals 24/24; mapping eval 56/56.
- Regular `apply` is unchanged (still materializes all objects); use `stream-apply` for large CSV/TSV. The streaming path still keeps a set of distinct IDs for duplicate checks (O(unique IDs) memory) and does not write `job.json`/HTML report.

## 0.11.0 (2026-12-20)

### Added

- **Strict RuleProfile validation**: `RuleProfile.from_dict()` now validates the payload against the shipped JSON Schema before reading fields and raises `RuleValidationError` (`E_RULE_INVALID`) with structured `path` / `message` errors. New `geodataskills validate-rules <rules.json>` command. Dependency-free subset validator in `contracts.py`; `jsonschema` still used when available for dataset checks.
- **Quality gate**: new optional `RuleProfile.quality_gate` (`max_invalid_ratio`, `max_warning_count`, `require_unique_ids` default true, `fail_on_violation` default false). `dataset.report.quality_gate` and `manifest.output.quality_gate` contain `passed`, `enforced`, `failed_checks`, per-check actual/limit and metrics (invalid ratio, warning count, duplicate IDs, CRS labels). With `fail_on_violation=true`, `apply` exits `2`, `apply_job` returns `status: "gate_failed"` and batch marks the source `failed` — artifacts stay for diagnosis.
- **Geometry validation** (`geometry_checks.py`, pure Python): non-finite/non-numeric coordinates, malformed positions, short lines, empty polygons, unclosed / <4-position rings, self-intersecting polygon rings (up to 256 vertices). Hard failures make `quality.valid` false and add warnings. The old heuristics remain warnings.
- **Row-level lineage**: every object has `lineage: {source_row, transforms[]}` (zero-based input record/feature index; deterministic stages such as `field_mapping`, `attribute_projection`, `close_polygons`, `modality_binding`, `crs_transform:EPSG:4326->EPSG:3857`).
- **Replay & diff**: `apply_job` writes `job.json` (absolute source, coordinate system, dataset id, output mode, html, rules_provided). `geodataskills replay <job_dir> [--out-dir]` re-runs from `job.json` + `rules.json` and compares `output.content_sha256` (exit 1 on mismatch, never touches original artifacts). `geodataskills diff <jobA> <jobB>` reports object-level added/removed/changed fields plus manifest input/rules/content equality.
- **Streaming inspect/plan for CSV/TSV** (`streaming.py`): keeps only the first 2000 rows for profiling/mapping while still scanning the full row count; `inspect` reports `streamed`, `analyzed_records`, `sampled`, and `schema.total_records` is the scanned total. `benchmarks/bench_streaming.py` measures time and peak memory; baseline in `benchmarks/STREAMING_BASELINE.md` (200k-row / 22 MB CSV: inspect ~1.7 s, ~1.6 MB tracemalloc peak).
- **Mapping evaluation set**: `evals/mapping_cases.json` + `evals/run_mapping_eval.py` — 10 cases, 56 role mappings, accuracy + per-confidence-bucket report. Baseline: 56/56, 0 extra mappings. New tests cover strict rules, geometry/gate, lineage/replay/diff, streaming planning and mapping eval.

### Fixed

- Short ASCII alias substrings no longer produce false field mappings: `x`/`y`/`z`/`id` must be a whole token (`sensor_x`, `object_id`), so `modality` is no longer mapped to `y` and `type` no longer mapped to `y`. Numeric coordinate fallback no longer returns the same field for both x and y.

### Changed

- Version bumped to `0.11.0`; `UnifiedDataSet` schema `1.2` (adds optional `lineage` on objects and `quality_gate` on report); RuleProfile/Manifest remain `1.0`. Existing schema `1.x` payloads continue to validate.
- Tests: `104 passed + 32 subtests`; golden evals still `24/24`.
- Known limit: streaming currently covers `inspect`/`plan` for CSV/TSV; full `apply` still materializes objects in memory (next P0 slice: streaming apply / bounded output).

## 0.10.0 (2026-12-20)

### Added

- **Shapefile deep adapter** (`adapters/shapefile.py`, optional `pyshp`): point/line/polygon/Multi* features, DBF attributes (`.cpg` encoding, UTF-8 → GBK fallback), `.prj` CRS label via pyproj or a regex fallback; `shapefile_converted` event; missing dependency degrades to metadata-only. `OPTIONAL_DEPENDENCIES["shapefile"]` is now `["shapefile"]` (the pyshp import name).
- **KML / KMZ deep adapter** (`adapters/kml.py`, standard library): Point / LineString / Polygon / MultiGeometry placemarks, `name` / `description` / `StyleUrl` / `ExtendedData` / `TimeStamp` / `TimeSpan` text as attributes, WGS84 `EPSG:4326`; KMZ reads all `.kml` entries, preferring `doc.kml`; `kml_converted` event.
- **`geodata` DSH agent preset** in `dsh/geodata-bundle/cordis.patch.yml`: `id: geodata`, display name "GeoDatas analyst", order 6, focused persona and tools (fs/shell/search/skills/subagents/workflow/todo/present), no web tools. Loaded by the installed bundle (row `include:preset-geodata`, active).
- **DSH workflow template**: `dsh/workflows/geodata-batch-review.workflow.js` (waves of ≤8 sources, structured review schema, null-child handling, question aggregation), `dsh/workflows/build-args-from-batch.mjs` (batch report → workflow args), `dsh/workflows/README.md`, `example-call.json`, and `dsh/workflows/test/run.mjs` (syntax + behavior simulation). Verified live through the DSH `workflow` tool with 2 sources (2 reviewed, 0 failed).
- **Synthetic samples**: `examples/sample_points.shp` (+ .dbf/.shx/.prj/.cpg), `sample_polygons.shp`, `sample_places.kml`, `sample_places.kmz`; generator extended.
- New optional extra `shapefile = ["pyshp>=2.3"]`; `formats` and `dev` now include pyshp.
- New tests `tests/test_shapefile_kml_unittest.py`; golden evals grown to 24 (Shapefile points/polygon, KML, KMZ).

### Fixed

- **Reproducible content hash**: `dataset_content_sha256()` / manifest verification now exclude the volatile `source.imported_at` wall-clock timestamp, so repeated ingest with the same input, rules, engine version and pinned dataset id produces identical manifest metadata hashes; manifest/verify stay consistent. Added a regression test and confirmed the full suite is stable across repeated runs.

### Changed

- `professional.load_professional_source` dispatches Shapefile and KML to deep adapters; metadata-only formats are now CityJSON / 3D Tiles / glTF.
- `planner` treats Shapefile/KML as geometry-native adapters (adapter CRS recognized; no false x/y confirmation).
- Version bumped to `0.10.0`; model schema stays `1.1`.
- README, docs/OPEN-CORE, DSH bundle DETAIL/README and the installed geodata-ingest skill updated for the new adapters, preset and workflow template.

## 0.9.0 (2026-12-20)

### Added

- **Deep geo adapters**:
  - GeoPackage (standard-library sqlite3 + WKB decoder): features from all feature layers, attributes, `EPSG:...` SRS labels, point/line/polygon and Multi* geometries.
  - GeoTIFF via optional `rasterio`: footprint polygon, raster metadata (`width`, `height`, `band_count`, `dtypes`, `nodata`, `crs`, `resolution`, `transform`, tags, overviews) and bounded band statistics.
  - LAS/LAZ point clouds via optional `laspy` (+ `lazrs`): header statistics, classification counts, CRS and a bounded point sample as `point-cloud` geometry (sampling noted in `attributes.sample`).
  - Missing optional dependencies degrade to `metadata-only` payloads with structured dependency status.
- **Real CRS transformation**: `rules.crs = {source?, target, always_xy}` using optional `pyproj`; transforms object geometries in place (horizontal 2D, z preserved), updates bbox and `spatial_ref`, emits `crs_transformed` report event. `coordinate_system` now also falls back to `rules.crs.source`. Clear errors for missing source CRS / invalid CRS / missing pyproj.
- **Unified model v1.1**: new `point-cloud` geometry type and render `preferred_geometry` value; JSON Schema updated (still `unified-dataset-v1.schema.json`).
- **DSH Host tool bundle** in `dsh/geodata-bundle/`: `geodata_inspect`, `geodata_plan`, `geodata_apply`, `geodata_validate`, `geodata_batch` (installed into the local DSH profile and exercised live via DSH tool calls). Pure-Node tool test `dsh/geodata-bundle/test/run.mjs`.
- **Deterministic multi-source batch** CLI: `geodataskills batch <batch.json|dir> --out-dir <dir> [--apply] [--base-dir <dir>]`; default preflight only; `--apply` converts only sources with no `needs_confirmation`. Per-source `plan.json`, optional job artifacts, and `batch_report.json`.
- **Agent orchestration docs**: `skill/geodata-ingest/references/batch.md` (batch manifest, subagent prompt template, lead aggregation protocol); `skill/README.md` updated.
- **New optional extras** in `pyproject.toml`: `crs`, `geotiff`, `pointcloud`, `formats`; `dev` now includes all format extras so the full test suite runs.
- **Synthetic professional samples** + generator: `examples/sample_points.gpkg`, `sample_grid.tif`, `sample_cloud.las`, `sample_cloud.laz`, `examples/make_professional_samples.py`, `examples/sample_batch.json`.
- New tests: adapters (`tests/test_adapters_unittest.py`), CRS (`tests/test_crs_unittest.py`), batch (`tests/test_batch_unittest.py`); golden evals grown to 20 with optional-dependency `skipped` support.

### Changed

- `inspect` / `plan` understand converted adapter payloads (metadata-only flag, adapter CRS/geometry types, no false x/y confirmation for adapter sources).
- `normalize_loaded` wires professional payloads through `normalize_professional_payload` and applies `rules.crs.target` after modality binding.
- `apply` now always writes the effective `rules.json` into the job directory; shared `jobs.apply_job` helper used by CLI and batch.
- Version bumped to `0.9.0`; model schema version bumped to `1.1` (dataset export `schema_version` expected by goldens updated).
- README capability boundary now lists GeoPackage / GeoTIFF / point cloud as deep adapters and describes real CRS transformation.

## 0.8.0 (2026-12-20)

### Added

- **Versioned contracts**: `UnifiedDataSet.schema_version`, `RuleProfile.schema_version` (via `RuleProfile.to_dict()`), `Ingest Manifest v1`; JSON Schemas shipped in `src/geodataskills/schemas/` and exportable via `geodataskills schemas --out <dir>`.
- **Reproducible manifests**: `build_manifest()` / `verify_manifest()` and CLI `--manifest`; records input byte hash, effective rules hash, engine version, canonical output content hash and quality counts.
- **Agent-oriented deterministic workflow**: `inspect`, `plan`, `apply`, `validate` CLI subcommands with bounded JSON output, plus `python -m geodataskills` entry point.
- **DSH Skill**: `skill/geodata-ingest/` (inspect → plan → confirm → apply → validate; red lines and references). Installed into the local DSH skills directory as `geodata-ingest`.
- **Golden eval harness**: `evals/cases.json` (15 baseline cases) + `evals/run_evals.py` + `src/geodataskills/evals.py`.
- **Open-source hygiene**: MIT `LICENSE`, `NOTICE`, SPDX headers on all Python files, `CONTRIBUTING.md`, `CLA.md`, `TRADEMARK_POLICY.md`, `docs/OPEN-CORE.md`. Internal commercial/licensing/patent drafts stay in the maintainer's private storage (not in this public repository).
- New synthetic fixture `examples/sample_gaps.csv`.

### Fixed

- `compact` output no longer drops `modality` / `semantic` and now carries `schema_version`.
- `.tif` / `.tiff` detection inspects TIFF tags: GeoTIFF tags → `geotiff`, plain TIFF → `image` (non-existent paths keep the extension-based default).
- Duplicate "coordinate may be latitude/longitude reversed" warning removed.
- Export dicts convert geometry `bbox` tuples to JSON arrays, so they validate directly as JSON.
- HTML report test no longer shares the repository `outputs/` directory.

### Changed

- `dataset_to_dict` adds `schema_version` to dataset exports; compact objects now include `modality` and `semantic` (update consumers that asserted they were absent).
- README states capability boundaries explicitly: professional GIS/3D formats remain metadata-only; no CRS reprojection is implemented.
- Added dev extras: `jsonschema>=4` (`pytest>=8` already present).
