---
title: "Architecture & Performance"
description: "InMemoryEngine vs MmapEngine architecture, spatial indexing, LOD tiers, and measured benchmarks."
weight: 10
---

**TerraBound (辨疆)** adopts a layered **"Python for Data Governance, Rust for Core Execution"** architecture that balances offline lightweight footprint, topological rigor, and cross-platform delivery.

---

## 1. High-Level Architecture

```text
  [Data Sources: Schema 1 GeoJSON / Custom GIS GeoJSON / WOF SQLite & Tar]
             │
             ▼
  ┌──────────────────────────┐
  │  Python ETL (tools/)     │  Field mapping, hierarchy alignment, optional policy mask, topology audit
  └──────────┬───────────────┘
             ▼
  ┌──────────────────────────┐
  │  terrabound-FGBbuilder   │  Topological verification, Hilbert R-Tree index, full-precision FGB / L0..L3 LOD
  └──────────┬───────────────┘
             ▼
  ┌────────────────────────────────────────────────────────────────┐
  │  terrabound-core                                               │
  │  ├── InMemoryEngine   (Eager in-memory R*-Tree)                │
  │  ├── MmapEngine       (On-demand mmap + 64 MiB O(1) LRU cache) │
  │  ├── MultiLodEngine   (Full-precision L3 primary + L0..L3 LOD) │
  │  └── TerraBoundEngine (Unified facade / i18n / Release check)  │
  └───────┬───────────────────────┬────────────────────────┬───────┘
          ▼                       ▼                        ▼
   terrabound-cli          terrabound-server        terrabound-ffi
   (CLI tool)              (Axum HTTP service)      (C ABI / Python SDK)
```

---

## 2. Core Design Principles

### 2.1 Dual Execution Modes & Measured Baseline (`InMemoryEngine` vs `MmapEngine`)

- **In-Memory Mode (`InMemoryEngine`)**: Decodes and validates all polygon vertices into memory at startup and builds an `rstar::RTree`. Suited for small-to-medium datasets or long-lived nodes with ample RAM where startup time is non-critical.
- **Memory-Mapped On-Demand Mode (`MmapEngine`)**: Validates only the `.fgb` header, Packed Hilbert R-Tree leaf bounding boxes, and canonical property dictionary at startup (**zero coordinate decoding**). Candidate polygons are decoded on demand from a read-only `memmap2::Mmap` by byte offset, backed by an $O(1)$ weighted LRU cache (default 64 MiB budget).

**Measured Conditions & Baseline** (Dataset: 45,586 global/county full-precision polygons in `boundaries.fgb`, `1,025.8 MiB`; Machine: Windows x86\_64, AMD Ryzen AI Max+ 395, `cargo build --release`, warm OS page cache, default `64 MiB` cache budget):
- **Engine Open Time**: **`571–593 ms`** with `MmapEngine` (`0` geometries decoded at startup), compared to **`64.20 s`** for full eager decoding and validation with `InMemoryEngine` on the same file.
- **Point Resolution Latency (`MmapEngine`)**: First-touch uncached single-point geometry decode + Ray Casting PIP takes ~**`88 µs`** (measured at `(114.0579, 22.5431)`); warm cached 8-city rotation over `1,000` iterations yields **P50 `3 µs`, P90 `4 µs`, P99 `8 µs`**.
- Reproduce on your target hardware via `terrabound-cli info --data <file.fgb> --mode mmap` and `terrabound-cli bench --data <file.fgb> --mode mmap --iterations 1000`.

### 2.2 Spatial Resolution Pipeline

1. **Input Normalization**: Automatically normalizes `WGS-84`, `GCJ-02`, and `BD-09` coordinates into `WGS-84`.
2. **R-Tree Candidate Pruning**: Narrows candidates via bounding-box intersection (handling `±180°` antimeridian equivalence and conservative high-latitude metric expansion).
3. **Exact Ray-Casting PIP**: Boundary-tolerant (`1e-7°`) Ray Casting with interior hole exclusion, breaking ties deterministically by deepest administrative level (`adm4..adm0`) and lexicographical `stable_id`.
4. **Geodesic Nearest Snapping**: When exact PIP misses and `allow_snap` is enabled, computes geodesic point-to-segment distance across exterior and hole rings within `snap_threshold_meters` and returns `nearest_snap`.

### 2.3 Bounded Resources & Streaming Export

- **HTTP Service (`terrabound-server`)**: Enforces independent admission limits (`16` active HTTP requests), compute concurrency (`2`), JSON response buffers (`8 × 4 MiB`), and boundary stream slots (`2` concurrent streams × `64 KiB` backpressured chunks) so slow consumers or broad queries cannot exhaust process memory; `GET /api/v1/boundary` encodes features incrementally as a chunked GeoJSON stream.
- **C ABI (`terrabound-ffi`)**: Uses caller buffer-length negotiation for `tb_resolve_json` to prevent truncation, and synchronous single-call owned allocation for `tb_boundary_json` so host languages do not manage complex pagination or streaming state machines.
