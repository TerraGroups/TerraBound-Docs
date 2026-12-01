---
title: "系统架构与性能基线"
description: "InMemoryEngine 与 MmapEngine 双引擎架构、空间索引、多级 LOD 与实测性能数据。"
weight: 10
---

**辨疆（TerraBound）** 采用“**Python 治数，Rust 铸核**”的分层架构，兼顾离线轻量化、拓扑精确性与跨平台交付能力。

---

## 1. 总体架构

```text
  [数据源: Schema 1 GeoJSON / 自有 GIS GeoJSON / WOF SQLite & Tar]
             │
             ▼
  ┌──────────────────────────┐
  │  Python ETL (tools/)     │  字段映射、层级对齐、可选政策掩膜隔离、拓扑审计
  └──────────┬───────────────┘
             ▼
  ┌──────────────────────────┐
  │  terrabound-FGBbuilder   │  拓扑复核、Hilbert R-Tree 索引、原精度 FGB / L0..L3 LOD
  └──────────┬───────────────┘
             ▼
  ┌────────────────────────────────────────────────────────────────┐
  │  terrabound-core                                               │
  │  ├── InMemoryEngine   (全内存 R*-Tree)                          │
  │  ├── MmapEngine       (Mmap 按需读取 + 64MiB O(1) LRU 缓存)      │
  │  ├── MultiLodEngine   (主库 L3 强约束 + L0..L3 渐进视口路由)      │
  │  └── TerraBoundEngine (统一查询门面 / i18n / Release 校验)       │
  └───────┬───────────────────────┬────────────────────────┬───────┘
          ▼                       ▼                        ▼
   terrabound-cli          terrabound-server        terrabound-ffi
   (命令行工具)             (Axum HTTP 服务)         (C ABI / Python SDK)
```

---

## 2. 核心设计要点

### 2.1 双引擎模式与实测性能基线（`InMemoryEngine` vs `MmapEngine`）

- **全内存模式（`InMemoryEngine`）**：打开时解码并校验全部多边形顶点至内存并构建 `rstar::RTree`，适合中小规模数据集或对全内存冷启动耗时不敏感的常驻节点。
- **内存映射按需模式（`MmapEngine`）**：打开时仅校验 `.fgb` 头部、Hilbert R-Tree 叶节点包围盒与属性字典，**零坐标解码**；查询时通过只读 `memmap2::Mmap` 按偏移量解码候选多边形，配合默认 64 MiB 权重上限的 $O(1)$ LRU 缓存。

**实测对比条件与指标**（数据集：45,586 个全球/区县原精度多边形 `boundaries.fgb`，文件大小 `1,025.8 MiB`；环境：Windows x86\_64，AMD Ryzen AI Max+ 395，`cargo build --release`，操作系统页缓存已预热，默认 `64 MiB` 缓存预算）：
- **引擎打开耗时**：`MmapEngine` 为 **`571–593 ms`**（启动几何解码次数 `0`），而同文件 `InMemoryEngine` 全量解码校验耗时 **`64.20 s`**。
- **点查询延迟（`MmapEngine`）**：首跳未命中缓存单点解码 + PIP 精算耗时约 **`88 µs`**（以 `(114.0579, 22.5431)` 为例）；8 城市循环热缓存 `1,000` 次迭代延迟为 **P50 `3 µs`、P90 `4 µs`、P99 `8 µs`**。
- 可在目标机器通过 `terrabound-cli info --data <file.fgb> --mode mmap` 与 `terrabound-cli bench --data <file.fgb> --mode mmap --iterations 1000` 复现测量。

### 2.2 空间计算流水线

1. **输入归一化**：支持 `WGS-84`、`GCJ-02`、`BD-09` 自动转换至 `WGS-84`。
2. **R-Tree 粗筛**：基于候选包围盒（支持 `±180°` 日期变更线双向展开与高纬保守扩展）快速收敛候选集。
3. **Ray Casting 精算**：带边界容差（`1e-7°`）与内孔洞排除的射线交叉判定，按真实行政深度（`adm4..adm0`）与 `stable_id` 字典序确定唯一归属。
4. **测地线最近吸附**：未精确命中且开启 `allow_snap` 时，计算点到边界线段（含孔洞）的球面距离，在阈值内返回 `nearest_snap`。

### 2.3 有界资源与流式导出

- **HTTP 服务（`terrabound-server`）**：通过独立的请求准入（`16`）、计算并发（`2`）、JSON 响应缓冲（`8 × 4 MiB`）及流式下载槽位（`2` 路并发、`64 KiB` 分块背压）防止慢客户端或大查询耗尽内存；`GET /api/v1/boundary` 按要素逐个编码流式输出。
- **C ABI（`terrabound-ffi`）**：点查询使用长度协商避免截断；边界查询通过单次同步分配完整返回，不向宿主语言暴露分页或流状态机。
