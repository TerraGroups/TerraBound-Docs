---
title: "SDK Quickstart"
description: "Build native C ABI libraries and run the C and Python SDK examples against the public sample fixture."
weight: 10
---

This guide covers building the TerraBound C shared library (`terrabound_ffi`), installing the Python SDK, and running the standalone C and Python examples against the public sample dataset or custom releases.

---

## 1. Download a Release Archive or Build from Source

> **Using Prebuilt Archives**: You can download prebuilt multi-architecture archives directly from [GitHub Releases](https://github.com/TerraGroups/TerraBound/releases) (e.g., `terrabound-v1.0.0-linux-amd64.tar.gz`, `terrabound-v1.0.0-linux-arm64.tar.gz`, `terrabound-v1.0.0-windows-amd64.zip`). Unpacked archives contain `bin/`, `lib/`, `include/terrabound.h`, `python/`, and `LICENSE` (with no extraneous docs or repository files), letting you skip building from source.

```bash
# Build native shared library (terrabound_ffi) and FlatGeobuf compiler
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder

# Compile the bundled synthetic fixture into an indexed FlatGeobuf (.fgb)
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson \
  --output target/sample.fgb
```

Artifacts in `target/release/`:
- **Windows**: `terrabound_ffi.dll`, `terrabound_ffi.dll.lib`, `terrabound_ffi.lib`
- **Linux**: `libterrabound_ffi.so`, `libterrabound_ffi.a`
- **macOS**: `libterrabound_ffi.dylib`, `libterrabound_ffi.a`

Header: [`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)

---

## 2. C / C++ Integration & Standalone Example

1. Verify `tb_abi_version() == TB_ABI_VERSION` (`1`).
2. Open `.fgb` with `tb_engine_open_mmap`, `.geojson` with `tb_engine_open_in_memory`, or a verified bundle (`release.json`) with `tb_engine_open_mmap_release`.
3. Resolve coordinates with `tb_resolve_json` (size-negotiated caller buffer) and look up boundaries with `tb_boundary_json` (supports `stable_id`, `adm0`, `code_scheme`, `code`, `name`, `adm1..adm4`, `bbox`, `max_level`).
4. Free boundary results with `tb_json_free` and close the engine with `tb_engine_close`.

### Run [`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c) with the Public Sample

Linux / macOS:

```bash
cc -O2 -Icrates/terrabound-ffi/include examples/sdk/sdk_example.c \
  -Ltarget/release -lterrabound_ffi -o target/sdk_example
LD_LIBRARY_PATH=target/release DYLD_LIBRARY_PATH=target/release \
  ./target/sdk_example target/sample.fgb target/sample-boundary.geojson
```

Cross-platform CMake (works with either the repository root or an unpacked `release.py` directory):

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT="$(pwd)"
cmake --build temp/cmake-sdk --config Release
```

By default, `sdk_example` verifies:
- Exact hit `(0.5, 0.5)` → `match_type == "exact"`, `stable_id == "sample_district"`
- Out-of-coverage `(10.0, 10.0)` → `match_type == "no_match"`, `resolved_level == null`
- Out-of-range coordinate `(200.0, 0.0)` → status `-2`
- Boundary round-trip `{"stable_id":"sample_district"}` → `numberReturned == 1`

### Real-World Dataset Demo Options

When testing a custom release bundle containing real-world regions and i18n packs (for example China `CN_210711` + Japanese dictionary or Ireland `Cork` homonyms), pass explicit flags:

```bash
./target/sdk_example dist/my-release/release.json target/cork.geojson \
  --lon 121.138737 --lat 40.962505 --lang ja --expect-id CN_210711 \
  --query '{"name":"Cork","adm0":"IE","adm1":"85684963"}' --expect-count 2
```

---

## 3. Python SDK & Native Library Selection

### Install

```bash
# Install directly from an unpacked GitHub Release archive
python -m pip install ./python

# Or build and install a clean wheel from source (recommended for isolated/CI environments)
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# Or install in editable mode during workspace development
python -m pip install -e bindings/python
```

### How `TerraBoundEngine` Selects the Native Library

1. `library_path=...` keyword argument passed to `TerraBoundEngine(...)`.
2. `TERRABOUND_LIB` environment variable (raises `FileNotFoundError` if set to a missing file).
3. Release bundle directory (`bin/` or `lib/` next to `release.json` when `release=True`).
4. Source checkout `target/release` and `target/debug` (only inside the TerraBound repo; if both exist, selects the more recently built artifact so a fresh `debug` build is never shadowed by a stale `release` binary).

Check `tb.library_path` to confirm which binary was loaded:

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap") as tb:
    print("Loaded library:", tb.library_path)
    res = tb.resolve(0.5, 0.5, allow_snap=False)
    assert res["match_type"] == "exact"

    # Unambiguous round-trip from point resolution to full-precision boundary
    geojson = tb.boundary({"stable_id": res["stable_id"]})
    print("Returned features:", geojson["numberReturned"])
```

You can also run the standalone ctypes script directly against the sample FGB or a `release.json` bundle:

```bash
python examples/sdk/python_example.py target/sample.fgb --output target/out.geojson
```

> **Memory Note**: `tb_boundary_json` / `tb.boundary(...)` allocates the complete selected GeoJSON `FeatureCollection` in memory. On memory-constrained devices, always pass narrow filters (`stable_id`, `code`, `bbox`, or `max_level`) rather than `None`/`{}` on large datasets, and bound the `mmap` geometry cache via `cache_mb=...` or `tb.set_cache_budget_mb(...)`.

For full details, see [Schema & API Reference](../../reference/schema/) and [C / C++ & Python SDK Guide](../guide/).
