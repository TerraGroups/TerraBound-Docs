---
title: "C / C++ & Python SDK Guide"
description: "Complete integration manual for terrabound-ffi C ABI, memory ownership, Python ctypes wrapper, and release bundles."
weight: 20
---

This manual is intended for developers integrating the TerraBound offline engine into C/C++, Python, mobile, or embedded applications.

---

## 1. Supported Platforms & Build Targets

Build the shared library and FlatGeobuf compiler for the current host platform:

```bash
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson --output target/sample.fgb
```

Use `tools/build/build_sdk.py` to cross-compile the following targets (desktop targets include CLI / Server / Builder / FFI; mobile targets include FFI static/shared libraries):

| Target | Platform | Artifacts | Minimum Requirements |
| --- | --- | --- | --- |
| `x86_64-pc-windows-msvc` | Windows x64 | `.dll` / `.dll.lib` / `.lib` | Windows 10+, VC++ Runtime |
| `aarch64-pc-windows-msvc` | Windows ARM64 | `.dll` / `.dll.lib` / `.lib` | Windows 10/11 ARM64 |
| `x86_64-unknown-linux-gnu` | Linux x86-64 | `.so` / `.a` | glibc 2.17+ |
| `aarch64-unknown-linux-gnu` | Linux ARM64 | `.so` / `.a` | glibc 2.17+ |
| `armv7-unknown-linux-gnueabihf` | Linux ARMv7 hard-float | `.so` / `.a` | glibc 2.17+ |
| `x86_64-apple-darwin` | Intel macOS | `.dylib` / `.a` | macOS 11.0+ |
| `aarch64-apple-darwin` | Apple Silicon macOS | `.dylib` / `.a` | macOS 11.0+ |
| `aarch64-linux-android` | Android arm64-v8a | `.so` / `.a` | Android API 24+ |
| `armv7-linux-androideabi` | Android armeabi-v7a | `.so` / `.a` | Android API 24+ |
| `x86_64-linux-android` | Android x86_64 | `.so` / `.a` | Android API 24+ |
| `aarch64-apple-ios` | iOS ARM64 device | `.a` | iOS 13.0+ |
| `aarch64-apple-ios-sim` | Apple Silicon iOS Simulator | `.a` | iOS 13.0+ |
| `x86_64-apple-ios` | Intel iOS Simulator | `.a` | iOS 13.0+ |

---

## 2. Engine Initialization & Loading Modes

Header: [`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h). Initialize one engine handle at process startup and reuse it across concurrent read-only threads:

| Function | Execution Mode | Dictionaries | Typical Use Case |
| --- | --- | --- | --- |
| `tb_engine_open_mmap_release(manifest)` | On-demand `mmap` | Verifies & loads bundled packs | **Recommended for production** (low RAM, SHA-256 verified) |
| `tb_engine_open_mmap(fgb_path)` | On-demand `mmap` | Built-in `zh`/`en`/`local` only | Direct `.fgb` loading without external i18n packs |
| `tb_engine_open_in_memory_release(manifest)` | Eager in-memory | Verifies & loads bundled packs | Ample RAM, maximum warm throughput |
| `tb_engine_open_in_memory(path)` | Eager in-memory | Built-in `zh`/`en`/`local` only | Direct GeoJSON or small `.fgb` loading |

> **Note**: While an engine handle is open, underlying `.fgb` and release bundle files must remain read-only and immutable. To update data, write to a new directory and switch handles rather than overwriting open `.fgb` files in place.

---

## 3. Coordinate Resolution (`tb_resolve_json`)

- `options` accepts JSON with `coord_type` (`wgs84` / `gcj02` / `bd09`), `allow_snap` (default `true`; set to `false` for strict polygon containment), `snap_threshold_meters` (default `50000`, max `100000`), and `lang`.
- Return status codes: `0` = success; `1` = buffer too small (resize to `required`, which includes the trailing NUL, and retry); `-1` = invalid pointer contract; `-2` = out-of-range coordinate (e.g., longitude `200`) or invalid options; `-3` = serialization failure.
- **Result Consumption**: Inspect `match_type` (`exact` / `nearest_snap` / `no_match`) and `resolved_level` first. When `match_type == "no_match"`, both `stable_id` and `resolved_level` are `null`, and `adm0.code` is placeholder `"ZZ"`—never treat `"ZZ"` as a real country.

---

## 4. Full-Precision Boundary Lookup (`tb_boundary_json`)

Supported filter fields: `stable_id`, `adm0`, `code_scheme`, `code`, `name`, `adm1`, `adm2`, `adm3`, `adm4`, `bbox`, `max_level` (unknown or blank fields return `-2`). Passing `stable_id` from a point resolution result provides an exact $O(1)$ round-trip:

```c
tb_json_t *res = NULL;
const char *q = "{\"stable_id\":\"sample_district\"}";
if (tb_boundary_json(engine, q, &res) == 0) {
    const char *json = tb_json_data(res);
    size_t len = tb_json_length(res); // excludes trailing NUL
    /* consume json[0..len) */
    tb_json_free(res);
}
```

> **Memory & Large Results**: `tb_boundary_json` allocates the complete selected GeoJSON `FeatureCollection` in a single owned buffer (no streaming pagination). On memory-constrained devices, avoid `NULL`/`{}` exports on large datasets—filter via `stable_id`, `code`, `bbox`, or `max_level`, and bound the `mmap` geometry cache with `tb_engine_set_cache_budget_bytes`.

### Building & Running the Standalone C Example

[`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c) and [`examples/sdk/CMakeLists.txt`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/CMakeLists.txt) work directly with the repository's public sample (`target/sample.fgb`, `data/sample/sample.geojson`, or a packed sample `release.json`):

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT=.
cmake --build temp/cmake-sdk --config Release
./temp/cmake-sdk/Release/sdk_example target/sample.fgb target/out.geojson
```

Use `--lon`, `--lat`, `--lang`, `--expect-id`, `--query`, and `--expect-count` when verifying custom real-world datasets and language packs.

---

## 5. Python SDK Installation, Library Selection & Diagnostics

### Installation

```bash
# Build and install a standard wheel (recommended for CI & isolated virtualenvs)
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# Or editable install inside a source checkout
python -m pip install -e bindings/python
```

### Native Shared Library Discovery Order

`TerraBoundEngine` locates `terrabound_ffi` in the following order and exposes the resolved path on `tb.library_path`:
1. Explicit `library_path=...` argument (raises `FileNotFoundError` immediately if missing);
2. `TERRABOUND_LIB` environment variable (raises `FileNotFoundError` if set to a missing path, never falling back silently);
3. `bin/` or `lib/` inside the release directory when `release=True`;
4. Workspace `target/release` and `target/debug` when imported from a source checkout—if both exist, **the more recently built binary is chosen** so an older `release` build never shadows a freshly compiled `debug` build;
5. Verifies `tb_abi_version() == 1` upon binding (`TerraBoundError("ABI mismatch: ...")` on mismatch).

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap") as tb:
    print("Loaded library:", tb.library_path)
    hit = tb.resolve(0.5, 0.5, allow_snap=False)
    boundary = tb.boundary({"stable_id": hit["stable_id"]})
    assert boundary["numberReturned"] == 1
```

You can also run the standalone ctypes script directly: `python examples/sdk/python_example.py target/sample.fgb`.
