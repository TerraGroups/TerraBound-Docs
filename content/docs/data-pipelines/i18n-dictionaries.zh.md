---
title: "多语言词典构建（i18n）"
description: "配置驱动与 SQLite 数仓化多语言词典流水线、来源优先级、音译回退与无 ODbL 商业构建。"
weight: 30
---

本目录提供一套**配置驱动、全流程可追溯**的多语言行政区划词典构建、多源补全、交叉核验与导出工具链（统一受 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 控制）。空间数据（`.fgb`）仅保留几何与基础 `zh`/`en`/`local` 名称，完整多语言词典发布为按 `stable_id` 索引的 `<lang>.json` 层级树文件，同时附带反向编号索引 `entities_index.json`、覆盖率报告 `coverage_report.json`、冲突账本 `conflicts_report.json` 及 SHA-256 校验清单 `manifest.json`。

---

## 1. 两种工作流选择

根据数据规模与外部语料需求，可选择 **轻量级 JSON 直出工作流** 或 **全量 SQLite 数仓工作流**：

### 工作流 A：轻量级 JSON 直出（无需建立 SQLite 数仓）
适合中小型/区域数据集，直接从 Schema 1 GeoJSON（或已编译的 `.fgb` + WOF SQLite `.db`）一步生成语言包：

```bash
# 方式 A1：直接从 Schema 1 GeoJSON（及可选 JSON 缓存）生成分语言包
python i18n/i18n_builder.py \
  --input target/fr_schema1.geojson \
  --output dist/i18n-packs

# 方式 A2：严格按已编译 .fgb 中的实体集合绑定原始 WOF SQLite 词条（额外生成 dataset-binding.json）
python i18n/prepare_release_languages.py \
  --data target/fr.fgb \
  --raw-records data/wof_raw/whosonfirst-data-admin-fr-latest.db \
  --output dist/fr-i18n
```

### 工作流 B：SQLite 数仓可追溯流水线（`terrabound_i18n.db`）
适合全球多源融合场景（汇聚 CLDR、GeoNames 编号补齐、Wikidata 标签与标准代码、Wikipedia、WOF、确定性音译、OpenCC `s2hk` 与人工审核；可选 ODbL 来源 `dr5hn` / `osm` 在 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 的 `source_switches` 中**默认关闭**）。中间 SQLite 数仓与采集缓存统一存放于 `data/i18n_work/`，最终导出的运行时 `<lang>.json` 语言包存放于 `data/i18n/`：

```bash
# 默认零 ODbL 商业宽松全流程构建（默认关闭 OSM 与 CSC-DB，无数据库 Share-Alike 传染）
python -u i18n/run_pipeline.py \
  --db data/i18n_work/terrabound_i18n.db \
  --input data/stitched_global_l2.geojson \
  --stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,evidence,transliterate,opencc,resolve,export \
  --output data/i18n

# 可选：若业务接受 ODbL 数据义务，可通过命令行开关显式启用 `osm` 与 `dr5hn`
python -u i18n/run_pipeline.py \
  --db data/i18n_work/terrabound_i18n.db \
  --input data/stitched_global_l2.geojson \
  --enable-osm --enable-dr5hn \
  --stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,dr5hn,osm,evidence,transliterate,opencc,resolve,export \
  --output data/i18n
```

