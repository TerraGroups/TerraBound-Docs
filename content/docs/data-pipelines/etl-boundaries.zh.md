---
title: "边界采集与拓扑缝合（ETL）"
description: "WOF 断点续传下载、宽松源多边形补洞、天地图中国省市县权威替换、自定义 adm4 街镇导入与争议区处理。"
weight: 20
---

本目录包含下载 Who's On First (WOF) 边界数据、回填缺失多边形、构建行政上下级层级树，以及将自有普通 GIS GeoJSON 转换或与 WOF 缝合为标准 TerraBound Schema 1 GeoJSON（`EPSG:4326`）的全部脚本。

后续编译 `.fgb`、独立几何审计与多语言词典构建请参见 [FGB 编译、拓扑审计与发布打包](../../engine/fgb-compiler-and-audit/) 与 [多语言词典构建（i18n）](../i18n-dictionaries/)。

---

## 1. 各脚本功能与完整命令行参数

使用前请安装依赖：

```bash
pip install -r etl/requirements.txt
```

### 1.1 `downloader.py` —— WOF 多线程断点续传下载器

从 WOF 官方镜像按国家（`whosonfirst-data-admin-<iso>-latest.db.bz2`）或全球包（`whosonfirst-data-admin-latest.db.bz2`）执行 HTTP `Range` 分块并行下载，绑定远端 `ETag`/`Last-Modified` 版本并在 `.chunks.json` 中记录每块 SHA-256 以支持安全断点续传，支持原子解压 `.bz2`。配置于 `compliance.mandatory_excluded_countries` 中的国家会自动跳过并输出合规提示。

```bash
# 仅打印下载任务计划（不发起实际下载）
python etl/downloader.py --countries FR DE JP --dry-run

# 下载并自动解压指定国家（支持空格分隔或逗号分隔）
python etl/downloader.py --countries FR DE JP --extract

# 批量下载 etl/config.json 中 target_countries 配置的全部国家
python etl/downloader.py --batch --extract
```

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL JSON 配置文件路径 |
| `--country <ISO2>` | 无 | 下载单个 ISO 3166-1 alpha-2 国家包（如 `FR`、`JP`、`US`） |
| `--countries <ISO2 ...>` | 无 | 空格分隔或逗号分隔的多个 ISO2 国家代码（如 `--countries FR DE JP` 或 `--countries FR,DE,JP`） |
| `--batch` | `false` | 下载配置文件 `download.target_countries` 列表中的全部国家 |
| `--global` | `false` | 下载全球完整行政区划 SQLite 压缩包（约 `8.6 GB`） |
| `--workers <1..64>` | `16` | HTTP `Range` 分块并发下载线程数 |
| `--chunk-size <1..64>` | `4` | 并行下载单块大小（MiB） |
| `--output-dir <DIR>` | `download.output_dir`（`data/wof_raw`） | `.db.bz2` 与解压后 `.db` 的保存目录 |
| `--mirror <URL>` | `mirrors.default` | 覆盖默认 WOF SQLite 镜像根地址 |
| `--force` | `false` | 强制重新下载与解压已存在的目标文件 |
| `--extract` | `download.auto_extract_bz2` | 下载完成后自动将 `.db.bz2` 原子解压为 `.db` |
| `--dry-run` | `false` | 仅打印解析后的 URL 与目标路径，不发起网络下载 |

---

### 1.2 `hierarchy_manager.py` —— 自定义图层行政层级构建器

读取配置中启用的 `custom_overlays`，按 `code_prefix`（代码前缀）、`parent_field`（显式父代码字段）或 `spatial_join`（代表点/最大重叠面积空间关联）生成经过校验的省/市/区县层级树 JSON。**注**：单独运行此脚本为可选步骤——若磁盘不存在 `hierarchy_output`，`stitcher.py` 会在内存中自动动态构建层级树。

```bash
python etl/hierarchy_manager.py --config path/to/config.json --root path/to/data_root
```

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL JSON 配置文件路径 |
| `--root <DIR>` | 仓库根目录 | 解析配置中相对路径（`layers.*` 与 `hierarchy_output`）的基准目录 |
| `--overlay-id <ID>` | 全部已启用项 | 仅构建 `custom_overlays[].id` 等于 `<ID>` 的指定数据源 |
| `--allow-partial-layers` | `false` | 当配置的多个图层文件部分缺失时，打印具体缺失影响告警后强制使用已有图层继续构建 |

---

### 1.3 `backfill_boundaries.py` —— WOF 缺失多边形补充回填工具

面向全球 WOF 构建的可选增强脚本：针对 WOF 中仅有中心点（Point）而缺多边形的区县/省州记录，以及缺失国家级边界的地区（`KO`/`XK`），按 ① 本地宽松 GeoJSON 目录 → ② Natural Earth 10m Admin-0/Admin-1（`CC0`）→ ③ 经 `boundaryLicense` 过滤的 geoBoundaries `gbOpen` → ④ 可选 OSM Overpass（`ODbL`，默认关闭）的顺序补全；每个阶段只处理前序阶段尚未填补的 `wof_id`。全部多边形通过 `check_geometry` 校验后写入 `supplemental_boundaries.json` 供 `stitcher.py` 消费，每条记录带 `source` 与 `license` 字段。

