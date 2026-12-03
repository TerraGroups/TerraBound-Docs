---
title: "Schema 1、HTTP/C ABI 与运维规范"
description: "Schema 1 GeoJSON 字段定义、FlatGeobuf 编码、HTTP 接口、C ABI 契约、错误码与生产运维规范。"
weight: 10
---

本文档定义 TerraBound 1.1.0 的数据格式（Schema 1）、空间判定与结果契约、HTTP API 输入输出参数表、C ABI（ABI 1）及部署运维规范。

---

## 1. 行政实体与数据格式

每个行政区划实体对应 GeoJSON `FeatureCollection` 中的一个 `Feature`，几何类型为二维 `Polygon` 或 `MultiPolygon`（坐标顺序 `[longitude, latitude]`，基准 WGS-84 / `EPSG:4326`）。

### 1.1 `properties` 字段规范

| 字段 | 类型 | 规则 |
| --- | --- | --- |
| `schema_version` | `integer` | 必须为 `1` |
| `stable_id` | `string` | 实体全局唯一标识，非空，最多 512 UTF-8 字节 |
| `source_id` | `string` | 上游来源标识，非空，最多 512 UTF-8 字节 |
| `adm0` | `AdminUnit` | 必填；`code` 为 2 位大写 ISO 3166-1 alpha-2（国家/地区） |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `AdminUnit \| null` | 国际标准化 6 层结构定义（ADM1=省/州，ADM2=地级市/macrocounty，ADM3=区县/county，ADM4=乡镇/街道，ADM5=村/社区；标准 WOF 构建最深至 `adm3`，可通过 [运行期 ADM4–ADM5 扩展切片](../../engine/extensions-adm4-adm5/) 或 `layers.township` 接入区域级 `adm4`–`adm5`） |
| `code` / `level` | `string / u8` | 可选派生字段；若提供则必须与主层级一致（`0..=5`） |

`AdminUnit` 结构：
- `stable_id`：该行政单元的唯一标识，同时用作多语言词典键。
- `code_scheme`：代码体系（如 `iso3166-1`、`gb2260`、`gb10114`、`wof`、`synthetic`）。
- `code`：非空 ASCII 行政代码，最多 256 字节。
- `name`：`{"zh": "...", "en": "...", "local": "..."}`（`zh` 与 `en` 必填，`local` 可选）。
- `local_type`：可选本土/当地行政区划称谓（如 `"Province"`、`"Prefecture-level city"`、`"County"`、`"Département"`、`"Township"`）。

