---
title: "数据来源与许可合规"
description: "上游宽松数据源清单、许可证矩阵、禁止传染与非商用条款边界及商业分发署名规范。"
weight: 40
---

TerraBound 引擎源码、跨平台 SDK 与构建工具链均采用 [MIT 许可](https://github.com/TerraGroups/TerraBound/blob/main/LICENSE) 开源；空间边界数据与多语言名称词典受各自上游数据源许可约束，本仓库不直接分发第三方真实地理数据集。

## 仓库内置数据

- [`data/sample/sample.geojson`](https://github.com/TerraGroups/TerraBound/blob/main/data/sample/sample.geojson)：由项目贡献者构造的人工方形测试面，采用 MIT 许可，仅用于单元测试与功能演示，不代表真实行政区划覆盖。

## 外部数据源集成说明

使用 `etl/` 构建真实全球或区域离线数据包时，需注意以下规范：

1. **坐标系要求**：输入与输出统一为 WGS-84（`EPSG:4326`），坐标顺序为 `[longitude, latitude]`。若原始数据源声明为其他坐标系（如 `EPSG:4490`），须先完成显式坐标转换再入库。
2. **来源清单（`provenance.json`）**：使用 `TerraBound/tools/build/release.py pack` 打包发布组合时，必须提供 `schema_version: 1` 的来源清单，为每个数据源记录 `id`、`version`、`acquired_from`、`sha256`、`crs`、`coverage` 及非空的 `license_materials`（许可附件路径）。参考示例：`TerraBound/data/sample/provenance.json`。
3. **合规与覆盖**：若对特定国家/地区采用本国官方数据替代全球底图，可通过配置文件的 `mandatory_excluded_countries` 与 `--policy-mask` 参数确保外部底图与本地合规区域无重叠。

---

## 上游数据源许可证矩阵

> **纯宽松许可策略**：TerraBound 的 ETL 与 i18n 流水线仅接入商业友好的无传染数据源（`CC0`、`CC-BY 4.0`、`CC BY-IGO`、`Unicode License`、`Licence Ouverte / Etalab`、公有领域），自动拒绝 `ODbL`、`CC BY-SA` 及非商用数据集（如 GADM）。

| 许可类别 | 上游数据源 | 仓库对应脚本 / 阶段 | 开源许可证 | 允许商用 | 数据包传染性（Share-Alike） | 对外分发数据包时的合规义务 |
| --- | --- | --- | --- | :---: | :---: | --- |
| **宽松 / 仅署名** | **Who's On First (`whosonfirst-data-admin-*`)** | `downloader.py`、`stitcher.py`、`prepare_release_languages.py` | **CC0 1.0**（WOF 骨架与自修订）+ 按 `src:geom` 继承 **CC-BY 4.0 / CC0**（见 `whosonfirst-sources`） | 是 | **无** | 履行标准署名（声明包含 Who's On First 及 Quattroshapes、GeoNames 等上游开放源） |
| **公有领域** | **Natural Earth (`ne_10m_*`)** | `backfill_boundaries.py`（`by_country` 及 Admin-1 `by_wof_id`） | **CC0 / Public Domain** | 是 | **无** | 无强制义务（建议致谢） |
| **宽松 / 仅署名** | **geoBoundaries（`gbOpen`）** | `backfill_boundaries.py`（`by_wof_id`，`source=geoboundaries:<id>`） | 按图层：仅接受 **CC BY 3.0 IGO / CC BY 4.0 / Public Domain**；`ODbL`、`CC BY-SA`、非商用及 “Other” 图层自动拒绝 | 是 | **无** | 引用 geoBoundaries（Runfola et al. 2020）并注明各图层许可证与原始来源 |
| **公有领域** | **Wikidata（`labels`、`P300`、`P625` 及标准编码声明）** | `fetch_concordance_i18n.py`、`enrich_wikidata_standards.py`、`enrich_concordances.py` | **CC0 1.0** | 是 | **无** | 无强制义务 |
| **宽松 / 仅署名** | **Unicode CLDR** | `enrich_concordances.py cldr` | **Unicode License v3** | 是 | **无** | 保留 Unicode 版权与许可声明 |
| **宽松 / 仅署名** | **GeoNames（`allCountries.txt`、`alternateNamesV2.txt`、`countryInfo.txt`）** | `enrich_concordances.py enrich-ids`、`fetch_concordance_i18n.py`、`build_adm0_meta.py` | **CC-BY 4.0** | 是 | **无** | 署名 GeoNames（`https://www.geonames.org/`） |
| **传染型文本（可选）** | **Wikipedia 词条与列表表格** | `fetch_wikipedia_places.py`、`evidence_enricher.py` | **CC BY-SA 4.0** *（注：Wikidata API 返回的结构化标签与跨语言标题指针为 CC0）* | 是 | **视摘录方式而定** | 单纯事实性地名通常不构成独创性表达；若法务要求极致零传染，亦可一并停用 `wikipedia` / `web_evidence`，仅保留 `wikidata`（`CC0`） |
| **非商业受限（严禁误用）** | **GADM (`gadm.org`)** | *（仓库未内置；切勿用于商业包）* | **GADM 非商业专有许可** | **否** | — | **严禁商业使用与再分发**（除非单独向 GADM 采购商业授权） |

---

## 宽松许可边界补洞与多语言覆盖方案

当前完整构建流水线仅使用商业友好的宽松/开放数据源（`CC0`、`CC-BY 4.0`、`Unicode License` 及本国官方开放/权威数据）：

### 1. 缺失区县多边形宽松回填（`etl/backfill_boundaries.py`）

`backfill_boundaries.py` 仅使用宽松数据源，按以下顺序执行：

1. 本地精选图层（`--local-backfill-dir`，由 `etl/fetch_permissive_boundaries.py` 拉取）。
2. Natural Earth 10m Admin-0/Admin-1（`CC0`）。
3. geoBoundaries `gbOpen`，按每个图层的 `boundaryLicense` 严格过滤。

保存输出前会自动过滤并剔除任何历史残留的非宽松或 Share-Alike 条目（`ODbL`、`CC BY-SA`、非商用或 GADM）。每条记录都带 `source` 与 `license` 字段。

2026-11-27 对 WOF 全量纯点位缺口清单（472 条，其中 237 条属于已排除的 `TW`/`HK`，适用范围内共 235 条）实测结果：

| 结果 | 数量 | 明细 |
| --- | ---: | --- |
| 本地精选图层补全 | 153 | 见下方数据源表 |
| geoBoundaries 补全 | 44 | `CC BY 3.0 IGO` 24（`ARM` 23、`TLS` 1）；`Public Domain` 19（`BRN` 13、`BLZ` 3，`BIH`/`BWA`/`LBN` 各 1）；`CC BY 4.0` 1（`TUV`） |
| Natural Earth Admin-1 补全 | 4 | `CC0`（`GN` 2、`AE` 1、`KW` 1） |
| 国家级多边形（`by_country`） | 2 | Natural Earth Admin-0 的 `KO`/`XK`（`BQ`/`SJ` 在 Natural Earth 10m 中无独立多边形） |
| 许可证不合格 | 7 个图层 | geoBoundaries `KIR ADM2`、`LKA ADM1`、`MWI ADM3`、`ARE ADM1`（`ODbL`）；`TKM ADM2`（`CC BY-SA 3.0`）；`LSO ADM2`、`TUV ADM3`（`Other - Direct Permission`） |
| 仍未补全（适用范围内） | 34 | 无宽松数据源，见下文 |

合计：适用范围内 235 条中，已有 201 条获得宽松多边形。每个本地图层都在 `etl/config.json`（`compliance.permissive_backfill.local_sources[]`）中声明了许可证；声明的许可证未通过闸门的数据源，拉取脚本会直接拒绝。

| 本地数据源（`id`） | 记录数 | 许可证 | 署名 |
| --- | ---: | --- | --- |
| `hdx_cod_ab_fsm_adm2` | 65 | `CC BY-IGO` | FSM Division of Statistics / Pacific Community (SPC) SDD, via OCHA HDX COD-AB |
| `hdx_cod_ab_mwi_adm2` | 22 | `CC BY-IGO` | National Statistical Office of Malawi, via OCHA HDX COD-AB |
| `hdx_cod_ab_kir_adm2` | 19 | `CC BY-IGO` | Kiribati National Statistics Office / Pacific Community (SPC) SDD, via OCHA HDX COD-AB（`Tarawa` 由 North Tarawa、South Tarawa、Betio 合并而成） |
| `hdx_cod_ab_mhl_adm1` | 5 | `CC BY-IGO` | Marshall Islands Economic Policy, Planning and Statistics Office / Pacific Community (SPC) SDD, via OCHA HDX COD-AB |
| `tiger_gu_cousub`、`tiger_vi_cousub`、`tiger_as_cousub` | 13 / 7 / 2 | 公有领域（美国政府作品） | U.S. Census Bureau, TIGERweb County Subdivisions |
| `georep_nc_communes` | 13 | Licence Ouverte v2.0（Etalab） | Gouvernement de la Nouvelle-Calédonie / DITTT (BDADMIN-NC), via Géorep |
| `pf_communes` | 6 | `CC-BY` | Section Cadastre-Topographie, Direction des affaires foncières de la Polynésie française, via data.gouv.fr（按市镇名合并） |
| `ign_gp_departement` | 1 | Licence Ouverte v2.0（Etalab） | IGN ADMIN EXPRESS, via geo.api.gouv.fr（市镇合并为省） |

数据源 URL 与获取日期见 `data/wof_raw/permissive_boundaries/sources.json`。对外分发包含这些多边形的数据包时，须随附上表署名；公有领域数据源无需署名，但建议列出。

匹配器会拒绝不安全的匹配：

- 同一多边形不会分给两条记录。
- 多边形大部分落在**另一个** Natural Earth 国家内时拒绝匹配。被 Natural Earth 并入宗主国的领地（如并入法国的 `GP`）视为同一国家。这样可以拦截 `iso:country` 与坐标矛盾的 WOF 记录。
- WOF 国家为空的记录，按 Natural Earth Admin-0 推断国家。若本国精选文件在约 11 km 内有同名多边形，以该文件的国家为准。
- 国家为推断值的记录，必须有 Wikidata、ISO 或名称匹配。
- 单纯的最近多边形匹配，仅允许用于本国精选文件。

适用范围内仍未补全的 34 条：

| 记录 | 无宽松多边形的原因 |
| --- | --- |
| `LS` 10 个选区 | geoBoundaries `LSO ADM2` 为 `Other - Direct Permission`；COD-AB 的 `adm2` 图层是社区议会，属于不同单元。 |
| `AM` 6 | 1995 年前的旧区（如 Echmiadzin、Abovyan）；现行 `ARM` 图层是社区。 |
| `TT` 3 个 ward | 未找到宽松的 ward 图层。 |
| `TK` 3（`Atafu`、`Nukunonu`、`Fakaofo`） | 未找到宽松图层。 |
| `ME` 2、`BW` 2 | WOF 国家标注错误（实为克罗地亚/阿尔巴尼亚与纳米比亚地名），被国家守卫拒绝。 |
| `XX` 2（`Leh`、`Punch`） | 争议地区占位国家。 |
| `TM` 1、`AE` 1、`BN` 1、`FK` 1 | `TKM ADM2` 为 `CC BY-SA`；`ARE ADM1` 为 `ODbL`；`Bukok` 与 `West Falkland` 无对应宽松图层。 |
| `LK` 1、`HK` 1 | 已撤销的 `North Eastern` 省；`Kowloon` 位于已排除的 `HK`。 |

`stitcher.py --fallback-missing-counties` 保证这些地区陆地无空洞：对受补充多边形影响的国家，以细层级的剩余部分输出 WOF 原生 `macrocounty` → `region`（`adm1`）→ `country`（`adm0`）多边形（`CC0` / `CC-BY 4.0`），这些点会解析到更粗的层级。

新增数据源时：

- 先在各数据集自身页面核对许可证，再写入配置。
- 仅使用 `CC0`、`CC BY`（含 `CC BY-IGO`）、Licence Ouverte / Etalab 或公有领域。
- 切勿使用 `CC BY-SA`、`CC BY-NC`、`CC BY-ND`、`ODbL` 或"需直接授权"条款。
- 避开 GADM（`gadm.org`）：其许可证禁止商业使用与再分发。
- US Census TIGER 不覆盖自由联合邦（`FM`、`MH`、`PW`）。
- IGN ADMIN EXPRESS 不覆盖 `NC`、`PF`。

### 2. 多语言地名宽松补全与交叉核验（`i18n/`）

`i18n/` 工具链完全基于宽松数据源完成全球多语言词典构建与交叉验证：

1. **补齐 `gn:id` 与 `wd:id` 关联键**：运行 `enrich_concordances.py enrich-ids --geonames-all data/geonames/allCountries.txt --resolve-wd-from-gn --search-wikidata`（基于 `CC-BY 4.0` 的 GeoNames 离线全量表 + `CC0` 的 Wikidata 接口做空间距离与名称关联）。
2. **全量拉取宽松权威多语言词条**：组合运行 `enrich_concordances.py cldr`（`Unicode License`）与 `fetch_concordance_i18n.py --alternate-names data/geonames/alternateNamesV2.txt --refresh-sitelinks`（拉取 `CC0` 的 Wikidata 多语言 `labels`、跨语言标题以及 `P36` 首府驻地 / `P138` 得名实体回溯译名，配合 `CC-BY 4.0` 的 GeoNames 离线多语言表），并结合 WOF 原生 `name:<lang>_x_preferred` 属性（`CC0` / `CC-BY 4.0`）完成多源交叉核验（`is_verified`）。
3. **繁体中文（`zh-hk`）与长尾语种无传染兜底**：运行 `enrich_zhhk_opencc.py`（基于 Apache-2.0 的 OpenCC `s2hk` 将已核验简中权威译名转换为香港繁体），最后运行 `transliterator.py`（MIT 纯规则音译 + 标准政区后缀翻译）实现 100% 覆盖。

### 3. 地点坐标与标准行政编码来源

- **地点中心点坐标补全**：使用 **Wikidata `P625` 坐标声明（`CC0`）**（通过 `fetch_wikipedia_places.py --backfill-from-wikidata` 自动批量拉取）以及 **GeoNames `allCountries.txt`（`CC-BY 4.0`）**。
- **`ISO 3166-2` 与各国标准行政编码**：使用 `enrich_wikidata_standards.py` 从 Wikidata 批量提取 **`P300`（`ISO 3166-2`，覆盖 4,168+ 政区）及 40 余种国家标准编码（全部为 `CC0`）**，配合 `enrich_concordances.py cldr` 中的 Unicode CLDR 一级区划编码。