> **ODbL v1.0 授权传染说明与无传染替代方案**：
> - 国家级补洞（`by_country`：`KO`/`XK`）来自 **Natural Earth 10m（`CC0`）**。`BQ`、`SJ` 在 Natural Earth 10m 中并入荷兰/挪威，不存在独立 Admin-0，脚本不会为其产出多边形。
> - 区县/省州级补洞（`by_wof_id`）默认仅来自宽松源。2026-11-27 对全量缺口清单（472 条，排除 `TW`/`HK` 后 235 条）实测：本地精选图层补全 153 条（HDX COD-AB `CC BY-IGO`、US Census TIGER 公有领域、Géorep / IGN Licence Ouverte、法属波利尼西亚 `CC-BY`），geoBoundaries 44 条，Natural Earth Admin-1 4 条，合计 201 条。适用范围内仍未补全的 34 条没有宽松数据源（如 `LS` 选区、1995 年前的 `AM` 旧区、`TT` ward、`TK` 环礁，以及 WOF 国家标注错误的记录），由 `stitcher.py --fallback-missing-counties` 以 WOF 原生上级多边形覆盖。各数据源记录数、许可证、署名文本与完整清单见 [`data/PROVENANCE.zh.md`](../provenance-license/)。
> - 仅当显式开启 `--enable-osm`（或 `compliance.source_switches.osm=true`）时才会写入 `osm:*`（`ODbL v1.0`）记录；将其编入对外分发的 `.fgb` 会使该数据包构成 ODbL **衍生数据库**（MIT 引擎/SDK 与宿主代码不受传染）。**OSM 关闭时脚本会自动剔除 `--output` 中已有的 `osm:*`/`ODbL` 条目**，否则这些条目会占住 `wof_id` 阻止宽松源补全，又会被 `stitcher.py` 丢弃。切勿在商业产品中使用禁止商用的 GADM（`gadm.org`）。

```bash
# 拉取 config.json 中声明的宽松精选图层（HDX COD-AB、TIGER、Géorep、IGN 等）
python etl/fetch_permissive_boundaries.py

# 默认无传染模式运行（本地精选图层 + Natural Earth 10m CC0 + 经许可证过滤的 geoBoundaries gbOpen；默认关闭 OSM）
python etl/backfill_boundaries.py \
  --gaps data/wof_raw/wof_boundary_gaps.json \
  --local-backfill-dir data/wof_raw/permissive_boundaries \
  --output data/wof_raw/supplemental_boundaries.json

# 可选：从 WOF 归档重新提取纯点位缺口清单，并清理已有输出中的历史 OSM/ODbL 记录
python etl/backfill_boundaries.py \
  --extract-gaps-from data/wof_raw/whosonfirst-data-admin-latest.tar \
  --gaps data/wof_raw/wof_boundary_gaps.json \
  --purge-osm \
  --output data/wof_raw/supplemental_boundaries.json
```

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL 配置文件路径（`compliance.source_switches.osm` 默认为 `false`） |
| `--gaps <PATH>` | `data/wof_raw/wof_boundary_gaps.json` | 输入缺口清单 JSON（含 `point_records`：`wof_id`、`wd_id`、`placetype`、`iso_country`、`name`、`coords`） |
| `--extract-gaps-from <PATH>` | 无 | 扫描 WOF `.db` 或 `.tar*` 归档包自动提取/刷新 `--gaps` 清单 |
| `--local-backfill-dir <DIR>` | 无 | 宽松 `<ISO2>_*.geojson` 目录，通常为 `fetch_permissive_boundaries.py` 的输出。目录中的 `sources.json` 清单提供每个文件的 `source`、`license` 与 `placetypes`；清单许可证未通过闸门的文件会被跳过，无清单条目的文件标记为 `local_verified_permissive` |
| `--output <PATH>` | `data/wof_raw/supplemental_boundaries.json` | 输出补充多边形文件（含 `by_wof_id` 与 `by_country`），`stitcher.py` 会自动读取 |
| `--enable-geoboundaries` / `--disable-geoboundaries` | `true`（取自配置） | 开关 geoBoundaries `gbOpen` 补全（自动核验 `boundaryLicense`，严格拒绝 `ODbL`/`CC BY-SA`/非商用图层） |
| `--enable-natural-earth` / `--disable-natural-earth` | `true`（取自配置） | 开关 Natural Earth 10m Admin-0（`KO`/`XK`）与 Admin-1（`region` 缺口）`CC0` 补全 |
| `--enable-osm` / `--disable-osm` | `false`（取自配置） | 开关可选的 `ODbL-1.0` OpenStreetMap Overpass 补全 |
| `--purge-osm` | `false` | 保存前剔除已有 `--output` 中的 `osm:*` / `ODbL` 条目（OSM 关闭时自动执行；OSM 开启时用于强制重新拉取） |
| `--rebuild` | `false` | 忽略已有 `--output`，按当前启用的数据源全部重建（新增或调整数据源后使用） |
| `--cache-dir <DIR>` | `data/wof_raw/.backfill_cache` | Natural Earth / geoBoundaries 下载响应的磁盘缓存；删除该目录即可刷新上游数据 |
| `--no-cache` | `false` | 始终重新下载，不使用 `--cache-dir` |
| `--batch-size <N>` | `30` | 开启 `--enable-osm` 时单次 Overpass 请求批量查询的 Wikidata QID 数量 |

所有数据源都受以下匹配守卫约束：