可选前置回写：在编译 `.fgb` / LOD 之前，可运行 [`apply_resolved_names.py`](#314-apply_resolved_namespy--将数仓审定中英文名回写至-geojson) 将数仓审定的高质量 `zh`/`en` 名称回写至 Schema 1 GeoJSON 内置字段。

---

## 2. 配置文件与回退优先级（`i18n/config.json`）

对任意 `(stable_id, lang)`，`i18n_builder.py` 与 `db_manager.py` 均严格按以下顺序裁决名称：
1. **人工覆盖**（`config.json` 中的 `overrides` 或 SQLite `manual_overrides` 表）。
2. **配置的 `source_priority`**（默认取 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 的 `default_source_priority`）：
   `["cldr", "wikidata", "wikipedia", "wikidata_sitelink", "geonames", "dr5hn", "osm", "wof", "web_evidence", "transliteration"]`
   所有候选译名均须通过目标语言的 `require_non_ascii` 与 `script_regex` 字符集校验。
3. **兜底回退**：`english_fallback`（记录 `language = "en"`）→ `local_fallback`（记录 `language = "local"`）。

> **环境变量与密钥安全说明**：联网采集脚本自动读取 `HTTP_PROXY` / `HTTPS_PROXY` 代理环境变量；可选外部凭据（如 GeoNames API 的 `GEONAMES_USERNAME`，或开启 `evidence_enricher.py --enable-llm` 时的 `LLM_API_KEY` / `OPENAI_API_KEY`）均通过环境变量或命令行参数传入，请勿将任何凭据写入配置文件提交。

### 2.1 上游数据源许可证传染说明与纯宽松商业构建方案

- **`osm` 与 `dr5hn` 的 ODbL v1.0 传染提示**：OpenStreetMap（`osm_enricher.py`，`source_code='osm'`）与 `dr5hn/countries-states-cities-database`（`ingest_dr5hn.py`，`source_code='dr5hn'`）均采用 **ODbL v1.0** 协议。该协议不会传染 TerraBound 的 MIT 引擎/SDK 及宿主业务代码；但如果导出的 `<lang>.json` 语言包（或经 `apply_resolved_names.py` 回写内置名称后的 `.fgb`）包含这两类来源并**对外公开分发**，则词典/数据集产物本身需履行 ODbL 的**衍生数据库共享（Share-Alike）、署名与禁止 DRM 封锁**义务。*（注：`fetch_wikipedia_places.py` / `evidence_enricher.py` 抓取的维基百科正文/表格受 `CC BY-SA 4.0` 约束，而通过 `fetch_concordance_i18n.py` / `enrich_wikidata_standards.py` 拉取的 Wikidata 结构化标签、跨语言标题指针与标准编码均为 `CC0 1.0` 公有领域。）*
- **剔除影响极小（`<2%`）与无传染替代补全步骤**：在全球约 49,188 个实体中，`dr5hn`（`0%～0.78%`）与 `osm`（`0.01%～1.55%`）合计占比不足 `2%`（其中 `en`、`fr` 100% 已有 WOF 译名零损失兜底）。如需产出 **100% 零 ODbL 传染的商业宽松版词典**（仅含 `CC0` + `CC-BY 4.0` + `Unicode License` + 规则音译）：
  1. 不运行 `ingest_dr5hn.py`，在 `run_pipeline.py` 的 `--stages` 中去掉 `osm`（如 `--stages init-import,cldr,sitelinks,evidence,transliterate,resolve,export`；若需严格规避 `CC BY-SA` 亦可同时去掉 `evidence`），并在本地 `config.json` 的 `default_source_priority` 中移除 `"dr5hn"` 与 `"osm"`。
  2. 使用无传染工具补齐关联键、标准编码与多语种译名：依次运行 `enrich_concordances.py enrich-ids --geonames-all data/geonames/allCountries.txt --resolve-wd-from-gn --search-wikidata`（`CC-BY 4.0` + `CC0` 空间与名称匹配）、`enrich_wikidata_standards.py`（`CC0` 提取 `P300` `ISO 3166-2` 等 40+ 标准编码）、`fetch_concordance_i18n.py --alternate-names data/geonames/alternateNamesV2.txt --refresh-sitelinks`（含 `P36` 驻地与 `P138` 得名回溯）、`enrich_zhhk_opencc.py`（Apache-2.0 OpenCC `s2hk` 补齐港繁缺口）以及 `transliterator.py`。（未导入 `dr5hn_places` 时，`fetch_wikipedia_places.py --backfill-from-wikidata` 亦会自动直接拉取 Wikidata `P625` `CC0` 坐标。）
  3. 若已有 `terrabound_i18n.db` 曾导入过 `osm` 或 `dr5hn`，可执行 `DELETE FROM translations WHERE source_code IN ('osm', 'dr5hn'); DELETE FROM entity_identifiers WHERE provenance = 'osm'; DROP TABLE IF EXISTS dr5hn_places;` 清理后重跑 `transliterator.py`、`enrich_zhhk_opencc.py`、`db_manager.py resolve` 与 `db_manager.py export`。完整许可证对照表见 [`data/PROVENANCE.zh.md`](../provenance-license/)。

---

## 3. 全部 14 个脚本功能与完整参数说明

### 3.1 `run_pipeline.py` —— SQLite 流水线总控编排器

按指定阶段顺序调用各子脚本，并将运行记录写入 `pipeline_runs` 表。

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--db <PATH>` | `data/i18n_work/terrabound_i18n.db` | SQLite 多语言数仓文件路径 |
| `--input <PATH>` | `temp/stitched_global_latest.geojson` | 输入的 Schema 1 GeoJSON 文件 |
| `--output <DIR>` | `data/i18n` | 导出运行时 `<lang>.json` 语言包目录 |
| `--alternate-names <PATH>` | `data/geonames/alternateNamesV2.txt` | 传给 `sitelinks` 阶段的离线 GeoNames 多语言表路径（存在时自动启用） |
| `--geonames-all <PATH>` | `data/geonames/allCountries.txt` | 传给 `enrich-ids` 阶段的离线 GeoNames 全量表（`CC-BY 4.0`，存在时自动启用） |
| `--stages <LIST>` | `transliterate,opencc,resolve,export` | 逗号分隔的阶段列表，合法阶段名：`init-import`、`cldr`、`enrich-ids`、`wikidata-standards`、`sitelinks`、`dr5hn`、`osm`、`evidence`、`transliterate`、`opencc`、`resolve`、`export`（传入未知阶段名会立即抛 `ValueError`） |
| `--enable-osm` / `--disable-osm` | `source_switches.osm`（`false`） | 开关可选 ODbL-1.0 `osm` 采集、裁决与标识符导出 |
| `--enable-dr5hn` / `--disable-dr5hn` | `source_switches.dr5hn`（`false`） | 开关可选 ODbL-1.0 `dr5hn`（CSC-DB）采集与裁决 |
| `--import-caches-dir <DIR>` | 无 | `init-import` 阶段可选导入的已有 `data/i18n_work/*.json` 缓存目录 |
| `--evidence-countries <ISO2,...>` | 全部国家 | 透传给 `evidence_enricher.py` 的国家过滤列表 |
| `--search-entities` | `false` | 在 `evidence` 阶段开启逐实体维基全文搜索兜底 |
| `--workers <N>` | `8` | 透传给 `evidence_enricher.py` 的并发线程数 |

---

### 3.2 `db_manager.py` —— SQLite 多语言数仓管理工具

直接操作 `terrabound_i18n.db`。全局参数（置于子命令之前）：`--db <PATH>`（默认 `data/i18n_work/terrabound_i18n.db`）、`--config <PATH>`（默认 `i18n/config.json`）、`--enable-osm` / `--disable-osm`、`--enable-dr5hn` / `--disable-dr5hn`。

| 子命令与参数 | 功能说明 |
| --- | --- |
| `init-import --input <GEOJSON> [--import-caches-dir <DIR>]` | 初始化表结构、导入 Schema 1 实体与 WOF 名称，可选导入已有 JSON 缓存并计算初始 `resolved_names` |
| `resolve` | 仅在已启用数据源集合上重算全量 `resolved_names`、多源一致 `is_verified` 标记与 `has_conflict` 冲突状态 |
| `purge-disabled` | 从 SQLite 数仓中物理删除当前已关闭的 ODbL 来源记录/表（`osm` / `dr5hn`）并自动重算裁决结果 |
| `export [--output <DIR>]` | 导出运行时 `<lang>.json`、`entities_index.json`、`coverage_report.json`、`conflicts_report.json` 与 `manifest.json`（默认 `data/i18n`） |
| `override --id <STABLE_ID> --lang <CODE> --value <TEXT> [--reason <STR>] [--reviewer <STR>]` | 写入可审计的人工译名覆盖记录并自动重算裁决结果 |
| `query [--id <SID> \| --iso <CODE> \| --wd <QID> \| --gn <ID> \| --name <SUBSTR>] [--limit <N>]` | 按实体 ID、ISO 码、Wikidata QID、GeoNames ID 或名称子串查询全部权威编号与各语言裁决详情（`--limit` 默认 `10`） |

---

### 3.3 `i18n_builder.py` —— JSON 直出语言包构建器

直接从 Schema 1 GeoJSON 与可选 JSON 缓存生成带 SHA-256 `manifest.json` 的不可变语言包目录（目标 `--output` 目录不可预先存在）。

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--root <DIR>` | 仓库根目录 | 解析默认输入与缓存路径的根目录 |
| `--output <DIR>` | `<root>/data/i18n` | 新建输出目录（若已存在则抛 `FileExistsError`） |
| `--input <PATH>` | `<root>/data/stitched_global_l2.geojson` | 输入 Schema 1 GeoJSON |
| `--config <PATH>` | `i18n/config.json` | 多语言配置 JSON |
| `--concordances <PATH>` | `<root>/data/i18n_work/concordances_i18n.json` | 可选 CLDR/Wikidata/GeoNames 主缓存 |
| `--enrichment <PATH>` | `<root>/data/i18n_work/concordance_enrichment.json` | 可选 `wd`/`gn` 补齐映射表 |
| `--evidence <PATH>` | `<root>/data/i18n_work/evidence_translations.json` | 可选网页/维基证据译名账本 |
| `--osm <PATH>` | `<root>/data/i18n_work/osm_i18n.json` | 可选 OSM 多语言标签缓存 |
| `--transliterations <PATH>` | `<root>/data/i18n_work/transliterations_i18n.json` | 可选确定性音译结果 JSON |

---

### 3.4 `prepare_release_languages.py` —— 绑定已编译 FGB 的发布词典生成器

扫描已编译 `.fgb`（或 `.geojson`）中的精确行政单元 `stable_id` 集合，关联原始 WOF SQLite 数据库（兼容标准 `geojson` 表与 `originals` 表）中的多语言名称与关联键，调用 `i18n_builder.py` 生成语言包，并写入 `release_matrix.py` 所需的 `dataset-binding.json`（绑定 `dataset_sha256`）。

| 参数 | 必填 | 功能说明 |
| --- | --- | --- |
| `--data <PATH>` | 是 | 待绑定的 `.fgb`（或 `.geojson`）数据集路径 |
| `--raw-records <PATH>` | 是 | 提供上游多语言标签与 `wd:id`/`gn:id` 的 WOF SQLite `.db` 文件路径 |
| `--output <DIR>` | 是 | 新建语言包输出目录（同时在同级生成 `<output>-names-input.geojson`） |

---

### 3.5 `enrich_concordances.py` —— CLDR 采集、外部编号补齐与语言包查询工具

包含三个子命令（`cldr`、`enrich-ids`、`query`）：

- **`cldr`**：拉取 Unicode CLDR 国别名称（`adm0`）与一级区划名称（`ISO 3166-2`）并同步至 JSON 与可选 SQLite 数仓。
  - 参数：`--config <PATH>`、`--db <PATH>`、`--output <PATH>`（`data/i18n_work/concordances_i18n.json`）、`--cache-dir <DIR>`（`temp/cldr_cache`）、`--refresh`（强制刷新本地缓存）。
- **`enrich-ids`**：结合离线 GeoNames `allCountries.txt`（名称+质心距离）与 Wikidata SPARQL/搜索接口补齐缺失的 `gn:id`、`wd:id` 与 `iso3`。
  - 参数：`--input <GEOJSON>`（必填）、`--db <PATH>`、`--output <PATH>`（`data/i18n_work/concordance_enrichment.json`）、`--geonames-all <TXT>`、`--max-distance-km <FLOAT>`（`50.0`）、`--resolve-countries`、`--resolve-wd-from-gn`、`--search-wikidata`、`--countries <ISO2,...>`、`--levels <LIST>`、`--limit <N>`（`0` 表示不限）。
- **`query`**：跨导出的 `<lang>.json` 语言包检索实体译名与层级路径。
  - 参数：`--packs-dir <DIR>`（`data/i18n`）、`--config <PATH>`、`--enrichment <PATH>`、`--id <STABLE_ID>`、`--name <SUBSTR>`、`--country <ISO2>`、`--langs <LIST>`、`--limit <N>`（`10`）。

---

### 3.6 `fetch_concordance_i18n.py` —— Wikidata 与 GeoNames 权威译名拉取器

批量拉取 Wikidata `labels`、`sitelinks` 及 `P1566`/`P300`/`P298` 声明，扫描离线 `alternateNamesV2.txt`，并支持可选 GeoNames REST API 兜底。

| 参数 / 环境变量 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--config <PATH>` | `i18n/config.json` | 多语言配置 JSON |
| `--db <PATH>` | `data/i18n_work/terrabound_i18n.db` | 可选 SQLite 数仓路径（文件存在时自动同步写入） |
| `--input <PATH>` | `data/stitched_global_l2.geojson` | 输入 Schema 1 GeoJSON |
| `--output <PATH>` | `data/i18n_work/concordances_i18n.json` | 输出权威译名缓存 JSON |
| `--enrichment <PATH>` | `data/i18n_work/concordance_enrichment.json` | 可选 `wd`/`gn` 补齐映射表 |
| `--alternate-names <PATH>` | 无 | 离线 GeoNames `alternateNamesV2.txt` 文件路径 |
| `--geonames-username <USER>` | `$GEONAMES_USERNAME` | 可选 GeoNames 在线 API 用户名 |
| `--countries <ISO2,...>` | 全部国家 | 可选逗号分隔的 ISO2 国家过滤列表 |
| `--skip-wikidata` | `false` | 跳过在线请求 Wikidata API |
| `--refresh-sitelinks` | `false` | 补拉维基链接及同名驻地（`P36`/`P138`）译名回溯 |

---

### 3.7 `enrich_wikidata_standards.py` —— 国际与各国标准行政编码扩充器

针对 `terrabound_i18n.db` 中的全部 `wd` QID，批量拉取 40 余种国际/国家标准区划编码（ISO 3166-1/2、HASC、NUTS、LAU、FIPS、日本 JIS、法国 INSEE、德国 AGS、英国 GSS、俄罗斯 OKTMO、巴西 IBGE 等）写入 `entity_identifiers` 表。
- 参数：`--db <PATH>`（`data/i18n_work/terrabound_i18n.db`）、`--cache <PATH>`（`data/i18n_work/wikidata_standards_cache.json`）、`--workers <N>`（`8`）、`--batch-size <N>`（`50`）。

---

### 3.8 `osm_enricher.py` —— OpenStreetMap 多语言标签采集器

通过 Overpass API 批量查询行政关系标签（`name:<lang>`、`ISO3166-2`），并支持通过 Nominatim 补充无 `wd:id` 实体。
- 参数：`--input <GEOJSON>`（必填）、`--config <PATH>`、`--db <PATH>`、`--enrichment <PATH>`、`--output <PATH>`（`data/i18n_work/osm_i18n.json`）、`--countries <ISO2,...>`、`--batch-size <N>`（`60`）、`--max-batches <N>`（`0` 为全部）、`--nominatim-missing`、`--nominatim-limit <N>`（`200`）。

---

### 3.9 `fetch_wikipedia_places.py` —— 维基百科行政分类与跨语言词条遍历器

按国家遍历维基百科下辖行政分类（自动跟进 `colimit=max` / `lllimit=max` 全量 `continue` 分页），提取坐标、邮编、区号与跨语言词条名，通过 Wikidata QID、`STRtree` 空间落点或国别唯一核心地名关联实体并写入 `source_code = 'wikipedia'`。
- 参数：`--db <PATH>`、`--config <PATH>`、`--geojson <PATH>`（`temp/stitched_global_latest.geojson`）、`--cache <PATH>`（`data/i18n_work/wikipedia_places_cache.json`）、`--countries <ISO2,...>`、`--max-depth <N>`（`2`）、`--max-pages-per-country <N>`（`300`）、`--workers <N>`（`8`）、`--from-cache`、`--backfill-from-wikidata`（按已有 Wikidata QID 批量补拉缺失的 `P625` 坐标与被截断的跨语言词条名）、`--only-missing-territories`。

---

### 3.10 `ingest_dr5hn.py` —— `dr5hn` 全球国家省市县库导入器

将本地 `data/dr5hn/` 下的 `countries.json`、`states.json`、`counties.json`、`countries+states+cities.json` 导入 `terrabound_i18n.db`（`source_code = 'dr5hn'`），按 ISO 码、QID 或空间包含匹配实体。
- 参数：`--db <PATH>`、`--config <PATH>`、`--geojson <PATH>`、`--dr5hn-dir <DIR>`（`data/dr5hn`）。

---

### 3.11 `evidence_enricher.py` —— 零幻觉网页证据译名抽取器

从省级维基列表表格、跨语言模板（`{{le}}`、`{{ill}}`、`{{tsl}}`）及中文原生地区词转换（`variant=zh-cn` / `zh-hk`）中抽取双语对照地名，强制执行“译名必须作为原文子串出现”的程序化核验并记录 `evidence_url` 与 `evidence_quote`。
- 参数：`--input <GEOJSON>`（必填）、`--config <PATH>`、`--db <PATH>`、`--concordances <PATH>`、`--enrichment <PATH>`、`--output <PATH>`（`data/i18n_work/evidence_translations.json`）、`--countries <ISO2,...>`、`--langs <LIST>`、`--workers <N>`（`8`）、`--search-entities`、`--max-entity-searches <N>`（`50`），以及可选自由文本段落 LLM 辅助抽取参数（`--enable-llm`、`--llm-base-url`、`--llm-api-key` 或环境变量 `$LLM_API_KEY`/`$OPENAI_API_KEY`、`--llm-model`）。

---

### 3.12 `transliterator.py` —— 确定性语言学音译兜底引擎

仅为所有权威来源均未命中（仍处于 `english_fallback` / `local_fallback`）的 `(entity, lang)` 生成带精确规则编号（`rule` + `input`）的标准音译。当 `--db` 存在且未传 `--input` 时直接读写 SQLite 数仓；传入 `--input` 时输出 `transliterations_i18n.json`。
- 参数：`--config <PATH>`、`--db <PATH>`、`--input <GEOJSON>`、`--concordances <PATH>`、`--enrichment <PATH>`、`--evidence <PATH>`、`--osm <PATH>`、`--output <PATH>`（`data/i18n_work/transliterations_i18n.json`）、`--langs <LIST>`。

---

### 3.13 `enrich_zhhk_opencc.py` —— 繁体中文（`zh-hk`）OpenCC 转换增强脚本

可选辅助脚本（需额外安装 `pip install opencc` 或 `opencc-python-reimplemented`）：将 `terrabound_i18n.db` 中仍回退至音译/英文的 `zh-hk` 词条，基于已核验的简体中文权威名通过 OpenCC `s2hk` 转换为香港繁体（记录 `rule_id = 'opencc_s2hk'`）。
- 参数：`--db <PATH>`（`data/i18n_work/terrabound_i18n.db`）、`--config <PATH>`（`i18n/config.json`）。

---

### 3.14 `apply_resolved_names.py` —— 将数仓审定中英文名回写至 GeoJSON

将 `terrabound_i18n.db`（`resolved_names` 表）中审定后的 `zh` 与 `en` 名称原子注入 Schema 1 GeoJSON，或通过 `--lod-dir` 直接原位刷新已编译的 `boundaries_l0.fgb`–`boundaries.fgb` 内置名称与名称索引（无需重跑耗时拓扑简化）。
- 参数：`--db <PATH>`（`data/i18n_work/terrabound_i18n.db`）、`--input <GEOJSON>`、`--output <GEOJSON>`、`--lod-dir <DIR>`（秒级原位刷新 FGB 内置中英文名）。
