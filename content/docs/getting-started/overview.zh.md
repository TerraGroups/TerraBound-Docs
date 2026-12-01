---
title: 架构总览与行为约定
description: 辨疆（TerraBound）的定位、双仓库协作方式以及接入前必须确认的输入要求与默认行为。
weight: 10
---

**辨疆（TerraBound）** 是一款使用 Rust 编写的离线行政区划逆地理编码与原精度边界查询引擎。给定准备好的行政边界数据，引擎可将 `(longitude, latitude)` 解析为多级行政区划（`adm0`–`adm4`），并支持按 `stable_id`、行政代码、名称或视口包围盒取回原精度 GeoJSON 边界，同时提供 **`InMemoryEngine`（全内存）** 与 **`MmapEngine`（FlatGeobuf 内存映射按需解码）** 两种运行模式。

## 双仓库职责分工

为了保持引擎的纯粹性（纯 MIT 开源、零外部运行时依赖、自带数据 BYOD），项目拆分为两个通过文件契约解耦的独立仓库：

| 仓库 | 职责范围 | 契约衔接 |
| :--- | :--- | :--- |
| **[TerraBound](https://github.com/TerraGroups/TerraBound)** | Rust 核心双引擎、`terrabound-FGBbuilder` 编译器、CLI、HTTP 微服务、C ABI、Python SDK、独立二维拓扑审计器（`check_geometry.py`）与发布打包工具。 | 消费 Schema 1 GeoJSON / `.fgb` 与多语言词典包。 |
| **[TerraBound-Data](https://github.com/TerraGroups/TerraBound-Data)** | 上游数据采集（Who's On First、Natural Earth、HDX COD-AB、天地图）、宽松源补洞、政策掩膜缝合与多语言词典（`i18n`）构建流水线。 | 产出 **Schema 1 GeoJSON（`EPSG:4326`）** 与 **`manifest.json` + `<lang>.json`** 词典包。 |

两个仓库之间不共享运行期代码，仅通过这两份稳定的文件契约对接。

## 接入前必读：输入要求与行为约定

| 维度 | 说明与业务约定 |
| :--- | :--- |
| **定位与数据责任（BYOD）** | 引擎源码仓仅内置 MIT 许可的人工合成测试面（`data/sample/sample.geojson`，范围 `[0, 0]–[1, 1]`）。真实国家/全球覆盖与精度取决于使用者自行获取、转换或通过 `TerraBound-Data` 构建的数据源。 |
| **所需输入格式** | 经校验的 Schema 1 GeoJSON 或编译后的 `.fgb` 文件，坐标系须为 WGS-84（`EPSG:4326`），几何为闭合无自交二维 `Polygon`/`MultiPolygon`（跨 `±180°` 日期变更线面需预先切分）。 |
| **默认吸附（`allow_snap`）** | 默认开启（`allow_snap = true`，阈值 `50,000` 米，上限 `100,000` 米），用于吸收海岸线/岛屿附近的定位漂移（返回 `match_type = "nearest_snap"` 与 `snap_distance_meters`）。**若业务需要严格判定点是否落在行政面内，必须显式设置 `allow_snap = false`。** |
| **未命中（`no_match`）与 `ZZ` 占位** | 超出已加载多边形及吸附范围时返回 `match_type = "no_match"`、`stable_id = null`、`resolved_level = null`，同时 `adm0.code` 为占位码 `"ZZ"`。业务层必须根据 `match_type` 与 `resolved_level` 决策，**严禁将 `"ZZ"` 当作真实国家入库**。 |
| **点到边界稳定串联** | 点查询命中后均返回全局唯一的 `stable_id`，可直接传入 `boundary` 接口的 `stable_id` 过滤字段，在 CLI、HTTP、C ABI 与 Python SDK 中 $O(1)$ 唯一取回该实体的边界。 |
