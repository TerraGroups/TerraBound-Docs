---
title: "C / C++ & Python SDK Guide"
description: "Complete reference for release archive targets, terrabound-ffi C ABI parameters & outputs, and Python SDK APIs."
weight: 20
---

This manual is intended for developers integrating the TerraBound offline engine into C/C++, Python, mobile, or embedded applications. It covers prebuilt multi-arch release archives, every C ABI (`ABI 1`) function signature and payload schema, and the Python SDK API reference.

---

## 1. Prebuilt Release Archives (`v1.0.0+`) & Build Targets

### 1.1 GitHub Release Archives

[GitHub Releases](https://github.com/TerraGroups/TerraBound/releases) publishes six ready-to-use multi-architecture archives along with a combined `SHA256SUMS` manifest. Archive names use clean `<os>-<arch>` slugs (omitting redundant Rust target segments such as `unknown`, `pc`, `msvc`, and `apple-darwin`):

| Release Archive (`v1.1.0`) | Platform & CPU Architecture | Archive Contents |
| --- | --- | --- |
| `terrabound-v1.1.0-linux-amd64.tar.gz` | Linux x86-64 (`amd64`) | `bin/`, `include/terrabound.h`, `lib/libterrabound_ffi.so` & `.a`, `python/`, `LICENSE` |
| `terrabound-v1.1.0-linux-arm64.tar.gz` | Linux ARM64 (`arm64` / AArch64) | `bin/`, `include/terrabound.h`, `lib/libterrabound_ffi.so` & `.a`, `python/`, `LICENSE` |
| `terrabound-v1.1.0-windows-amd64.zip` | Windows x64 (`amd64`) | `bin/` (`.exe` + `terrabound_ffi.dll`), `include/terrabound.h`, `lib/` (`.dll.lib` / `.lib`), `python/`, `LICENSE` |
| `terrabound-v1.1.0-windows-arm64.zip` | Windows ARM64 (`arm64`) | `bin/` (`.exe` + `terrabound_ffi.dll`), `include/terrabound.h`, `lib/` (`.dll.lib` / `.lib`), `python/`, `LICENSE` |
| `terrabound-v1.1.0-macos-amd64.tar.gz` | Intel macOS (`amd64`) | `bin/`, `include/terrabound.h`, `lib/libterrabound_ffi.dylib` & `.a`, `python/`, `LICENSE` |
| `terrabound-v1.1.0-macos-arm64.tar.gz` | Apple Silicon macOS (`arm64`) | `bin/`, `include/terrabound.h`, `lib/libterrabound_ffi.dylib` & `.a`, `python/`, `LICENSE` |

Clean archive directory layout (repository `docs/`, `CHANGELOG.md`, `examples/`, and sample fixtures are excluded):

```text
terrabound-v1.1.0-linux-amd64/
├── LICENSE
├── bin/
│   ├── terrabound-FGBbuilder
│   ├── terrabound-cli
│   └── terrabound-server
├── include/
│   └── terrabound.h
├── lib/
│   ├── libterrabound_ffi.a
│   └── libterrabound_ffi.so
└── python/
    ├── README.md
    ├── pyproject.toml
    └── terrabound/
        └── __init__.py
```

### 1.2 Building from Source & Cross-Compilation Target Mapping

Build the shared library and FlatGeobuf compiler for the current host platform:

```bash
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson --output target/sample.fgb
```

When cross-compiling via `tools/build/build_sdk.py --target <TRIPLE>` or packaging via `tools/build/release_matrix.py archive`, internal Rust compiler triples map to clean `<os>-<arch>` archive slugs as follows:

| Release Slug (`<os>-<arch>`) | Rust Target Triple (`--target`) | Platform | Artifacts | Minimum Requirements |
| --- | --- | --- | --- | --- |
| `windows-amd64` | `x86_64-pc-windows-msvc` | Windows x64 | `.dll` / `.dll.lib` / `.lib` | Windows 10+, VC++ Runtime |
| `windows-arm64` | `aarch64-pc-windows-msvc` | Windows ARM64 | `.dll` / `.dll.lib` / `.lib` | Windows 10/11 ARM64 |
| `linux-amd64` | `x86_64-unknown-linux-gnu` | Linux x86-64 | `.so` / `.a` | glibc 2.17+ |
| `linux-arm64` | `aarch64-unknown-linux-gnu` | Linux ARM64 | `.so` / `.a` | glibc 2.17+ |
| `linux-arm` | `armv7-unknown-linux-gnueabihf` | Linux ARMv7 hard-float | `.so` / `.a` | glibc 2.17+ |
| `macos-amd64` | `x86_64-apple-darwin` | Intel macOS | `.dylib` / `.a` | macOS 11.0+ |
| `macos-arm64` | `aarch64-apple-darwin` | Apple Silicon macOS | `.dylib` / `.a` | macOS 11.0+ |
| `android-arm64` | `aarch64-linux-android` | Android arm64-v8a | `.so` / `.a` | Android API 24+ |
| `android-arm` | `armv7-linux-androideabi` | Android armeabi-v7a | `.so` / `.a` | Android API 24+ |
| `android-amd64` | `x86_64-linux-android` | Android x86_64 | `.so` / `.a` | Android API 24+ |
| `ios-arm64` | `aarch64-apple-ios` | iOS ARM64 device | `.a` | iOS 13.0+ |
| `ios-sim-arm64` | `aarch64-apple-ios-sim` | Apple Silicon iOS Simulator | `.a` | iOS 13.0+ |
| `ios-sim-amd64` | `x86_64-apple-ios` | Intel iOS Simulator | `.a` | iOS 13.0+ |

---

## 2. C ABI: Version Check & Engine Lifecycle

Header: [`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h) (`TB_ABI_VERSION = 1`). Initialize one `tb_engine_t*` handle at process startup and reuse it concurrently across read-only threads.

| C Function Signature | Input Parameters | Return Value & Memory Contract |
| --- | --- | --- |
| `uint32_t tb_abi_version(void)` | None | Returns `1` (`TB_ABI_VERSION`); verify before opening any handle |
| `const char *tb_version(void)` | None | Static library-owned UTF-8 version string (e.g., `"1.0.0"`); **do not free** |
| `tb_engine_t *tb_engine_open_mmap_release(const char *manifest_path)` | `manifest_path`: UTF-8 path to `release.json` | Verified on-demand `mmap` handle with bundled dictionaries; `NULL` on failure (**recommended for production**) |
| `tb_engine_t *tb_engine_open_mmap(const char *path)` | `path`: UTF-8 path to validated `.fgb` | On-demand `mmap` handle (built-in names only); `NULL` on failure |
| `tb_engine_t *tb_engine_open_in_memory_release(const char *manifest_path)` | `manifest_path`: UTF-8 path to `release.json` | Eager in-memory handle with verified bundled dictionaries; `NULL` on failure |
| `tb_engine_t *tb_engine_open_in_memory(const char *path)` | `path`: UTF-8 path to `.geojson` or `.fgb` | Eager R\*-Tree in-memory handle; `NULL` on failure |
| `int32_t tb_engine_attach_extension(tb_engine_t *engine, const char *path)` | `engine`: handle; `path`: UTF-8 path to extension `.fgb` shard (optional `.tbidx` sidecar auto-detected) | Attach read-only ADM4–ADM5 extension before concurrent queries; `0` = ok, `-1` = invalid ptr, `-2` = error ([ADM4–ADM5 Extensions](../../engine/extensions-adm4-adm5/)) |
| `int32_t tb_engine_attach_extension_dir(tb_engine_t *engine, const char *dir)` | `engine`: handle; `dir`: UTF-8 path to shard directory (respects `extensions.json` if present) | Discover and attach all extension `.fgb` shards before concurrent queries; `0` / `-1` / `-2` |
| `int32_t tb_engine_load_i18n_dir(tb_engine_t *engine, const char *dir)` | `engine`: handle; `dir`: UTF-8 path to i18n directory (`manifest.json` + `<lang>.json`) | Verify SHA-256 digests and merge dictionary packs transactionally before concurrent queries; `0` / `-1` / `-2` |
| `int32_t tb_engine_set_cache_budget_bytes(const tb_engine_t *engine, size_t bytes)` | `engine`: handle; `bytes`: LRU cache limit (`0` clears & disables) | `0` = updated; `1` = in-memory engine (no-op); `-1` = `engine` is `NULL` |
| `int32_t tb_convert_coord(double lon, double lat, const char *from_coord, const char *to_coord, double *out_lon, double *out_lat)` | `from_coord`/`to_coord`: `"wgs84"`, `"cgcs2000"`, `"gcj02"`, or `"bd09"` | `0` = ok; `-1` = invalid pointer contract; `-2` = invalid coordinate or type |
| `void tb_engine_close(tb_engine_t *engine)` | `engine`: handle (`NULL` allowed) | Call once after all queries finish |

```c
// Mount ADM4–ADM5 extension directory, override shard, and extra i18n pack before querying
tb_engine_t *engine = tb_engine_open_mmap("data/boundaries.fgb");
if (engine) {
    tb_engine_attach_extension_dir(engine, "data/extensions");
    tb_engine_attach_extension(engine, "data/hotfix/440305_adm5.fgb");
    tb_engine_load_i18n_dir(engine, "data/i18n_44_zh");
}
```

> **Note**: While an engine handle is open, underlying `.fgb` and release bundle files must remain read-only and immutable. To update data, write to a new directory and switch handles rather than overwriting open `.fgb` files in place.

---

## 3. C ABI: Coordinate Resolution (`tb_resolve_json`)

```c
int32_t tb_resolve_json(
    const tb_engine_t *engine,
    double lon,
    double lat,
    const char *options,
    char *output,
    size_t capacity,
    size_t *required
);
```

### 3.1 Input Parameters

| Parameter | Type | Constraints | Description |
| --- | --- | --- | --- |
| `engine` | `const tb_engine_t *` | Required, non-null | Opened engine handle |
| `lon` | `double` | Finite `[-180.0, 180.0]` | Longitude (NaN / Inf / out-of-range returns `-2`) |
| `lat` | `double` | Finite `[-90.0, 90.0]` | Latitude (NaN / Inf / out-of-range returns `-2`) |
| `options` | `const char *` | Nullable | UTF-8 JSON `ResolveOptions` (pass `NULL` for defaults; schema below) |
| `output` | `char *` | `NULL` when probing | Caller buffer for NUL-terminated UTF-8 JSON (must not alias input) |
| `capacity` | `size_t` | `0` when probing | Capacity of `output` in bytes |
| `required` | `size_t *` | Required, non-null | Receives total bytes **including trailing NUL** (set to `0` on error) |

`options` JSON fields (all optional):

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `coord_type` | `string` | `"wgs84"` | Input CRS: `"wgs84"`, `"gcj02"`, or `"bd09"` |
| `allow_snap` | `bool` | `true` | Snap near coastlines/islands; set to `false` for strict polygon containment |
| `snap_threshold_meters` | `number` | `50000.0` | Maximum snap radius in meters; must be in `(0, 100000]` |
| `lang` | `string \| null` | `null` | Target locale code (e.g., `"zh"`, `"zh-hk"`, `"en"`, `"ja"`, `"fr"`) |

### 3.2 Return Status Codes

| Status | Meaning |
| --- | --- |
| `0` | Success: `output[0..required-1]` holds complete NUL-terminated UTF-8 JSON |
| `1` | Buffer too small (or `output == NULL` probe): allocate `*required` bytes and retry |
| `-1` | Invalid pointer contract (`engine == NULL`, `required == NULL`, or `capacity > 0` with `output == NULL`) |
| `-2` | Out-of-range coordinate or invalid `options` JSON |
| `-3` | Internal JSON serialization failure |

### 3.3 Output JSON Schema (`ResolveResult`)

| Field | JSON Type | Description |
| --- | --- | --- |
| `stable_id` | `string \| null` | Deepest matched entity identifier (`null` on `disputed_area` / `no_match`) |
| `match_type` | `string` | `"exact"`, `"nearest_snap"`, `"disputed_area"`, or `"no_match"` |
| `resolved_level` | `integer \| null` | Matched depth `0` (`adm0`) .. `5` (`adm5`), or `null` when unmatched |
| `formatted_address` | `string` | Formatted address localized to requested `lang` |
| `formatted_address_en` | `string` | Standardized English hierarchy string (finest-to-coarsest) |
| `adm0` | `AdminUnit` | Country / territory unit (always present; `adm0.code == "ZZ"` on `no_match` / `disputed_area`) |
| `adm1` .. `adm5` | `AdminUnit` | First- through fifth-order units (omitted from JSON when `None`) |
| `hierarchy_codes` | `string[]` | Ordered `code` chain from `adm0` to deepest matched unit (`[]` when unmatched) |
| `display_names` | `object` | Localized names map: `{"adm0": {"name": "...", "language": "..."}, ...}` |
| `snap_distance_meters` | `number` | Geodesic distance in meters (present only on `nearest_snap` / `disputed_area`) |
| `latency_us` | `integer` | Resolution latency in microseconds |

Each `AdminUnit` object contains: `stable_id` (`string`), `code_scheme` (`string`), `code` (`string`), `name` (`{"zh": "...", "en": "...", "local"?: "..."}`), and optional `local_type` (`string`).

Complete JSON response example:

```json
{
  "stable_id": "sample_district",
  "display_names": {
    "adm0": { "name": "Synthetic", "language": "en" },
    "adm1": { "name": "Sample Province", "language": "en" },
    "adm3": { "name": "Sample District", "language": "en" }
  },
  "match_type": "exact",
  "resolved_level": 3,
  "formatted_address": "Synthetic Sample Province Sample District",
  "formatted_address_en": "Sample District, Sample Province, Synthetic",
  "adm0": {
    "stable_id": "sample_country",
    "code_scheme": "synthetic",
    "code": "XX",
    "name": { "zh": "合成国家", "en": "Synthetic", "local": "Synthetic" }
  },
  "adm1": {
    "stable_id": "sample_province",
    "code_scheme": "synthetic",
    "code": "XX-01",
    "name": { "zh": "样本省", "en": "Sample Province", "local": "Sample Province" }
  },
  "adm3": {
    "stable_id": "sample_district",
    "code_scheme": "synthetic",
    "code": "XX-01-01",
    "name": { "zh": "样本区", "en": "Sample District", "local": "Sample District" }
  },
  "hierarchy_codes": ["XX", "XX-01", "XX-01-01"],
  "latency_us": 18
}
```

---

## 4. C ABI: Full-Precision Boundary Lookup (`tb_boundary_json`)

```c
int32_t tb_boundary_json(const tb_engine_t *engine, const char *query, tb_json_t **result);
const char *tb_json_data(const tb_json_t *result);
size_t tb_json_length(const tb_json_t *result);
void tb_json_free(tb_json_t *result);
```

### 4.1 Input Parameters & `query` JSON Filters

- `engine`: opened engine handle (required).
- `query`: UTF-8 JSON `BoundaryQuery` string; **passing `NULL` or `"{}"` selects a whole-dataset export**. Non-empty queries must supply at least one non-blank filter below; **unknown or blank fields return `-2`**:

| `query` Field | Type | Description |
| --- | --- | --- |
| `stable_id` | `string` | Exact entity identifier (from `ResolveResult.stable_id` for $O(1)$ round-trip) |
| `adm0` | `string` | Country / territory `adm0.code` (e.g., `"CN"`, `"FR"`, `"US"`) |
| `code_scheme` | `string` | Code scheme identifier (e.g., `"gb2260"`, `"wof"`, `"synthetic"`) |
| `code` | `string` | Administrative code (e.g., `"440305"`) |
| `name` | `string` | Exact or suffix-normalized name (`zh`, `en`, or `local`, case-insensitive) |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `string` | Hierarchy name/code filters for disambiguation |
| `bbox` | `number[4]` | Viewport bounding box `[min_lon, min_lat, max_lon, max_lat]` (`min_lon <= max_lon`) |
| `max_level` | `integer` | Maximum administrative depth filter (`0`..=`5`) |

### 4.2 Return Status Codes & Output Schema

| Status | Meaning |
| --- | --- |
| `0` | Complete success (`*result` holds owned UTF-8 GeoJSON; free via `tb_json_free`) |
| `-1` | Invalid pointer contract (`engine == NULL`, `result == NULL`, or `*result != NULL`) |
| `-2` | Invalid JSON, unknown field, blank filter, out-of-range `bbox`, or `max_level > 5` |
| `-3` | Serialization failure |
| `-4` | Output buffer allocation or size limit failure |

Output JSON is a standard RFC 7946 GeoJSON `FeatureCollection`:
- Top level: `{"type": "FeatureCollection", "numberReturned": <usize>, "features": [...]}`
- Each `Feature` contains: `type` (`"Feature"`), `id` (`stable_id`), `bbox` (`[f64; 4]`), `geometry` (`{"type": "MultiPolygon", "coordinates": ...}`), and `properties` (`schema_version`, `id`, `stable_id`, `source_id`, `code`, `name`, `name_en`, `level`, `formatted_address`, `formatted_address_en`, `adm0`, `adm1`..`adm4`, optional `adm5`, `centroid` `[lon, lat]`).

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

### 4.3 Building & Running the Standalone C Example

[`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c) and [`examples/sdk/CMakeLists.txt`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/CMakeLists.txt) work with both a source checkout and an unpacked release directory:

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT=.
cmake --build temp/cmake-sdk --config Release
./temp/cmake-sdk/Release/sdk_example target/sample.fgb target/out.geojson
```

---

## 5. Python SDK Installation, Library Selection & Full API Reference

### 5.1 Installation

```bash
# Option A: Install directly from an unpacked GitHub Release archive
python -m pip install ./python

# Option B: Build and install a standard wheel from source
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# Option C: Editable install inside a source checkout
python -m pip install -e bindings/python
```

### 5.2 Native Shared Library Discovery Order

`TerraBoundEngine` locates `terrabound_ffi` in the following order and exposes the resolved path on `tb.library_path`:
1. Explicit `library_path=...` argument (raises `FileNotFoundError` immediately if missing);
2. `TERRABOUND_LIB` environment variable (raises `FileNotFoundError` if set to a missing path, never falling back silently);
3. `bin/` or `lib/` inside the release directory when `release=True`;
4. Workspace `target/release` and `target/debug` when imported from a source checkout (choosing the more recently built artifact if both exist);
5. Verifies `tb_abi_version() == 1` (`EXPECTED_ABI_VERSION`), raising `TerraBoundError` on mismatch.

### 5.3 Python API Parameters & Return Values

#### `TerraBoundEngine(path, *, mode="in_memory", release=False, cache_mb=None, library_path=None, extensions=None, extension_dir=None, i18n_dirs=None)`

| Parameter | Type & Default | Description |
| --- | --- | --- |
| `path` | `str \| Path` (required) | Dataset path (`.fgb` / `.geojson`), or path to `release.json` when `release=True` |
| `mode` | `str = "in_memory"` | Execution mode: `"in_memory"` or `"mmap"` (invalid values raise `ValueError`) |
| `release` | `bool = False` | Set `True` to open an immutable `release.json` bundle with SHA-256 verification and i18n packs |
| `cache_mb` | `int \| None = None` | Sets shared `mmap` / extension LRU geometry cache budget in MiB |
| `library_path` | `str \| Path \| None = None` | Optional explicit path to the native `terrabound_ffi` shared library |
| `extensions` | `Sequence[str \| Path] \| None = None` | Optional list of ADM4–ADM5 extension `.fgb` shards to attach in order (Last-Wins) |
| `extension_dir` | `str \| Path \| None = None` | Optional directory of extension `.fgb` shards (attaches before `extensions`; respects `extensions.json`) |
| `i18n_dirs` | `Sequence[str \| Path] \| None = None` | Optional list of i18n pack directories to verify and merge transactionally in order |

- Properties: `tb.library_path -> Path`, `tb.version -> str`.
- Runtime Attachment Methods (call before concurrent queries):
  - `tb.attach_extension(path: str | Path) -> None`
  - `tb.attach_extension_dir(extension_dir: str | Path) -> None`
  - `tb.load_i18n_dir(i18n_dir: str | Path) -> None`
- Lifecycle: Use `with TerraBoundEngine(...) as tb:` or call `tb.close()`. See [Runtime ADM4–ADM5 Extensions](../../engine/extensions-adm4-adm5/).

Example mounting an extension directory, an override shard, and an extra regional i18n pack:

```python
with TerraBoundEngine(
    "data/boundaries.fgb",
    mode="mmap",
    cache_mb=128,
    extension_dir="data/extensions",
    extensions=["data/hotfix/440305_adm5.fgb"],
    i18n_dirs=["data/i18n_44_zh"],
) as tb:
    res = tb.resolve(113.95, 22.54, lang="zh-CN")
    print(res["adm4"], res.get("adm5"))
```

#### `tb.resolve(lon, lat, *, coord_type="wgs84", allow_snap=True, snap_threshold_meters=50000.0, lang=None) -> dict`

| Parameter | Type & Default | Description |
| --- | --- | --- |
| `lon`, `lat` | `float` (required) | Longitude `[-180, 180]` and latitude `[-90, 90]` |
| `coord_type` | `str = "wgs84"` | `"wgs84"`, `"gcj02"`, or `"bd09"` |
| `allow_snap` | `bool = True` | Enable coastal/island boundary snapping |
| `snap_threshold_meters` | `float = 50000.0` | Maximum snap radius in meters (max `100000.0`) |
| `lang` | `str \| None = None` | Target locale code (e.g., `"zh"`, `"zh-hk"`, `"en"`, `"ja"`) |

- **Returns**: Python `dict` matching the exact [`ResolveResult` JSON Schema](#33-output-json-schema-resolveresult). Raises `TerraBoundError` on non-zero C ABI status.

#### `tb.boundary(query=None, *, coord_type=None, output_coord_type=None) -> dict`

Queries GeoJSON `FeatureCollection` geometry slices using optional `stable_id`, `code`, `name`, `adm0..adm5`, `bbox`, `zoom`, `lod`, and `max_level` filters in `query`, plus optional `coord_type` (for `bbox` input coordinates) and `output_coord_type` (output geometry coordinate system).

| Parameter | Type & Default | Description |
| --- | --- | --- |
| `query` | `dict \| None = None` | Filter dictionary using any key from [`BoundaryQuery` Filters](#41-input-parameters--query-json-filters); `None` or `{}` exports all features |
| `coord_type` | `str \| None = None` | Optional input CRS for `bbox` filter (`"wgs84"`, `"gcj02"`, or `"bd09"`) |
| `output_coord_type` | `str \| None = None` | Optional output geometry CRS (`"wgs84"`, `"cgcs2000"`, `"gcj02"`, or `"bd09"`) |

- **Returns**: GeoJSON `FeatureCollection` dictionary (`{"type": "FeatureCollection", "numberReturned": int, "features": [...]}`).

#### `tb.convert_coord(lon, lat, from_coord, to_coord) -> tuple[float, float]`

Converts `(lon, lat)` between `"wgs84"`, `"cgcs2000"`, `"gcj02"`, and `"bd09"`, returning `(out_lon, out_lat)` or raising `TerraBoundError` on invalid inputs.

#### Cache Control Methods

- `tb.set_cache_budget_bytes(num_bytes: int) -> bool`: Resize `mmap` geometry cache (`0` clears and disables; returns `True` if applied, `False` for `in_memory`).
- `tb.set_cache_budget_mb(mb: int) -> bool`: Convenience MiB wrapper.

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap", cache_mb=64) as tb:
    print("Loaded library:", tb.library_path, "version:", tb.version)
    hit = tb.resolve(0.5, 0.5, allow_snap=False, lang="en")
    assert hit["match_type"] == "exact"
    boundary = tb.boundary({"stable_id": hit["stable_id"]})
    assert boundary["numberReturned"] == 1
```