参考样本：[`data/sample/sample.geojson`](https://github.com/TerraGroups/TerraBound/blob/main/data/sample/sample.geojson)。

### 1.2 FlatGeobuf (`.fgb`) 普通编译与可选简化

`terrabound-FGBbuilder` 将校验通过的 Schema 1 数据编译为带 Packed Hilbert R-Tree 空间索引的 FlatGeobuf 文件：
- CRS 声明为 `EPSG:4326`（仅二维 XY），头部 `metadata` 包含 `{"schema_version": 1, "identity_schema": 1}`，属性序列化在单列 `properties`（JSON 字符串）中。
- **普通原精度编译（默认 `--simplify 0.0` 且不指定 `--max-level`）**：无损保留全部原始 `f64` 顶点与孔洞，不做任何抽稀或坐标量化；写入临时文件后自动重载逐实体比对属性与几何，通过后原子替换目标文件。用于**点查询主库**及**原精度边界导出**。
- **可选拓扑简化与层级聚合（`--simplify <deg>` / `--max-level <0..4>` / `--lod-dir <DIR>`）**：识别相邻多边形共享弧段与三岔节点（junction），执行共享边界一致的 Visvalingam-Whyatt 保拓扑抽稀；若某环简化后退化或自交则自动保留原几何，配合 `--max-level` 将下级面溶解（dissolve）为上级轮廓。所有请求的 LOD 档位先在临时目录全部构建校验成功后再落盘，任一档位失败均返回非零退出码且不污染既有产物。

---

## 2. 空间计算、结果判定与往返查询契约

### 2.1 判定优先级与业务决策规则

1. **`exact`（精确命中）**：点位于多边形内部或边界容差内（排除内孔洞）。第一阶段先检查所有空间相交的扩展分片与主库，优先返回真实层级最深（`adm5 > adm4 > adm3 > adm2 > adm1 > adm0`）的实体；同层级交叉采用 **Last-Wins（后挂载覆盖前者）**，余下平局按 `stable_id` 字典序裁决。
2. **`nearest_snap`（动态边界吸附）**：仅在第一阶段全部图层均未 `exact` 命中且 `allow_snap = true`（默认开启）时触发，在 `snap_threshold_meters`（默认 `50,000` 米，上限 `100,000` 米）内跨全层搜索测地线距离最近的多边形边（含孔洞边），返回 `snap_distance_meters`。**业务建议**：海岸/岛屿 GPS 漂移容错可保留吸附并结合 `snap_distance_meters` 设定业务阈值；若需严格判定坐标是否落在行政面内，必须显式传 `allow_snap = false`。
3. **`disputed_area`（严格模式下的跨界微缝隙 / 争议地区提示）**：当显式指定严格精确模式（`allow_snap = false`）且点位未落入任何多边形内部，但落入两个不同国家（`adm0.code`）交界处因底图缝合或碎屑剔除留下的窄微缝隙（两侧多边形测地线距离均 `<= 2,000` 米）时返回：
   - `match_type = "disputed_area"`，`stable_id = null`，`resolved_level = null`，`hierarchy_codes = []`，`adm0.code = "ZZ"`（名称 `"争议地区"` / `"Disputed Area"`）
   - `formatted_address = "<最近参考政区全称>附近，争议地区"`（优先引用本国权威自定义图层一侧政区名，例如 `"中国西藏自治区山南市错那市附近，争议地区"`；英文为 `"Near <Address>, Disputed Area"`），并附带至参考政区边界的距离 `snap_distance_meters`。
4. **`no_match`（未命中）**：未命中任何多边形且不属于跨界微缝隙（或超出吸附范围）时返回：
   - `match_type = "no_match"`，`stable_id = null`，`resolved_level = null`，`hierarchy_codes = []`
   - `adm0.code = "ZZ"`（ISO 保留占位码，名称为 `"未知区域"` / `"Unknown Region"`）
   - **调用方注意**：业务代码必须依据 `match_type` 与 `resolved_level` 判断是否命中，**切勿将占位码 `"ZZ"` 当作真实国家写入业务库**。在未接入独立海洋或全球覆盖掩膜前，`no_match` 仅代表“不在当前已加载的数据集多边形内”，无法单凭该状态区分公海与未导入国家的数据缺口（可通过 `GET /api/v1/info` 的 `bounds` 与发布包 `provenance.json` 核查数据集覆盖范围）。

### 2.2 点查询到边界的稳定往返与重名规则

`BoundaryQuery` 支持以下过滤字段（至少提供一个非空白条件；C ABI / Python SDK 传 `NULL`/`None`/`{}` 或 HTTP 不带过滤参数时表示导出当前档位全部要素）：
- **精确唯一取回（推荐）**：直接使用点查询返回的 `stable_id` 构造 `{"stable_id": "<id>"}`（或 `?stable_id=<id>`），$O(1)$ 唯一命中原实体。
- **按行政代码取回**：组合 `adm0`、`code_scheme` 与 `code`（如 `{"adm0": "FR", "code_scheme": "synthetic", "code": "test-1"}`）。不同国家存在相同数字代码时，省略 `adm0` 会返回全部匹配国实体。
- **按名称搜索与消歧**：`name` 支持中/英/本地全称、大小写无关匹配及常见后缀简称（如 `"南山区"` / `"南山"`、`"粤海街道"` / `"粤海"`、`"海珠社区居委会"` / `"海珠"`、`"Nanshan District"` / `"Nanshan"`）。同名或重名时返回**全部匹配候选**（按 `stable_id` 字典序稳定排列），可通过 `adm0`、`adm1`、`adm2`、`adm3`、`adm4`、`adm5` 进一步消歧。
- **空间与层级筛选**：`bbox`（`[min_lon, min_lat, max_lon, max_lat]`）执行 **R-Tree 包围盒相交筛选**（返回包围盒与视口相交的完整多边形，**不对几何做矩形裁剪**），并自动抑制已被更深扩展分片覆盖的 `ADM3`/`ADM4` 父级轮廓；`max_level`（`0..=5`）限制返回的最大行政深度。

### 2.3 多语言回退语义

请求 `lang` 归一化为小写连字符格式（如 `zh_HK` → `zh-hk`），优先精确匹配完整 locale，再回退到基础语言；若词典未加载或未收录对应 `stable_id`，中文请求依次回退内置 `zh → en → local`，其余语言回退内置 `en → local`。`display_names.<level>.language` 始终记录实际生效的语言代码。

---

## 3. HTTP API

服务端（`terrabound-server`）默认监听 `127.0.0.1:8080`：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /health` | 健康检查，返回服务状态、运行模式、`primary_source`、要素数与运行时长 |
| `GET /api/v1/info` | 返回引擎模式、`primary_source`、空间范围、已加载语言、已加载 LOD 档位及 `mmap_stats` 缓存统计 |
| `POST /api/v1/resolve` | 单点坐标解析（始终使用主引擎） |
| `POST /api/v1/batch_resolve` | 批量坐标解析（每次 1～1,000 点，单点错误按项内联返回，不中断整批） |
| `POST /api/v1/convert` | 在 `wgs84`、`cgcs2000`、`gcj02`、`bd09` 之间转换经纬度坐标 |
| `GET /api/v1/boundary` | 按 `stable_id`、`code`、`name`、`adm0..adm5`、`bbox`、`zoom`、`lod`、`max_level` 筛选并流式导出 GeoJSON（或 `?format=compact`） |

### 3.1 主库与多级 LOD（`L0`–`L3`）关系

| 档位 | 文件名 | 适用 `zoom` | 聚合层级与默认容差 | 职责 |
| --- | --- | --- | --- | --- |
| `L0` | `boundaries_l0.fgb` | `zoom < 4` | 国家轮廓（`max_level=0`，容差 `0.05°`） | 全球/洲际地图概览渲染 |
| `L1` | `boundaries_l1.fgb` | `4 <= zoom < 8` | ADM1 省/州轮廓（`max_level=1`，容差 `0.01°`） | 国家级/省级地图渲染 |
| `L2` | `boundaries_l2.fgb` | `8 <= zoom < 12` | 简化全量轮廓（`max_level=None`，容差 `0.001°`；标准 WOF/扩展构建最深至 `adm3`） | 城市/区县中比例尺渲染 |
| `L3` | `boundaries.fgb` | `zoom >= 12` | 原精度全量轮廓（`max_level=None`，容差 `0.0°`；标准 WOF/扩展构建最深至 `adm3`） | **点查询主库** + 高比例尺原精度边界 |

- **原精度主库保证**：`/api/v1/resolve` 与 `/api/v1/batch_resolve` 始终使用主引擎（`primary`）。当仅传入 `--lod-dir <DIR>` 而未显式指定 `--data` / `--release` 时，目录中**必须存在原精度 `boundaries.fgb`**，否则服务端拒绝启动；若确需在仅有简化档位的受限环境中运行，须显式传入 `--allow-degraded-lod`，此时 `GET /api/v1/info` 的 `primary_source` 字段会明确标识实际降级档位（如 `"l2"`），正常情况下为 `"l3"` 或 `"explicit"`。
- **磁盘单文件与内存单实例共用（`boundaries.fgb`）**：`boundaries.fgb` 即为 `0.0°` 无损全层级 `.fgb`，与单独执行 `--output <file.fgb>` 生成的主库完全等价，**无需在磁盘上额外保存第二份主库 `.fgb`**；`MultiLodEngine` 在进程内通过 `Arc` 让 `primary` 与 `levels[L3]` 共用同一个引擎实例（共享同一份 `mmap` 映射与 LRU 缓存），CLI、C/Python SDK 及打包脚本亦可直接指定 `boundaries.fgb`。
- **词典挂载**：`--lod-dir` 可与 `--i18n <DIR>` 组合使用，启动时自动校验 `manifest.json` 摘要并将多语言词典加载至主引擎，词典缺失或校验失败均立即报错退出。

### 3.2 各接口输入参数与返回参数详解

所有 JSON 接口统一封装外层信封：`{"code": <i32>, "message": "<string>", "data": <object?>}`（成功时 `code = 0, message = "success"`）。

#### 1) `GET /health` —— 健康检查

- **输入参数**：无
- **返回参数（`data`）**：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `status` | `string` | 固定为 `"ok"` |
| `mode` | `string` | 引擎模式：`"in_memory"` 或 `"mmap"` |
| `primary_source` | `string` | 主引擎来源：`"explicit"`、`"l3"`，或降级档位 `"l2"` / `"l1"` / `"l0"` |
| `feature_count` | `integer` | 主引擎已加载行政面总数 |
| `uptime_seconds` | `integer` | 进程运行时长（秒） |
| `version` | `string` | 服务端版本号（如 `"1.0.0"`） |

```json
{"code":0,"message":"success","data":{"status":"ok","mode":"mmap","primary_source":"l3","feature_count":47172,"uptime_seconds":128,"version":"1.0.0"}}
```

#### 2) `GET /api/v1/info` —— 数据集与缓存信息

- **输入参数**：无
- **返回参数（`data`）**：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `version` | `string` | 服务端版本号 |
| `mode` | `string` | `"in_memory"` 或 `"mmap"` |
| `crs` | `string \| null` | 主数据集坐标系标识（如 `"EPSG:4326"` 或 `"EPSG:4490"`） |
| `coord_type` | `string` | 主数据集规范坐标类型（如 `"wgs84"`、`"cgcs2000"`） |
| `primary_source` | `string` | 主引擎来源标识 |
| `feature_count` | `integer` | 主引擎行政面数量（仅统计主库，不含扩展分片要素） |
| `bounds` | `number[4] \| null` | 联合外包矩形 `[min_lon, min_lat, max_lon, max_lat]`（主库与已挂载扩展的并集） |
| `loaded_languages` | `string[]` | 已加载多语言词典代码列表（如 `["en","ja","zh"]`） |
| `loaded_lods` | `string[]` | 已挂载 LOD 档位（如 `["l0","l1","l2","l3"]`） |
| `extensions` | `ExtensionLayerInfo[]` | 已挂载的 ADM4–ADM5 扩展分片列表（含 `id`、`path`、`features`、`min_level`、`max_level`、`adm0`、`adm1`、`bounds`、`has_sidecar_index`） |
| `mmap_stats` | `object \| null` | `in_memory` 模式为 `null`；`mmap` 模式返回 `{"features", "geometry_decodes", "cache_entries", "cache_weight_bytes", "cache_budget_bytes"}` |
| `uptime_seconds` | `integer` | 进程运行时长（秒） |

#### 3) `POST /api/v1/resolve` —— 单点坐标逆地理编码

- **请求头**：`Content-Type: application/json`（请求体上限 `256 KiB`）
- **输入参数（JSON Body）**：

| 字段 | 类型 | 必填 / 默认值 | 说明 |
| --- | --- | --- | --- |
| `longitude` | `number` | **必填** | 经度，须为有限浮点数 `[-180.0, 180.0]` |
| `latitude` | `number` | **必填** | 纬度，须为有限浮点数 `[-90.0, 90.0]` |
| `coord_type` | `string` | 可选，默认 `"wgs84"` | 输入坐标系：`"wgs84"`、`"cgcs2000"`、`"gcj02"`、`"bd09"` |
| `allow_snap` | `bool` | 可选，默认 `true` | 近海/岛屿是否吸附；严格判定面内命中请传 `false` |
| `snap_threshold_meters` | `number` | 可选，默认 `50000.0` | 最大吸附距离（米），有效范围 `(0, 100000]` |
| `lang` | `string \| null` | 可选，默认 `null` | 目标语言代码（如 `"zh"`、`"zh-hk"`、`"en"`、`"ja"`、`"fr"`） |

- **返回参数（`data`: `ResolveResult`）**：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `stable_id` | `string \| null` | 命中最深层实体唯一标识（`disputed_area` / `no_match` 时为 `null`） |
| `match_type` | `string` | `"exact"` \| `"nearest_snap"` \| `"disputed_area"` \| `"no_match"` |
| `resolved_level` | `integer \| null` | 命中层级：`0` (`adm0`) .. `5` (`adm5`)；未命中时为 `null` |
| `formatted_address` | `string` | 按目标 `lang` 格式化的完整行政地址 |
| `formatted_address_en` | `string` | 英文完整地址 |
| `adm0` | `AdminUnit` | 国家/地区结构（必存在；未命中/争议区 `adm0.code == "ZZ"`） |
| `adm1` .. `adm5` | `AdminUnit` | 省、市、区县、街镇、村居结构（无对应层级时省略字段） |
| `hierarchy_codes` | `string[]` | 从 `adm0` 到最深层的 `code` 链路；未命中时为 `[]` |
| `display_names` | `object` | 各层级译名及实际生效语种：`{"adm0": {"name": "...", "language": "..."}, ...}` |
| `snap_distance_meters` | `number` | 吸附/参考边界测地线距离（仅 `nearest_snap` / `disputed_area` 返回） |
| `latency_us` | `integer` | 查询执行耗时（微秒） |

```bash
curl -s -X POST http://127.0.0.1:8080/api/v1/resolve \
  -H "Content-Type: application/json" \
  -d '{"longitude":0.5,"latitude":0.5,"allow_snap":false,"lang":"zh"}'
```

完整返回示例：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "stable_id": "sample_district",
    "display_names": {
      "adm0": { "name": "合成国家", "language": "zh" },
      "adm1": { "name": "样本省", "language": "zh" },
      "adm3": { "name": "样本区", "language": "zh" }
    },
    "match_type": "exact",
    "resolved_level": 3,
    "formatted_address": "合成国家 样本省 样本区",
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
}
```

#### 4) `POST /api/v1/batch_resolve` —— 批量坐标解析

- **输入参数（JSON Body）**：`{"points": [ResolveRequest, ...]}`，要求 `1 <= points.length <= 1000`（单次响应预算 `4 MiB`）。
- **返回参数（`data`: `BatchItem[]`）**：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `index` | `integer` | 对应请求 `points` 数组下标（`0`-based） |
| `result` | `ResolveResult` | 该点解析成功时返回，字段同单点 `resolve` |
| `error` | `{"code": i32, "message": string}` | 单点越界/参数错误时内联返回（不中断其余点，整批 HTTP 仍为 `200`） |

```bash
curl -s -X POST http://127.0.0.1:8080/api/v1/batch_resolve \
  -H "Content-Type: application/json" \
  -d '{"points":[{"longitude":0.5,"latitude":0.5,"allow_snap":false},{"longitude":200.0,"latitude":0.0}]}'
# => {"code":0,"message":"success","data":[{"index":0,"result":{...}},{"index":1,"error":{"code":1001,"message":"..."}}]}
```

#### 5) `GET /api/v1/boundary` —— 行政边界检索与流式导出

- **输入参数（Query String，共 17 个支持参数；传未知参数返回 `1001`）**：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `stable_id` | `string` | 精确行政区划唯一标识（$O(1)$ 命中） |
| `adm0` | `string` | 国家/地区 `adm0.code`（如 `CN`、`FR`、`US`） |
| `code_scheme` | `string` | 代码体系标识（如 `gb2260`、`wof`、`synthetic`） |
| `code` | `string` | 行政编码 |
| `name` | `string` | 中/英/本地名或常见后缀简称（大小写无关） |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `string` | 上级/本级名称或代码消歧条件 |
| `bbox` | `string` | 视口包围盒 `min_lon,min_lat,max_lon,max_lat`（逗号分隔 4 个有限值，`min_lon <= max_lon`） |
| `coord_type` | `string` | `bbox` 筛选条件的输入坐标系：`"wgs84"`（默认）、`"gcj02"` 或 `"bd09"` |
| `output_coord_type` | `string` | 输出几何的目标坐标系：`"wgs84"`（默认）、`"cgcs2000"`、`"gcj02"` 或 `"bd09"` |
| `zoom` | `number` | 地图缩放级别映射（`<4`→`L0`、`4..8`→`L1`、`8..12`→`L2`、`>=12`→`L3` + 扩展；挂载 `ADM5` 扩展时 `12..15` 自动限制 `max_level=4`，`>=15` 解锁 `ADM5`） |
| `lod` | `integer` | 显式指定 LOD 档位 `0..=3`（优先于 `zoom`） |
| `max_level` | `integer` | 最大行政深度限制：`0..=5` |
| `format` | `string` | 输出格式：`"geojson"`（默认）或 `"compact"` |

- **响应头**：包含 `Content-Type`（`application/geo+json` 或 `application/json`）、`Content-Disposition` 与 `X-TerraBound-Feature-Count: <N>`。
- **返回参数**：
  - `format=geojson`（默认）：流式返回 RFC 7946 `FeatureCollection`：`{"type": "FeatureCollection", "numberReturned": <N>, "features": [...]}`；每个 `Feature` 含 `id` (`stable_id`)、`bbox` (`[f64; 4]`)、`geometry` 与要素 `properties` 字段（`schema_version`, `id`, `stable_id`, `source_id`, `code`, `name`, `name_en`, `level`, `formatted_address`, `formatted_address_en`, `adm0`, `adm1`, `adm2`, `adm3`, `adm4`, 可选 `adm5`, `centroid`）。
  - `format=compact`：返回 `{"code": 0, "message": "success", "data": {"count": <N>, "items": [{"stable_id", "code", "code_scheme", "level", "name": {"zh", "en", "local"?}, "bbox": [f64; 4]}, ...]}}`（零几何解码，适合仅获取列表与范围）。

```bash
# 精确边界回查
curl -s -D - "http://127.0.0.1:8080/api/v1/boundary?stable_id=sample_district"

# 视口包围盒筛选 + 轻量 compact 元数据
curl -s "http://127.0.0.1:8080/api/v1/boundary?bbox=-0.5,-0.5,1.5,1.5&zoom=10&format=compact"
# => {"code":0,"message":"success","data":{"count":1,"items":[{"stable_id":"sample_district","code":"XX-01-01","code_scheme":"synthetic","level":3,"name":{"zh":"样本区","en":"Sample District","local":"Sample District"},"bbox":[0.0,0.0,1.0,1.0]}]}}
```

#### 6) `POST /api/v1/convert` —— 坐标系转换

- **请求头**：`Content-Type: application/json`（请求体上限 `256 KiB`）
- **输入参数（JSON Body）**：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `longitude` | `number` | **必填** | 经度，有限浮点数 `[-180.0, 180.0]` |
| `latitude` | `number` | **必填** | 纬度，有限浮点数 `[-90.0, 90.0]` |
| `from` | `string` | **必填** | 源坐标系：`"wgs84"`、`"cgcs2000"`、`"gcj02"` 或 `"bd09"` |
| `to` | `string` | **必填** | 目标坐标系：`"wgs84"`、`"cgcs2000"`、`"gcj02"` 或 `"bd09"` |

- **返回参数（`data`）**：`{"longitude": <f64>, "latitude": <f64>, "coord_type": "<to>", "epsg": <4326 | 4490 | null>}`（`wgs84` 返回 `4326`，`cgcs2000` 返回 `4490`，`gcj02`/`bd09` 返回 `null`）。

### 3.3 响应格式、流消费注意事项与错误码

JSON 接口统一返回 `{"code": <i32>, "message": "<string>", "data": <object?>}`；`GET /api/v1/boundary` 默认以 `application/geo+json` 分块流式输出标准 GeoJSON `FeatureCollection`，可通过**响应头** `X-TerraBound-Feature-Count` 与响应体 `numberReturned` 核对要素总数。

- **查询成本与大结果消费建议**：
  - 按成本从低到高：`stable_id` / `code` 精确查询（单要素解码） < `bbox` + `zoom`（仅扫描视口候选并路由对应简化档位） < 空过滤条件（全库流式导出，仅适合离线导出或极小数据集）。先探测要素列表时可使用 `?format=compact`（仅输出属性与 `bbox`，零几何解码）。
  - **流中断处理**：当底层 I/O 异常或客户端超时断开时，HTTP chunked 流会提前终止且不会补齐结尾 `]}`；客户端必须完整解析 JSON 并校验 `features.length === numberReturned`。
  - **跨 `±180°` 日期变更线视口**：`bbox` 要求 `min_lon <= max_lon`；当视口跨越日期变更线（西界经度 `west > east` 东界经度）时，客户端应拆分为 `bbox=west,min_lat,180,max_lat` 与 `bbox=-180,min_lat,east,max_lat` 两次请求，并按 `feature.id`（即 `stable_id`）去重合并。

| 错误码 | 含义 | HTTP 状态 |
| --- | --- | --- |
| `0` | 成功 | `200` |
| `1001` | 参数、查询条件或 JSON 格式错误 | `400` / `415` / `422` |
| `1002` | 请求体超过 256 KiB 上限 | `413` |
| `1003` | 并发准入、计算槽位、响应缓冲或流槽位已满（零排队快速失败，客户端应退避重试） | `503` |
| `1004` | 单次点查询/批量查询响应超过 4 MiB 预算 | `413` |
| `1500` | 内部处理错误 | `500` |

---

## 4. C ABI（`terrabound.h`）

头文件：[`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)

1. **版本握手**：调用任何函数前检查 `tb_abi_version() == TB_ABI_VERSION`（当前为 `1`）。
2. **打开引擎与挂载运行期扩展**：
   - `tb_engine_open_in_memory(path)`：全内存加载 GeoJSON / `.fgb`。
   - `tb_engine_open_mmap(path)`：内存映射按需加载已校验的 `.fgb`（推荐用于大数据集）。
   - `tb_engine_open_in_memory_release(manifest)` / `tb_engine_open_mmap_release(manifest)`：校验 `release.json` 完整性、加载随包词典并自动挂载 `"extensions"` 声明的分片。
   - `tb_engine_attach_extension(engine, path)` / `tb_engine_attach_extension_dir(engine, dir)` / `tb_engine_load_i18n_dir(engine, dir)`：在并发查询前动态挂载 ADM4–ADM5 扩展切片与多路 `i18n` 目录。
3. **坐标查询（`tb_resolve_json`）**：采用长度协商机制——首次传 `output = NULL, capacity = 0` 获取 `required`（含结尾 `\0`），分配缓冲后再次调用；返回 `1` 表示缓冲不足，返回 `0` 表示成功，返回负值表示参数/坐标/序列化错误。
4. **边界查询（`tb_boundary_json`）**：支持 `BoundaryQuery` 全部筛选字段（`stable_id`、`adm0`、`code_scheme`、`code`、`name`、`adm1..adm5`、`bbox`、`max_level`、`coord_type`、`output_coord_type`）。单次同步返回所选区域的完整原精度 GeoJSON（由 SDK 分配完整连续内存），使用完毕后必须调用 `tb_json_free` 释放。**低内存设备注意**：避免传入 `NULL`/`{}` 导出全库，应按 `stable_id`、`code` 或小范围 `bbox` 缩小查询范围，并通过 `tb_engine_set_cache_budget_bytes` 约束主库与扩展分片共享的 `mmap` 几何缓存预算。
5. **并发与生命周期**：同一 `tb_engine_t*` 支持多线程并发只读查询（各线程使用独立的输出缓冲与结果槽位）；全部查询结束后调用 `tb_engine_close` 释放。

---

## 5. 发布包、平滑更新回退与生产运维

### 5.1 不可变发布包（`release.json`）与数据版本追踪

`tools/build/release.py pack` 将引擎二进制、`.fgb` 数据集、可选 `--extension` 扩展分片（及 `.tbidx` 打包至 `data/extensions/` 并写入 `"extensions"`）、可选 `i18n` 语言包及 `provenance.json`（记录每个上游数据源的 `id`、`version`、`acquired_from`、`sha256`、`crs`、`coverage` 与许可材料）打包为只读目录，并计算覆盖全部文件摘要的唯一 `release_id`。运行时 `open_release` 会逐项校验目标平台、版本号与 SHA-256，任一文件被篡改或架构错配均拒绝启动。

### 5.2 数据更新与异常回退流程

`MmapEngine` 运行期间要求底层 `.fgb` 文件保持绝对不可变（Windows 下亦以只读共享模式锁定文件，禁止原地覆盖写入）：
1. **构建并离线校验新包**：输出至全新版本目录（如 `/srv/terrabound/releases/20261125-v2`），执行 `python tools/build/release.py verify .../release.json` 与抽样点查询验收。
2. **蓝绿切换**：启动指向新 `release.json` 的新实例并通过 `/health` 与 `/api/v1/info`（核对 `feature_count`、`primary_source`、`loaded_languages`）后，在反向代理或符号链接层切换流量，旧实例收到 `SIGINT`/`SIGTERM` 后优雅排空活跃请求退出。
3. **快速回退**：若新数据包发现覆盖或业务异常，直接将启动参数/符号链接指回上一个已校验的旧发布目录重启即可秒级恢复，旧目录文件在确认无回退需求前予以保留。

### 5.3 服务资源预算与公网接入要求

单实例默认资源护栏（定义于 `crates/terrabound-server/src/main.rs`）：
- 活跃并发 HTTP 请求上限 `16`（`/health` 豁免准入限制，始终可探活）；
- 同步计算工作槽位 `2`（零等待队列，满载立即返回 HTTP `503` / `code: 1003`）；
- JSON 响应缓冲槽位 `8 × 4 MiB`，请求体上限 `256 KiB`（超限返回 `413` / `code: 1002` 或 `1004`）；
- 边界流并发槽位 `2`（每路最多排入 `2 × 64 KiB` 分块背压缓冲）。

**生产部署建议**：
- 监控 `/health`、`/api/v1/info` 中的 `mmap_stats`（`geometry_decodes`、`cache_entries`、`cache_weight_bytes`）及 HTTP `503` 比例；若高并发下频繁出现 `503 (code: 1003)`，应按目标机器 CPU 核数横向扩展多实例（共享只读 `mmap` 文件页缓存）。
- `terrabound-server` 定位为内网/边车微服务，不内置 TLS、身份鉴权或按 IP 限流；面向公网暴露时，**必须**在前置网关（Nginx / Envoy / 云负载均衡）配置 HTTPS/TLS 终止、鉴权访问控制、连接超时与请求速率限制，并使用目标真实数据集在目标硬件上实测峰值 RSS 与并发吞吐后再上线。

---

## 6. CLI 与服务端启动参数速查

### 6.1 `terrabound-server` 启动参数

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `-d, --data <PATH>` | `data/sample/sample.geojson` | 主库数据集路径（`.fgb` 或 `.geojson`） |
| `--release <MANIFEST>` | 无 | 加载不可变 `release.json` 发布包（覆盖 `--data` 并自动校验加载随包词典） |
| `--lod-dir <DIR>` | 无 | 挂载 `boundaries_l0.fgb`..`boundaries.fgb` 多级目录；未显式传 `--data`/`--release` 或 `--allow-degraded-lod` 时强制要求存在 `boundaries.fgb` |
| `--allow-degraded-lod` | `false` | 当 `--lod-dir` 缺少 `boundaries.fgb` 时，显式允许点查询降级使用 `l2`/`l1`/`l0` |
| `--mode <in-memory\|mmap>` | `in-memory` | 引擎运行模式（`mmap` 模式须传入已编译的 `.fgb`） |
| `--cache-mb <MiB>` | `64` | 主库与扩展分片共享的 LRU 几何缓存预算（MiB；设为 `0` 禁用缓存） |
| `--i18n <DIR>` | 无 | 挂载包含 `manifest.json` 与 `<lang>.json` 的外部多语言包目录（可重复多次，事务式叠加合并） |
| `--extension <PATH>` | 无 | 挂载只读 ADM4–ADM5 扩展 `.fgb` 分片（自动加载旁路 `.tbidx`；可重复多次，后挂载优先） |
| `--extension-dir <DIR>` | 无 | 发现并挂载目录 `<DIR>` 内全部分片 `.fgb`（存在 `extensions.json` 时按其顺序与校验加载） |
| `--cors` | `false` | 为浏览器前端地图开启宽松 CORS 响应头 |
| `-H, --host <ADDR>` | `127.0.0.1` | 监听网卡地址 |
| `-p, --port <PORT>` | `8080` | 监听 TCP 端口 |

### 6.2 `terrabound-cli` 子命令与参数

所有子命令共享数据源参数：`-d/--data <PATH>`、`--release <MANIFEST>`、`--mode <in-memory|mmap>`、`--cache-mb <MiB>`、可重复 `--i18n <DIR>`、可重复 `--extension <PATH>`、`--extension-dir <DIR>`。

| 子命令 | 专属参数说明 |
| --- | --- |
| `resolve` | `--lon <F64>`（必填）、`--lat <F64>`（必填）、`--coord <wgs84\|cgcs2000\|gcj02\|bd09>`（默认 `wgs84`）、`--snap <true\|false>`（默认 `true`）、`--snap-threshold <METERS>`（默认 `50000`）、`--lang <LOCALE>`、`--json` |
| `boundary` | `--stable-id <ID>`、`--adm0 <ISO2>`、`--code-scheme <SCHEME>`、`--code <CODE>`、`--name <NAME>`、`--adm1`..`--adm5 <STR>`、`--bbox <MIN_LON,MIN_LAT,MAX_LON,MAX_LAT>`、`--max-level <0..5>`、`--coord <wgs84\|cgcs2000\|gcj02\|bd09>`（默认 `wgs84`）、`--output-coord <wgs84\|cgcs2000\|gcj02\|bd09>`（默认 `wgs84`）、`--geojson`、`--geom-only`、`-o/--output <PATH>` |
| `convert` | `--lon <F64>`（必填）、`--lat <F64>`（必填）、`--from <wgs84\|cgcs2000\|gcj02\|bd09>`（必填）、`--to <wgs84\|cgcs2000\|gcj02\|bd09>`（必填）、`--json`（无需传数据集参数） |
| `info` | 输出数据源路径、运行模式、多边形数量、已挂载扩展分片及要素数量汇总、已加载语言、外包矩形与加载耗时 |
| `bench` | `-i/--iterations <N>`（默认 `5000`，须为正整数）；输出吞吐 QPS 及 Avg/P50/P90/P99 延迟 |