- 同一多边形不会分给两条记录。
- 多边形大部分落在另一个 Natural Earth 国家内时拒绝匹配；被并入宗主国的领地（如法国的 `GP`）视为同一国家。
- WOF 国家为空的记录按 Natural Earth Admin-0 推断国家；若本国精选文件在约 11 km 内有同名多边形，以该文件为准。
- 国家为推断值的记录必须有 Wikidata、ISO 或名称匹配。
- 单纯的最近多边形匹配仅允许用于本国精选文件。

#### `fetch_permissive_boundaries.py` —— 为 `--local-backfill-dir` 拉取宽松精选图层

脚本下载 `etl/config.json` 中 `compliance.permissive_backfill.local_sources[]` 声明的数据源，写入 `data/wof_raw/permissive_boundaries/<ISO2>_<id>.geojson`（属性为 `name`、`names`、`country_code`），并生成 `sources.json` 清单，记录许可证、署名、URL 与获取时间。

声明的 `license` 未通过宽松闸门的数据源，会在下载前直接拒绝。读取 Shapefile 无需 GDAL（`shapefile_lite.py`：支持地理坐标、Web Mercator 与横轴墨卡托/UTM `.prj`）。

```bash
python etl/fetch_permissive_boundaries.py --list                       # 列出已配置的数据源
python etl/fetch_permissive_boundaries.py                              # 拉取全部已启用数据源
python etl/fetch_permissive_boundaries.py --only hdx_cod_ab_kir_adm2   # 重新拉取单个数据源
```

| 配置键 | 说明 |
| --- | --- |
| `id`、`iso2`、`license`、`attribution` | 必填；`license` 必须通过宽松白名单 |
| `provider` | `hdx_cod_ab`（`dataset`、`format`、用于在 zip 中选取成员的 `layer` 正则）、`arcgis_query`（`url`，可选 `where` / `params`）、`geojson_url`（`url`）或 `zip_url`（`url`、`layer`） |
| `name_fields` | 依次尝试作为要素名称的属性字段 |
| `exclude_name_regex` | 丢弃名称匹配的要素（如 TIGER 的 "County subdivision not defined" 水域多边形） |
| `dissolve_by` / `dissolve_name` | 按某属性合并要素，或全部合并为一个指定名称的要素 |
| `extra_dissolves` | `{新名称: [成员名称]}`：额外输出这些要素的合并结果（如由三个议会区合成 `Tarawa`） |
| `placetypes` | 该图层可补全的 WOF placetype（默认 `["region", "county"]`） |
| `enabled` | 设为 `false` 时跳过该数据源 |

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--config <PATH>` | `etl/config.json` | ETL 配置文件 |
| `--output <DIR>` | `data/wof_raw/permissive_boundaries` | 输出目录（传给 `backfill_boundaries.py --local-backfill-dir`） |
| `--only <ID ...>` | 全部 | 仅处理指定数据源 id；清单中其它条目保留 |
| `--list` | — | 列出已配置数据源后退出 |

---

### 1.4 `stitcher.py` —— Schema 1 转换与政策掩膜缝合器

将自定义 GIS GeoJSON 图层及/或解压后的 WOF `.db`/`.tar*` 源数据转换并校验为标准 Schema 1 GeoJSON（`EPSG:4326`），采用临时文件 + `fsync` + 原子替换写入，任何失败均不会损坏已有输出；检出非法几何时会明确报出对应实体的 `stable_id` 与 `source_id`。

```bash
# 模式 1：仅转换自有普通 GeoJSON -> Schema 1（无需 --wof-source，无需 --policy-mask）
python etl/stitcher.py \
  --config my-import/overlay_config.json \
  --root my-import \
  --output target/custom_schema1.geojson

# 模式 2：纯 WOF 数据 -> Schema 1（配置中 mandatory_excluded_countries=[] 时无需 --policy-mask）
python etl/stitcher.py \
  --config wof_only_config.json \
  --wof-source data/wof_raw/whosonfirst-data-admin-fr-latest.db \
  --output target/fr_schema1.geojson

# 模式 3：全球 WOF 底图 + 本地合规权威图层 + 政策掩膜裁剪与容错修复
python etl/stitcher.py \
  --config path/to/enabled_config.json \
  --wof-source data/wof_raw/whosonfirst-data-admin-latest.tar \
  --policy-mask path/to/reviewed-wgs84-mask.geojson \
  --clip-policy-overlap \
  --repair-wof \
  --fallback-missing-counties \
  --output data/stitched_global_l2.geojson
