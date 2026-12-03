---
title: "FGB Compiler, Topology Audit & Packaging"
description: "terrabound-FGBbuilder, L0-L3 LOD generation, standalone 2D topology auditing, cross-compilation, and release packaging."
weight: 20
---

This directory contains TerraBound's engine-side tools for FGB compilation, standalone 2D polygon topology auditing, cross-platform SDK builds, and immutable release packaging.

> **Looking for upstream data acquisition (WOF, Tianditu, Natural Earth, HDX) or `i18n` dictionary pipelines?**
> Those scripts have been split into the companion **`TerraBound-Data`** project (`../../TerraBound-Data`).

Install the minimal Python dependencies required for `tools/check_geometry.py`:

```bash
pip install -r tools/requirements.txt
```

(Installs `flatbuffers>=23.0` and `shapely>=2.0.0`.)

---

## 1. Engine-Side Script Map

| Script / Binary | Purpose | Detailed Reference |
| --- | --- | --- |
| `terrabound-FGBbuilder` / [`run_builder.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/run_builder.py) | Compile Schema 1 GeoJSON/FGB into indexed `.fgb` or `L0`–`L3` LOD tiers | [§3 below](#3-fgb-compiler--wrapper-scripts) |
| [`bin/build_fgb.sh`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/build_fgb.sh) / [`bin/build_fgb.bat`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/build_fgb.bat) / [`bin/run_builder.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/run_builder.py) | Convenience OS launchers forwarding arguments to `tools/run_builder.py` | [§3 below](#3-fgb-compiler--wrapper-scripts) |
| [`check_geometry.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/check_geometry.py) | Standalone `.fgb` / `.geojson` 2D polygon topology auditor | [§4 below](#4-standalone-geometry-topology-auditor-check_geometrypy) |
| [`geojson_stream.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/geojson_stream.py) | Bounded-memory streaming reader for RFC 7946 `FeatureCollection` files | Library module used by `check_geometry.py` |
| [`build/release.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/release.py) | Host-platform immutable release packager & SHA-256 verifier | [§5.1 below](#51-host-release-packager-toolsbuildreleasepy) |
| [`build/build_sdk.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/build_sdk.py) | Cross-compiler for 13 desktop, Android, and iOS targets | [§5.2 below](#52-cross-platform-sdk-builder-toolsbuildbuild_sdkpy) |
| [`build/inspect_sdk.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/inspect_sdk.py) | Binary architecture, ABI baseline (`glibc`), and symbol export inspector | [§5.3 below](#53-binary-architecture--abi-inspector-toolsbuildinspect_sdkpy) |
| [`build/release_matrix.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/release_matrix.py) | Multi-target release bundler & deterministic `.zip`/`.tar.gz` archiver | [§5.4 below](#54-multi-target-release-matrix-packager-toolsbuildrelease_matrixpy) |

---

## 2. Quick Start: Compiling & Auditing Schema 1 GeoJSON

All inputs require **WGS-84 (`EPSG:4326`)** coordinates (`[longitude, latitude]`) and closed 2D `Polygon`/`MultiPolygon` rings (polygons crossing `±180°` must be split).

```bash
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson \
  --output target/sample.fgb

python tools/check_geometry.py target/sample.fgb --output target/geometry-report.json
```

For converting custom GIS GeoJSON layers or downloading/stitching Who's On First and authoritative local overlays into Schema 1 GeoJSON, use the companion **`TerraBound-Data`** project (`../../TerraBound-Data`).

---

## 3. FGB Compiler & Wrapper Scripts

### Why FlatGeobuf (`.fgb`)?
- **Packed Hilbert R-Tree header**: Prunes spatial candidates without full-file scans.
- **Sub-second `MmapEngine` startup**: On a 45,586-polygon full-precision dataset (`boundaries.fgb`, `1,025.8 MiB`, Windows x86\_64, AMD Ryzen AI Max+ 395, `--release`, warm OS page cache, default `64 MiB` LRU cache), `mmap` opens in **`571–593 ms`** (`0` geometries decoded at open) vs **`64.20 s`** for `in-memory` full decoding; uncached first-touch point query takes ~**`88 µs`**, and warm cached 8-city P50/P99 is **`3 µs` / `8 µs`**.

### `terrabound-FGBbuilder` & `tools/run_builder.py` Parameters

`python tools/run_builder.py` (as well as `tools/bin/build_fgb.sh` and `tools/bin/build_fgb.bat`) forwards all CLI arguments directly to `terrabound-FGBbuilder`. If a SHA-256 sidecar-verified prebuilt binary exists at `tools/bin/<platform>/terrabound-FGBbuilder[.exe]`, it runs that binary; otherwise it invokes `cargo run --release --locked --bin terrabound-FGBbuilder`. When invoked with no arguments, `run_builder.py` defaults to `--input data/stitched_global_l2.geojson --lod-dir data/lods`.

> **Single Shared Master `.fgb` in the Build Workspace (`data/lods/boundaries.fgb`) — No Duplicate Compilation Needed**:
> `boundaries.fgb` produced by `--lod-dir data/lods` (`L3` = zoom tier 3 for `zoom >= 12`, **not** `adm4`) is an exact full-precision (`0.0°`, `max_level=None`) `.fgb` retaining every administrative level present in the input (`adm0`–`adm3` for standard WOF + `stitcher.py` datasets, where `adm4` is `null`)—identical to `--output <file.fgb> --simplify 0`. **In your build workspace, do not compile a separate `data/terrabound_global_boundaries_l2.fgb` or `data/terrabound.fgb` alongside `data/lods/boundaries.fgb`.** All tools consume `data/lods/boundaries.fgb` directly as their input source:
> - `terrabound-server --lod-dir data/lods --mode mmap` (shares one `Arc<TerraBoundEngine>` instance in memory for both `primary` point lookup and `L3` high-zoom boundaries; no `--data` flag needed)
> - `terrabound-cli --data data/lods/boundaries.fgb ...` and C / Python SDKs (`TerraBoundEngine("data/lods/boundaries.fgb", mode="mmap")`)
> - `check_geometry.py`, `prepare_release_languages.py`, `release.py`, and `release_matrix.py` (pass `--data data/lods/boundaries.fgb` directly as the input source)
>
> Use `--output <file.fgb>` only when you exclusively need a single standalone `.fgb` and do not need `l0`–`l2` map simplification tiers.

| Option | Required | Default | Description |
| --- | --- | --- | --- |
| `-i, --input <PATH>` | Yes | — | Input Schema 1 `.geojson`/`.json` or `.fgb` file |
| `-o, --output <PATH>` | Unless `--lod-dir` | — | Output `.fgb` (or `.geojson`/`.json`) path; written to a staging file, reloaded, and verified entity-by-entity before atomic rename |
| `-s, --simplify <DEG>` | No | `0.0` | Shared-boundary-preserving Visvalingam-Whyatt tolerance in degrees (`0.0` = lossless original coordinates) |
| `--max-level <0..5>` | No | None (keep all) | Dissolve polygons deeper than `<level>` into their parent administrative unit (`0`=country, `1`=ADM1, `2`=ADM2, `3`=ADM3, `4`=ADM4, `5`=ADM5) |
| `--lod-dir <DIR>` | Unless `--output` or `--index-*` | — | Build 4 progressive map tiers (`boundaries.fgb` `0.0°`, `boundaries_l2.fgb` `0.001°`, `boundaries_l1.fgb` `max_level=1, 0.01°`, `boundaries_l0.fgb` `max_level=0, 0.05°`) in a temporary staging dir and commit atomically; fails non-zero if any tier fails |
| `--skip-l3` | No | `false` | Skip writing `boundaries.fgb` inside `--lod-dir` when reusing a separate full-precision `--data` file at server startup |
| `--build-sidecar-index` | No | `false` | Emit a read-only `<output>.tbidx` sidecar attribute index alongside a compiled `--output <file.fgb>` |
| `--index-fgb <PATH>` | Standalone mode | — | Build a read-only `.tbidx` sidecar index for an existing `.fgb` without modifying the `.fgb` file ([ADM4–ADM5 Extensions](../extensions-adm4-adm5/)) |
| `--index-fgb-dir <DIR>` | Standalone mode | — | Build `.tbidx` sidecar indexes for all `*.fgb` files inside `<DIR>` without modifying source `.fgb` files |

---

## 4. Standalone Geometry Topology Auditor (`check_geometry.py`)

Independently decodes and audits **FlatGeobuf v3 (`.fgb`)** or **GeoJSON `FeatureCollection` (`.geojson`/`.json`)** files using `flatbuffers` and `shapely`/GEOS.

```bash
python tools/check_geometry.py target/sample.fgb --output target/geometry-report.json
python tools/check_geometry.py target/custom.fgb --source target/custom_schema1.geojson --output target/audit.json
```

| Argument / Option | Required | Description |
| --- | --- | --- |
| `input` | Yes | Positional path to `.fgb` or `.geojson`/`.json` file to audit |
| `--source <PATH>` | No | Optional upstream Schema 1 GeoJSON; cross-checks any invalid `.fgb` entity against its pre-builder geometry (`stitched_input_status`) |
| `--output <PATH>` | Yes | Destination path for the JSON quality ledger report |

- **Scope**: Audits individual 2D polygon topology (ring closure, finite WGS-84 bounds, antimeridian split requirement, GEOS validity, and positive area). Does **not** certify inter-feature gap/overlap coverage across neighbors or legal status.
- **Exit Codes**: `0` = all features valid (`quality_gate_passed: true`); `1` = one or more invalid features recorded in `issues`; `2` = missing, truncated, or malformed container file (`container_error`).

---

## 5. Release Packaging & Cross-Platform SDK Scripts (`tools/build/`)

### 5.1 Host Release Packager (`tools/build/release.py`)

Builds a `release` workspace binary set, verifies the dataset (single master `.fgb` or full LOD directory) & optional i18n packs, copies provenance license attachments, and seals a **new self-contained immutable bundle directory (`--output <DIR>`)** with a SHA-256 `release.json` manifest.

> **Unified Naming & Zero-Duplication Packaging**:
> - Single primary dataset (CLI / SDK only): pass `--data <file.fgb>` to write `data/boundaries.fgb` (`"dataset": "data/boundaries.fgb"` in `release.json`).
> - Full multi-LOD bundle (server + CLI + SDK): pass `--lod-dir data/lods` (mutually exclusive with `--data`) to bundle `data/boundaries.fgb` together with `data/boundaries_l0.fgb`..`boundaries_l2.fgb`, all sealed in `files` SHA-256 ledger and declared under `"lods"` in `release.json`. Start the server with `terrabound-server --release <dir>/release.json` to verify and load all tiers automatically while sharing a single `boundaries.fgb` instance for `primary` and `L3`.

| Subcommand & Option | Required | Description |
| --- | --- | --- |
| `pack --data <PATH>` | One of `--data` / `--lod-dir` | Input validated `.fgb` or `.geojson` single primary dataset (copied to `<output>/data/boundaries.<ext>`) |
| `pack --lod-dir <DIR>` | One of `--data` / `--lod-dir` | Input LOD directory containing `boundaries.fgb` and optional `boundaries_l0.fgb`..`boundaries_l2.fgb` (bundled into `<output>/data/` and declared in `release.json` `lods`) |
| `pack --provenance <PATH>` | Yes | `provenance.json` (`schema_version: 1`) listing upstream sources, SHA-256 digests, CRS, coverage, and local `license_materials` |
| `pack --i18n <DIR>` | No | Optional language pack directory containing `manifest.json` and `<lang>.json` files |
| `pack --extension <PATH>` | No (repeatable) | Stage ADM4–ADM5 extension `.fgb` shards (plus sibling `.tbidx` if present) into `data/extensions/` and record `"extensions"` in `release.json` |
| `pack --output <DIR>` | Yes | New destination directory (must not already exist) |
| `verify <MANIFEST>` | Yes | Verify `release_id` and every file's byte size & SHA-256 digest in an existing `release.json` |

### 5.2 Cross-Platform SDK Builder (`tools/build/build_sdk.py`)

Compiles release artifacts for any of the 13 supported targets (`x86_64-pc-windows-msvc`, `aarch64-pc-windows-msvc`, `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`, `armv7-unknown-linux-gnueabihf`, `x86_64-apple-darwin`, `aarch64-apple-darwin`, `aarch64-linux-android`, `armv7-linux-androideabi`, `x86_64-linux-android`, `aarch64-apple-ios`, `aarch64-apple-ios-sim`, `x86_64-apple-ios`) and writes `<output-root>/<target>/build.json`.

| Option / Env Var | Default | Description |
| --- | --- | --- |
| `--target <TRIPLE>` | Required | Target Rust triple (one of the 13 targets above) |
| `--output-root <DIR>` | `dist/sdk-builds` | Root directory for per-target build artifacts and `build.json` |
| `--jobs <N>` | `6` | `CARGO_BUILD_JOBS` parallelism |
| `TERRABOUND_CROSS_TOOLCHAIN` | `temp/cross-toolchain/python` | Optional directory providing `cargo-zigbuild` and `zig` for Linux/macOS cross-builds |
| `ANDROID_NDK_HOME` | Env (required for Android) | Android NDK root containing API 24 Clang linkers |
| `MSVC_VC_TOOLS_DIR` / `WIN_SDK_LIB_DIR` / `MSVC_ARM64_LIB` | Env (Windows ARM64 cross) | MSVC & Windows SDK library paths when cross-compiling `aarch64-pc-windows-msvc` on x64 Windows |

### 5.3 Binary Architecture & ABI Inspector (`tools/build/inspect_sdk.py`)

```bash
python tools/build/inspect_sdk.py dist/sdk-builds
```

Inspects every `<build_root>/<target>/build.json` artifact using Rust's bundled LLVM tools (`llvm-readobj`, `llvm-objdump`, `llvm-nm`) to verify ELF/PE/Mach-O/static-archive CPU architecture, Apple platform tags, Linux `GLIBC_ <= 2.17`, macOS `@rpath/libterrabound_ffi.dylib`, and all `tb_*` C ABI symbol exports from `terrabound.h`, writing `<target>/architecture.json`.

### 5.4 Multi-Target Release Matrix Packager (`tools/build/release_matrix.py`)

Combines verified cross-compiled targets (`build.json` + `architecture.json`), a shared `.fgb` dataset, dataset-bound i18n packs (`dataset-binding.json`), and `provenance.json` into target-specific release directories and archives:

| Subcommand & Option | Required | Description |
| --- | --- | --- |
| `pack --target <TRIPLE>` | Yes | Target triple matching `<build-root>/<target>` |
| `pack --build-root <DIR>` | Yes | Root output from `build_sdk.py` + `inspect_sdk.py` |
| `pack --data <PATH>` | One of `--data` / `--lod-dir` | Compiled `.fgb` matching `dataset-binding.json` |
| `pack --lod-dir <DIR>` | One of `--data` / `--lod-dir` | LOD directory containing `boundaries.fgb` (matching `dataset-binding.json`) and `boundaries_l0.fgb`..`boundaries_l2.fgb` |
| `pack --i18n <DIR>` | Yes | Language pack directory produced by `prepare_release_languages.py` |
| `pack --extension <PATH>` | No (repeatable) | Stage ADM4–ADM5 extension `.fgb` shards (plus sibling `.tbidx` if present) into `data/extensions/` |
| `pack --provenance <PATH>` | Yes | Upstream `provenance.json` |
| `pack --output-root <DIR>` | Yes | Output parent directory (`<output-root>/<target>/release.json`; strips non-runtime repo files such as `docs/`, `CHANGELOG.md`, `Cargo.lock`, and `examples/`) |
| `archive <DIRECTORY> <OUTPUT>` | Yes | Compress `<DIRECTORY>` into a deterministic `.zip` or `.tar.gz` archive using clean `<os>-<arch>` prefix names (e.g., `terrabound-1.0.0-linux-amd64`, without `unknown`) |
