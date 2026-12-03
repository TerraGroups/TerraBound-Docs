---
title: "Runtime ADM4–ADM5 Extensions"
description: "Mount regional ADM4 (township/subdistrict) and ADM5 (village/community) FlatGeobuf extension shards at runtime without rebuilding global boundaries.fgb, with zero-scan disk R-Trees and .tbidx sidecars."
weight: 30
---

**TerraBound (辨疆)** supports mounting regional **ADM4** (township / subdistrict) and **ADM5** (village / community) FlatGeobuf (`.fgb`) extension shards dynamically at startup or via SDK without recompiling the global `boundaries.fgb` / `boundaries_l0.fgb`..`boundaries_l2.fgb` dataset.

> **Runtime Extensions vs. Compile-Time `custom_overlays`**:
> - **Runtime Extensions (`TerraBound`)**: extend hierarchy depth (`ADM4`–`ADM5`) dynamically on disk on top of an unchanged global base `.fgb` / `release.json`.
> - **Compile-Time `custom_overlays` (`TerraBound-Data`)**: replace a country's authoritative base geometry (`ADM0`–`ADM4`) and clip overlapping WOF polygons at ETL build time. See [Boundaries ETL & Custom Overlays](../../data-pipelines/etl-boundaries/#22-custom_overlays).

---

## 1. Architecture & Resolution Priority

1. **Zero-Scan Disk Spatial Indexing**: Each `.fgb` extension shard keeps an embedded FlatGeobuf R-Tree (`index_node_size >= 2`). Queries seek directly to candidate feature byte spans and fetch geometries through `SharedGeometryCache`.
2. **Optional Read-Only `.tbidx` Sidecars**: Prebuilding `<stem>.tbidx` (or `<name>.fgb.tbidx`) enables `O(1)` attribute lookups (`code`, `stable_id`, canonical name, metadata header) without touching `.fgb` bytes. Fingerprints bind `.tbidx` to its `.fgb`; tampering or staleness fails fast. Legacy `.fgb` files without `.tbidx` fall back cleanly to header metadata or a one-time attribute scan.
3. **Three-Tier Point Resolution (Last-Wins)**:
   - **Tier 3 (Highest Priority)**: Attached ADM4–ADM5 extensions (iterated in reverse attachment order, so a later extension overrides earlier ones at identical match quality);
   - **Tier 2**: `Mmap` primary L3 index;
   - **Tier 1**: `InMemory` fallback engine.
   Within Tier 3 and primary lookups, TerraBound runs two-phase **Exact Point-in-Polygon** before boundary-tolerance **Snap**.
4. **Viewport Parent Suppression**: For map viewports querying `bbox` + `zoom` + `max_level=4|5`, parent `ADM3` districts (and `ADM4` townships where `ADM5` shards exist) covered by mounted extensions are automatically suppressed to avoid duplicate overlapping polygons.

---

## 2. Building Valid Extension Shards & Prerequisites

Any `.fgb` extension shard built from Schema 1 GeoJSON must satisfy `FgbLayout` validation before TerraBound accepts it:

| Requirement | Constraint |
| --- | --- |
| Container | FlatGeobuf v3 (`.fgb`) with embedded spatial index (`index_node_size >= 2`) |
| Geometry | 2D XY (`Polygon` or `MultiPolygon`, no Z/M/T coordinates) |
| CRS | `EPSG:4326` (WGS-84) or `EPSG:4490` (CGCS2000) |
| Schema Columns | Single `String` column named `properties` encoding Schema 1 (`schema_version == 1`, `identity_schema == 1`) |
| Sidecar Index *(optional)* | Auto-detected at `<stem>.tbidx` or `<file>.fgb.tbidx`; mismatches with source `.fgb` fail startup |

Compile a Schema 1 GeoJSON shard with its `.tbidx` sidecar in one command using `terrabound-FGBbuilder`:

```bash
# Build indexed .fgb + .tbidx sidecar in one pass
terrabound-FGBbuilder --input gd_adm4_adm5.geojson --output extensions/44_guangdong.fgb --build-sidecar-index

# Or build sidecars retroactively without modifying existing .fgb files
terrabound-FGBbuilder --index-fgb-dir extensions/
```

See [FlatGeobuf Compiler & Geometry Audit](../fgb-compiler-and-audit/) for all compiler options and geometry verification (`tools/check_geometry.py`).

---

## 3. CLI, HTTP Server & SDK Attachment

* `--extension <PATH>` and `--i18n <DIR>` are **repeatable** flags (applied in order; later shards win).
* `--extension-dir <DIR>` takes a **single directory** (loaded before explicit `--extension` flags).

```bash
# HTTP server with an extension directory + explicit override shard + regional i18n pack
terrabound-server \
  --release release.json \
  --extension-dir /data/extensions \
  --extension /data/hotfix/440305_adm5.fgb \
  --i18n /data/i18n_44_zh \
  --host 127.0.0.1 --port 8080

# CLI point query and dataset summary
terrabound-cli \
  --data data/boundaries.fgb \
  --extension extensions/44_guangdong.fgb \
  resolve 113.95 22.54

terrabound-cli \
  --data data/boundaries.fgb \
  --extension-dir extensions/ \
  info
```

For C ABI (`tb_engine_attach_extension`, `tb_engine_attach_extension_dir`) and Python SDK (`extensions=`, `extension_dir=`, `tb.attach_extension*`) examples, see the [Multi-Language SDK Guide](../../sdk/guide/).

---

## 4. `extensions.json` Manifest & Release Packaging

### 4.1 Directory Manifest (`extensions.json`)

When `--extension-dir` points to a directory containing `extensions.json`, TerraBound loads entries in array order instead of lexicographical `*.fgb` filename order:

```json
{
  "extensions": [
    {
      "file": "44_guangdong_adm4.fgb",
      "enabled": true,
      "sha256": "optional-lowercase-hex-digest"
    },
    {
      "file": "4403_shenzhen_adm5.fgb",
      "enabled": true
    },
    {
      "file": "experimental_patch.fgb",
      "enabled": false
    }
  ]
}
```

Security and validation rules enforced at load time:
- **`file`**: Must be a relative path with normal path components only (`..` and absolute paths are rejected), and its canonicalized target cannot escape the extension directory (including via symlinks).
- **`enabled`**: Optional boolean defaulting to `true`; `false` skips the entry cleanly.
- **`sha256`**: Optional SHA-256 hex digest; any mismatch rejects startup/attachment immediately.
- If `extensions.json` is absent, all `*.fgb` files in the directory are attached in ascending lexicographical order.

### 4.2 Immutable Release Bundles (`release.py` / `release_matrix.py`)

Both release packagers accept **repeatable `--extension <FILE.fgb>`** flags (there is no `--extension-dir` flag on `pack`):

```bash
python tools/build/release.py pack \
  --lod-dir dist/lods \
  --i18n dist/i18n \
  --extension extensions/44_guangdong_adm4.fgb \
  --extension extensions/4403_shenzhen_adm5.fgb \
  --provenance provenance.json \
  --output dist/terrabound-release
```

Packaging guarantees:
- Only existing `.fgb` files with unique basenames are accepted.
- Shards are copied into `<output>/data/extensions/<filename>` (and sibling `<stem>.tbidx` sidecars are copied automatically if present).
- Every copied `.fgb` and `.tbidx` is recorded in `release.json` `files` (size + SHA-256) and listed in `"extensions"`. Opening `release.json` verifies and auto-attaches all listed extension shards.