```

| 参数 | 必填 | 默认值 | 功能说明 |
| --- | --- | --- | --- |
| `--config <PATH>` | 否 | `etl/config.json` | ETL JSON 配置文件路径 |
| `--root <DIR>` | 否 | 仓库根目录 | 解析 `custom_overlays` 图层路径与默认输出路径的基准目录 |
| `--wof-source <PATH>` | 已启用 `custom_overlays` 时可选 | 无 | 已解压的 WOF `.db` SQLite 文件，或 `.tar`/`.tar.bz2`/`.tar.gz`/`.tgz` 归档包 |
| `--output <PATH>` | 否 | `stitcher.output_geojson_path` | 输出的 Schema 1 GeoJSON 文件路径 |
| `--policy-mask <PATH\|auto>` | `mandatory_excluded_countries` 非空时必填 | 无 | 传入 `auto` 自动合并已启用 `custom_overlays` 的外轮廓作为掩膜，或传入经审查的 WGS-84/CGCS2000 覆盖掩膜 GeoJSON |
| `--clip-policy-overlap` | 否 | `false` | 对与 `--policy-mask` 重叠的海外 WOF 多边形执行布尔差集裁剪（`geom.difference(mask)`），不传则在发现正面积重叠时报错中止 |
| `--min-clipped-ratio <0.0..1.0>` | 否 | `0.0` | 配合 `--clip-policy-overlap` 使用：对被掩膜切割的多边形/子块，若剩余面积占原面积比例低于该阈值（如 `0.05` 即 `<5%`）则剔除（未触碰掩膜的真实离岛完整保留） |
| `--min-sliver-area <DEG2>` | 否 | `0.0` | 配合 `--clip-policy-overlap` 使用：剔除因边界交错切割新产生的面积小于 `<DEG2>` 平方度（如 `1e-5`）的微米/米级碎屑子面（不影响未触碰掩膜的真实小岛） |
| `--allow-partial-layers` | 否 | `false` | 当 `custom_overlays` 配置的部分图层文件未下载/缺失时，默认报错提示补全并列出影响；传此参数可打印影响告警并强制降级构建 |
| `--repair-wof` | 否 | `false` | 对原始 WOF 归档中的未闭合环、跨 `±180°` 经线多边形与轻微自交执行自动清理/切分修复（无法修复的记录予以跳过） |
| `--supplemental-boundaries <PATH>` | 否 | `data/wof_raw/supplemental_boundaries.json`（若存在） | 指定 `backfill_boundaries.py` 生成的补充多边形 JSON 路径 |
| `--enable-osm` / `--disable-osm` | 否 | `compliance.source_switches.osm`（`false`） | 允许或过滤 `--supplemental-boundaries` 中的 `ODbL-1.0` `osm:*` 记录（Natural Earth 与 geoBoundaries 等宽松记录始终保留） |
| `--fallback-missing-counties` | 否 | `false` | 处理 WOF `.tar*` 时，对无 `county` 多边形的国家按 `macrocounty → region → country` 顺序降级输出上级行政面。对 `--supplemental-boundaries` 涉及的国家（常常只有部分区县被补全），会逐级输出“更细层级未覆盖的剩余部分”（剔除细碎条带），确保部分补全不会造成空洞 |
| `--quantize <DECIMALS>` | 否 | 已禁用 | 当前禁用（传入会抛 `ValueError`），默认无损保留原始双精度浮点坐标 |

---

## 2. 配置文件字段说明（`etl/config.json`）

### 2.1 `compliance`
- `mandatory_excluded_countries`（`string[]`）：需从 WOF 中剔除几何边界的国家/地区代码（如 `["CN", "TW", "HK", "MO"]`）。传入 `--wof-source` 时，这些国家的 WOF 属性仍会被提取至 `WofEnrichmentIndex`（依次按 **① 代码精确匹配 → ② 层级 + 归一化名称匹配 → ③ 空间代表点/最大重叠面积** 关联），用于为 `custom_overlays` 补充多语言名称与 `wd:id`/`gn:id` 外部编号。

### 2.2 `custom_overlays[]`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `id` | `string` | 是 | 数据源唯一标识（如 `"china_tianditu"`、`"sg_ura"`） |
| `enabled` | `bool` | 否 | 是否启用（默认 `true`；仓库默认配置中示例项设为 `false`，保证干净检出不依赖未分发的本地文件） |
| `country_code` | `string` | 是 | 2 位大写 ISO 3166-1 alpha-2 国家代码 |
| `country_name` | `object` | 否 | 国家中英文名称 `{"zh": "...", "en": "..."}` |
| `code_scheme` | `string` | 否 | `adm1`–`adm3` 行政代码体系标识（默认 `"local"`） |
| `township_code_scheme` | `string` | 否 | `adm4`（乡镇/街道）代码体系标识（当 `code_scheme == "gb2260"` 时默认 `"gb10114"`，否则同 `code_scheme`） |
| `source_prefix` / `stable_id_prefix` | `string` | 否 | 生成 `source_id`（`"<source_prefix>:<code>"`）与 `stable_id`（`"<stable_id_prefix><code>"`）的前缀 |
| `adapter` | `string` | 否 | 适配器名称；省略时自动按 `country_code` 匹配对应国别适配器（如 `CN` 自动匹配 `china_gb2260`，未定义专属适配器的国家使用通用 `"default"`） |
| `layers.province` / `city` / `district` / `township` | `string` | 至少填一项 | 相对 `--root` 的各级 WGS-84/CGCS2000 GeoJSON 文件路径（支持仅配置省、仅市、仅县或全套；`township` 亦支持别名 `subdistrict` / `adm4`） |
| `allow_partial_layers` / `strict_layers` | `bool` | 否 | 配置的多图层部分缺失时默认报错提示补全；设 `"allow_partial_layers": true`（或命令行 `--allow-partial-layers`）可打印影响告警后强制继续 |
| `fields.code` / `fields.name` | `string` | 是 | GeoJSON `properties` 中表示行政代码与主名称的字段名 |
| `fields.name_lang` | `string` | 否 | `fields.name` 所属语言（`"zh"` / `"en"` / `"local"`，默认 `"local"`） |
| `fields.name_zh` / `name_en` / `name_local` | `string` | 否 | 可选，显式指定中/英/本地名所在属性字段 |
| `fields.province_code` / `city_code` / `district_code` | `string` | 否 | 父级代码属性字段名（`parent_field` 模式或缺失父图层文件时用于自动合成上级节点） |
| `fields.province_name` / `city_name` / `district_name` | `string` | 否 | 可选内联父级名称字段（如 GADM `NAME_1`/`NAME_2`、HDX `ADM1_EN`、日本国土数值情报 `N03_001` 等，缺独立父图层文件时自动合成上级政区） |
| `hierarchy_strategy` | `object` | 否 | 支持 `{"type": "code_prefix", "province_prefix_len": 2, "city_prefix_len": 4, "district_prefix_len": 6, "code_length": 6, "pad_char": "0"}`、`{"type": "parent_field"}` 或 `{"type": "spatial_join"}` |
| `hierarchy_output` | `string` | 否 | 可选的层级树缓存 JSON 输出路径 |

### 2.3 多国通用缺层处理与独立国别适配器架构（`etl/adapters/`）

#### （1）全球任意国家/地区统一的数据不全提示与强制继续机制
无论是中国还是日本、法国、美国等任何国家/地区，当 `custom_overlays` 中配置的多个图层文件存在部分缺失时，通用 ETL 均按统一策略处理：
1. **默认拦截并提示补全与影响**：`stitcher.py` / `hierarchy_manager.py` 默认拒绝静默残缺构建，明确列出缺失文件路径、缺失对 `adm1`–`adm4` 解析深度的具体影响，以及强制继续方式。
2. **`--allow-partial-layers` 强制继续并输出告警**：显式传入 `--allow-partial-layers`（或在配置中设 `"allow_partial_layers": true`）时，脚本在终端打印完整影响告警，并按**三级通用父级恢复链**完成降级构建：
   - **① 内联父属性恢复**（全国家通用）：若下级 GeoJSON 自带父代码与父名称字段（如 `province_code` + `province_name`），自动合成上级 `adm1`/`adm2`/`adm3` 节点；
   - **② 国别适配器内置标准表恢复**：调用当前国家适配器的 `builtin_provinces()`（如 `china.py` 内置 34 省级字典）；
   - **③ WOF 空间自动补全**（全国家通用）：若传入了 `--wof-source`，自动通过空间叠置从 WOF `region` 恢复缺失的 `adm1` 一级政区与多语种词条；
   - **④ 最深叶面自动降级**：未提供 `district`/`township` 时，对任何国家均自动降级以 `city`（`adm2`）或 `province`（`adm1`）作为叶面输出。

#### （2）独立国别/地区适配器开发规范（严禁在通用 ETL 中硬编码国别逻辑）
`downloader.py`、`hierarchy_manager.py` 与 `stitcher.py` 保持 **100% 国家无关**。所有国家/地区特有的编码、直辖层级、过滤或转写规则**必须封装在 `etl/adapters/<country>.py` 独立文件中**（参考 [`adapters/china.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/adapters/china.py)）：
- 在 `etl/adapters/` 下新建 `<country>.py` 并继承 `OverlayAdapter`（[`adapters/__init__.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/adapters/__init__.py) 会在启动时通过 `pkgutil` 自动发现并注册，无需修改核心代码）；
- 声明 `name = "<adapter_name>"` 与 `country_codes = ("<ISO2>", ...)`（配置中省略 `"adapter"` 时会自动按 `country_code` 绑定该适配器）；
- 按需覆写以下钩子方法：
  - `should_skip_feature(props, geometry)`：跳过非行政面要素（如境界辅助线）；
  - `normalize_code(raw_code, level)` / `default_township_scheme(base_scheme)`：各层级行政代码归一化与 `adm4` 默认编码体系；
  - `is_province_level_city(code, province_code, props)`：识别 `city` 图层中与省级同级的直辖市/首都圈/特别行政区；
  - `infer_parents(...)` / `infer_township_parents(...)`：国别特定代码前缀父级推断规则；
  - `builtin_provinces()`：可选内置一级政区标准字典（缺 `province` 图层时兜底）；
  - `fallback_english_name(local_name, level)` / `normalize_match_name(name, level)`：本土文字转英文兜底及 WOF 匹配后缀清洗。

### 2.4 推荐：下载天地图「行政区划可视化」数据替换 WOF 默认地图

WOF 默认全球包中的中国边界在审图合规与区县级现势性上不适合直接用于国内生产环境。**建议在构建全球或中国主库前，先自行从天地图官方渠道下载权威省、市、县三级数据替换 WOF 默认地图**：

1. **自行下载天地图 GeoJSON 数据**：
   访问国家地理信息公共服务平台（天地图）服务中心 → **行政区划可视化**（https://cloudcenter.tianditu.gov.cn/administrativeDivision/ ），分别下载全国**省、市、县**三级 GeoJSON 数据，并按 [`etl/config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/config.json) 预设路径保存至本地（`data/` 目录已在 `.gitignore` 中忽略，不会被误提交至 Git）：
   - `data/China/Tianditu/中国_省.geojson`
   - `data/China/Tianditu/中国_市.geojson`
   - `data/China/Tianditu/中国_县.geojson`
   > 说明：天地图导出的坐标系为 CGCS2000（`EPSG:4490`），在逆地理编码尺度下与 WGS-84（`EPSG:4326`）直接兼容；`stitcher.py` 与 `china_gb2260` 适配器原生支持 `EPSG:4490`，并会自动跳过文件中的非多边形 `"境界线"` 要素、归一化 `156` 前缀编码。
