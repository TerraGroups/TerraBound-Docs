---
title: 数据流水线总览
description: TerraBound-Data 如何将上游 GIS 数据清洗、缝合并构建为 TerraBound 可加载的两份标准文件契约。
weight: 10
---

**[TerraBound-Data](https://github.com/TerraGroups/TerraBound-Data)** 仓库提供可复现的 Python 离线流水线，将外部行政区划矢量与多语言名称源转换为 `TerraBound` 引擎可直接编译与加载的标准输入。

## 环境准备

```bash
git clone https://github.com/TerraGroups/TerraBound-Data.git
cd TerraBound-Data
pip install -r requirements.txt
```

## 三条数据导入路径全景图

```text
  ┌─────────────────────────┐   ┌─────────────────────────────┐   ┌───────────────────────────────┐
  │ 路径 A：已有 Schema 1   │   │ 路径 B：普通 GIS GeoJSON    │   │ 路径 C：全球/多国 WOF 数据    │
  │ (如 sample.geojson)     │   │ (自定义代码/名称属性字段)   │   │ (downloader.py + 可选补洞与   │
  │                         │   │              │              │   │  本地权威图层缝合)            │
  └────────────┬────────────┘   │              ▼              │   │               │               │
               │                │       etl/stitcher.py       │   │               ▼               │
               │                │   (无需传 --wof-source)     │   │        etl/stitcher.py        │
               └────────────────┴──────────────┬──────────────┘   └───────────────┬───────────────┘
                                               ▼                                  │
                                  [ 标准 Schema 1 GeoJSON (EPSG:4326) ] ◄─────────┘
                                               │
                    ┌──────────────────────────┼──────────────────────────┐
                    ▼                          ▼                          ▼ (可选多语言)
       terrabound-FGBbuilder         terrabound-FGBbuilder            i18n/
       (--output <file.fgb>)         (--lod-dir <dir>)          (i18n_builder.py 或
       原精度 .fgb 主库              地图渐进加载 L0..L3 .fgb    SQLite run_pipeline.py)
                    │                          │                          │
                    ▼                          ▼                          ▼
     TerraBound/tools/check_geometry.py (独立二维拓扑审计)        manifest.json + <lang>.json
```

## 章节导航

- **[边界采集与缝合（ETL）](../etl-boundaries/)**：WOF 下载、宽松源多边形补洞、天地图中国省市县权威图层替换、`adm4` 街镇自定义导入与争议区处理。
- **[中国村居（ADM4–ADM5）扩展切片流水线](../china-villages/)**：分省 ADM4/ADM5 `.fgb` + `.tbidx` 运行期扩展切片生成、CRS 纠偏、国家统计局五级代码校验与中文语言包产出。
- **[多语言词典构建（i18n）](../i18n-dictionaries/)**：配置驱动与 SQLite 数仓化多语言流水线、优先级控制与商业宽松数据源。
- **[国家级基础元数据（`adm0_meta.json`）](../adm0-metadata/)**：与语言包解耦的国家/地区 ISO 编码、电话区号、旗帜 Emoji、货币码及邮编正则校验。
- **[数据来源与许可合规](../provenance-license/)**：上游宽松数据源许可证矩阵、禁止传染与非商用条款边界及署名要求。