2. **启用 `china_tianditu` 覆盖层配置**：
   复制 [`etl/config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/etl/config.json) 为本地构建配置（如 `temp/tianditu_config.json`，或直接修改本地配置），将 `custom_overlays` 中 `"id": "china_tianditu"` 的 `"enabled": false` 改为 `"enabled": true`（保留 `compliance.mandatory_excluded_countries: ["CN", "TW", "HK", "MO"]`）。
3. **一键缝合与编译 `L0`–`L3` 主库**：
   ```bash
   # 仅构建中国单国权威主库（无需下载 WOF）：
   python etl/stitcher.py \
     --config temp/tianditu_config.json \
     --output data/stitched_global_l2.geojson

   # 或与全球 WOF 底图缝合（--policy-mask auto 自动由天地图省级轮廓生成掩膜并裁切邻国重叠与碎屑）：
   python etl/stitcher.py \
     --config temp/tianditu_config.json \
     --wof-source data/wof_raw/whosonfirst-data-admin-latest.tar \
     --policy-mask auto \
     --clip-policy-overlap \
     --min-clipped-ratio 0.05 \
     --min-sliver-area 1e-5 \
     --repair-wof \
     --fallback-missing-counties \
     --output data/stitched_global_l2.geojson

   # 调用 TerraBound 的 FGBbuilder 编译生成共用的 data/lods/boundaries.fgb..boundaries_l0.fgb
   python ../TerraBound/tools/run_builder.py --input data/stitched_global_l2.geojson --lod-dir data/lods
   ```

4. **如果未全部下载省、市、县三份数据怎么办？（默认提示补全 + `--allow-partial-layers` 强制继续）**
   天地图的 `中国_省.geojson`（34 个面）、`中国_市.geojson`（388 个面，已含京津沪渝、港澳台及省直辖县）、`中国_县.geojson`（2,890 个面）各自都是覆盖全国陆海疆域的**完整无空洞分划**。
   - **默认行为**：若配置了省、市、县三层而本地仅下载了其中一部分，`stitcher.py` 会**报错拦截，列出缺失文件路径与具体影响，提示您先补全数据**；
   - **强制继续**：若您确认接受降级影响，无需手改 `config.json`，直接追加 **`--allow-partial-layers`** 即可打印影响告警并完成构建：

   | 已下载的文件组合 | 强制继续方式 | 实际解析深度与影响说明 | `--policy-mask auto` 掩膜来源 |
   | --- | :---: | --- | --- |
   | **省 + 市 + 县**（推荐全套） | 直接运行 | 完整 **`adm0 -> adm1(省) -> adm2(地级市) -> adm3(区县)`**，无任何降级 | `中国_省.geojson`（约 `0.1 s` 极速合并） |
   | **仅 `中国_县.geojson`**（缺省、市） | `--allow-partial-layers` | **`adm3` 区县级精度完整保留**；`china.py` 内置 34 省级字典自动补齐 **`adm1(省)`**；**影响**：中间层 `adm2(市)` 为 `null`，自动掩膜合并稍慢 | 自动回退合并 `中国_县.geojson` |
   | **市 + 县**（缺 `中国_省.geojson`） | `--allow-partial-layers` | 凭借 `china.py` 内置 34 省级字典，**`adm1(省) -> adm2(市) -> adm3(县)` 依然完整**；**影响**：自动掩膜改由市级图层合并 | 自动回退合并 `中国_市.geojson` |
   | **省 + 县**（缺 `中国_市.geojson`） | `--allow-partial-layers` | `adm1(省)` 与 `adm3(县)` 完整；**影响**：缺失中间层 `adm2(市)`（为 `null`） | `中国_省.geojson` |
   | **仅 `中国_市.geojson`**（或 **省 + 市**，缺县） | `--allow-partial-layers` | **影响**：无区县级（`adm3`）精度，最深解析降级至地级市 `resolved_level = 2`（京津沪渝与港澳台归为 `adm1`） | `中国_省.geojson` 或 `中国_市.geojson` |
   | **仅 `中国_省.geojson`**（缺市、县） | `--allow-partial-layers` | **影响**：无市、县级精度，最深解析降级至省级 `resolved_level = 1`（`adm2..adm4 = null`） | `中国_省.geojson` |
   | **三份均未下载** | 始终拦截 | 即使传 `--allow-partial-layers` 也会抛 `FileNotFoundError`，杜绝空数据构建 | — |

---

## 3. 自定义导入并加载 `adm4`（乡镇/街道级）数据：用法与风险说明

标准 WOF `admin` 数据包最深仅到 `adm3`（区/县级），但 TerraBound 从 ETL 转换、`.fgb` 编译、`InMemoryEngine` / `MmapEngine`、HTTP/CLI、C FFI、Python SDK 到多语言包均原生支持第 5 层级 **`adm4`（乡镇 / 街道 / 苏木 / Commune）**。

### 3.1 导入与加载用法

1. **方式一：通过 `stitcher.py` 配置 `layers.township`（推荐）**
   在 `custom_overlays[]` 中配置 `layers.township`（或别名 `subdistrict` / `adm4`）。既支持**全国全量 `adm4`**，也支持**局部城市/省份试点导入 `adm4` + 其余地区保留 `adm3`**：当同时配置 `layers.district` 与 `layers.township` 时，`stitcher.py` 会自动跳过已被下辖 `township` 覆盖的父级区县多边形（避免产生父子重叠面），而未导入街镇的区县则自动保留为 `adm3` 叶面：

   ```json
   {
     "compliance": { "mandatory_excluded_countries": [] },
     "custom_overlays": [
       {
         "id": "cn_shenzhen_adm4",
         "enabled": true,
         "country_code": "CN",
         "country_name": { "zh": "中国", "en": "China" },
         "code_scheme": "gb2260",
         "township_code_scheme": "gb10114",
         "source_prefix": "custom",
         "stable_id_prefix": "CN_",
         "adapter": "china_gb2260",
         "layers": {
           "province": "provinces.geojson",
           "city": "cities.geojson",
           "district": "districts.geojson",
           "township": "townships.geojson"
         },
         "fields": { "code": "code", "name": "name", "name_lang": "zh" },
         "hierarchy_strategy": { "type": "code_prefix" }
       }
     ]
   }
   ```

   转换并编译加载：
   ```bash
   python etl/stitcher.py --config adm4_config.json --root my-data --output target/adm4_schema1.geojson
   python ../TerraBound/tools/run_builder.py --input target/adm4_schema1.geojson --lod-dir data/lods
   ```

2. **方式二：直接提供含 `properties.adm4` 的 Schema 1 GeoJSON**
   按照 `TerraBound/docs/SCHEMA.zh.md` 规范直接填充 `properties.adm4`（`{"stable_id": "...", "code_scheme": "...", "code": "...", "name": {"zh": "...", "en": "..."}}`），直接交由 `terrabound-FGBbuilder` 编译即可。

3. **运行期查询行为**
   - **点查询（`resolve`）**：自动返回最深层级 `resolved_level: 4`、`adm4` 详情、5 级 `hierarchy_codes` 以及 `display_names.adm4`。
   - **边界查询与聚合（`boundary` / `--max-level`）**：支持 `--adm4` 精确过滤、乡镇街道简称检索（如 `"粤海街道"` → `"粤海"`、`"虎门镇"` → `"虎门"`、`"Yuehai Subdistrict"` → `"Yuehai"`）、跨级组合名消歧（如 `"南山区粤海街道"`），并支持通过 `terrabound-FGBbuilder --max-level 3` 将相邻 `adm4` 街镇无损向上溶解合并回 `adm3` 区县轮廓。

### 3.2 导入 `adm4` 数据的五项工程与运维风险

在大范围（如全国/多国）开启 `adm4` 前，请重点评估以下风险：
1. **面数、文件体积与构建耗时增长 `10` 倍以上**：引入乡镇/街道后多边形数量通常暴涨 `10–15` 倍（例如中国从约 `2,890` 个区县增至 `40,000+` 个乡镇街道），`.fgb` 体积、`FGBbuilder` 共享弧段拓扑简化/溶解耗时以及 `in-memory` 内存占用都会成倍上升。**生产环境加载大规模 `adm4` 数据集请务必使用 `--mode mmap`**。
2. **`L2` 中比例尺 LOD 瓦片负载偏大**：`--lod-dir` 默认生成的 `L2`（`8 <= zoom < 12`，容差 `0.001°`）采用 `max_level = None`，会保留简化后的 `adm4` 街镇面。若前端在中比例尺不需要渲染街镇网格，建议查询时传 `max_level=3` 或用 `--max-level 3 --simplify 0.001` 单独生成区县级渲染层。
3. **跨源数据的父子边界微裂缝与微重叠风险**：若局部导入的 `township` 图层与周边保留的 `district` 图层来自不同测绘批次或不同供应商，交界处可能存在米级缝隙或微重叠：
   - **微重叠处**：引擎按 `resolved_level` 深度优先规则（`4 > 3`）确定性命中 `adm4`。
   - **微缝隙处**：开启 `allow_snap=true` 时会由海岸线/边界吸附兜底；若设 `allow_snap=false` 则缝隙内点位会返回 `NoMatch`。上线前请务必运行 `../TerraBound/tools/check_geometry.py` 审计拓扑质量。
4. **基层街镇区划调整频繁（时效风险）**：街道析置、撤乡设镇、开发区代管等变更频率远高于县级（`adm3`）政区，行政代码（如 `GB/T 10114`）易随年度变更失效，需建立定期重跑更新机制。
5. **外部多语种词典覆盖率显著下降**：WOF、CLDR、Wikidata、GeoNames 等国际公开权威库极少收录乡镇/街道级的 30+ 语种译名，生成外挂 `i18n` 语言包时 `adm4` 节点将大量回退至拼音/`english_fallback` 或音译（`transliteration`）。

---

## 4. 导入权威边界后对跨国争议地区的处理机制（以中印边界为例）

当使用本国权威边界数据（如中国权威行政区划边界）替换 WOF 数据时，针对与邻国（如印度 `IN`、不丹 `BT`、巴基斯坦 `PK` 等）存在争议的地区，`stitcher.py` 通过以下三步确定性几何机制处理：

### 4.1 三步替换与几何裁切流程

1. **目标国 WOF 几何整国剔除（`compliance.mandatory_excluded_countries`）**：
   配置中的国家/地区代码（如 `["CN", "TW", "HK", "MO"]`）在读取 WOF 时会**完全丢弃其原始几何多边形**（仅提取多语言名称与 `wd:id`/`gn:id` 用于属性补全），中国境内的全部多边形 **100% 采用 `custom_overlays` 导入的权威边界数据**。
2. **邻国重叠区域布尔差集裁切（`--policy-mask` + `--clip-policy-overlap`）**：
   所有境外国家的 WOF 多边形都会与 `--policy-mask`（通常为本国权威陆海疆域外轮廓掩膜）做空间相交检测：
   - **未加 `--clip-policy-overlap`**：一旦发现任何境外 WOF 多边形与掩膜存在正面积重叠，立即抛 `ValueError` 中止，强制人工核查。
   - **开启 `--clip-policy-overlap`**：自动对每个重叠的境外多边形执行**空间布尔差集运算（`clipped = wof_geom.difference(policy_mask)`）**：
     - 完全落入中国权威掩膜内部的境外争议多边形，差集面积为 `0`，会被**直接彻底剔除**；
     - 横跨边界线的邻国政区多边形，落入中国掩膜内部的重叠部分会被**沿掩膜边界精确切掉**，仅保留掩膜外部无重叠的部分。
3. **跨国数字化残余碎屑过滤（`--min-clipped-ratio`，如 `0.05`）**：
   由于 WOF 边界与权威掩膜数字化精度不同，原本 98%–99% 位于中国掩膜内的某个 WOF 多边形（例如 WOF 粗糙绘制的达旺 `Tawang` 多边形在不丹交界处向掩膜外微微鼓出一点），在执行 `difference(mask)` 后可能在掩膜外侧边缘残留 `1%–2%` 的极细碎屑面。传入 `--min-clipped-ratio 0.05` 即可将裁剪后剩余面积不足原面积 `5%` 的边缘数字化碎屑一并清除。

### 4.2 此时查询争议坐标或查询印度（`IN`）边界返回什么？

以导入中国权威边界并开启 `--clip-policy-overlap` 构建出的 `boundaries_l0.fgb`–`boundaries.fgb` 为例：

1. **点查询（`resolve`）争议地区坐标**：
   - 查询藏南/达旺（如 `91.86°E, 27.58°N`）或阿克赛钦（如 `79.0°E, 35.0°N`）时，**100% 精确命中（`Exact`）中国区县**（分别返回 `中国西藏自治区山南市错那市 CN_540530` 与 `中国新疆维吾尔自治区和田地区和田县 CN_653221`）。由于印度的重叠面已被布尔差集切除，中印多边形之间**不存在任何几何重叠**。
2. **查询印度国家级或地方级边界（`boundary --adm0 IN`）**：
   - 返回的是**已被挖除中国权威掩膜范围（不含阿克赛钦、不含藏南掩膜内区域）的印度裁切后边界**。
   - 由于 `terrabound-FGBbuilder --lod-dir` 中的 `L1`（邦级）与 `L0`（国家级 `lod0:IN`）均由裁切后的 `L3` 自底向上溶解（dissolve）生成，因此无论查询 `L0` 印度国界还是 `L3` 县界，返回的印度北部轮廓都严丝合缝地贴合在中国权威南界外侧，不会侵入中国疆域。
3. **点查询落入跨界微缝隙时的返回行为（`allow_snap` 开启 vs 关闭）**：
   - 当剔除跨界碎屑后，两国底图交界处若存在数十米至数百米宽的未归属微缝隙：
     - **默认模式（`allow_snap = true`）**：返回 `match_type: "nearest_snap"`，自动吸附至最近边界；
     - **严格精确模式（`allow_snap = false`）**：引擎检测到点位两侧 `2 km` 内同时存在两个不同国家（`adm0.code`）的多边形时，**不会错误挂入任一国**，而是返回 `match_type: "disputed_area"`（`stable_id: null`，`adm0.code: "ZZ"`），并将地址格式化为 **`"<最近权威参考政区>附近，争议地区"`**（如 `"中国西藏自治区山南市错那市附近，争议地区"`，英文 `"Near Tsona City, Lhoka, Tibet, China, Disputed Area"`；优先引用非 WOF 的本国权威图层政区名作为参考点）。单国海岸外或远海点位仍正常返回 `no_match`。
4. **境外残留面属性标签的合规注意事项（重要）**：
   - `geom.difference(mask)` 是**纯几何裁切**，不会篡改位于 `--policy-mask` **外部**的邻国残留多边形的原始 WOF 属性文本。这意味着：
     1. 位于中国传统习惯线/权威掩膜**以南（境外一侧）**的地区，若在 WOF 原始数据中挂在印度 `"Arunachal Pradesh"` 名下，其掩膜外的非重叠部分仍归属 `IN` 并保留 WOF 原始的 `adm1` / `adm3` 英文属性名；
     2. 若构建时未设 `--min-clipped-ratio`（默认 `0.0`），紧贴掩膜外侧边缘的极小数字化碎屑面也会保留原 WOF 名称（例如实测未开比例过滤时，达旺 `wof_890507391` 在不丹交界外侧会残留一个 `0.0036 deg²` 的微小碎屑）。建议在生产缝合时配合 `--min-clipped-ratio 0.05` 清理跨界碎屑，并根据业务前端展示合规要求审阅边境邻国政区译名。
