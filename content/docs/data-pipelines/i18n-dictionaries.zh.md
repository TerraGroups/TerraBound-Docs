---
title: "多语言词典构建（i18n）"
description: "配置驱动与 SQLite 数仓化多语言词典流水线、来源优先级、音译回退与商业宽松数据源构建。"
weight: 30
---

本目录提供一套**配置驱动、全流程可追溯**的多语言行政区划词典构建、多源补全、交叉核验与导出工具链（统一受 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 控制）。空间数据（`.fgb`）仅保留几何与基础 `zh`/`en`/`local` 名称，完整多语言词典发布为按 `stable_id` 索引的 `<lang>.json` 层级树文件，同时附带反向编号索引 `entities_index.json`、覆盖率报告 `coverage_report.json`、冲突账本 `conflicts_report.json` 及 SHA-256 校验清单 `manifest.json`。

> **国家/地区静态基础元数据**：与具体语言无关的国家级属性（ISO 3166-1 alpha-2/alpha-3/numeric、电话区号、货币代码、国旗 Emoji、邮编正则及 `stable_id` 关联键）独立维护在 [`adm0_meta.json`](../adm0-metadata/)，不冗余写入各 `<lang>.json` 语言包。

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
适合全球多源融合场景（汇聚 CLDR、GeoNames 编号补齐、Wikidata 标签与标准代码、Wikipedia、WOF、确定性音译、OpenCC `s2hk` 与人工审核，统一通过 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 配置）。中间 SQLite 数仓与采集缓存统一存放于 `data/i18n_work/`，最终导出的运行时 `<lang>.json` 语言包存放于 `data/i18n/`：

```bash
# 全流程商业宽松版构建
python -u i18n/run_pipeline.py \
  --db data/i18n_work/terrabound_i18n.db \
  --input data/stitched_global_l2.geojson \
  --stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,evidence,transliterate,opencc,resolve,export \
  --output data/i18n
```

可选前置回写：在编译 `.fgb` / LOD 之前，可运行 [`apply_resolved_names.py`](#312-apply_resolved_namespy--将数仓审定中英文名回写至-geojson) 将数仓审定的高质量 `zh`/`en` 名称回写至 Schema 1 GeoJSON 内置字段。

---

## 2. 配置文件与回退优先级（`i18n/config.json`）

对任意 `(stable_id, lang)`，`i18n_builder.py` 与 `db_manager.py` 均严格按以下顺序裁决名称：
1. **人工覆盖**（`config.json` 中的 `overrides` 或 SQLite `manual_overrides` 表）。
2. **配置的 `source_priority`**（默认取 [`config.json`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/config.json) 的 `default_source_priority`）：
   `["cldr", "wikidata", "wikipedia", "wikidata_sitelink", "geonames", "wof", "web_evidence", "transliteration"]`
   所有候选译名均须通过目标语言的 `require_non_ascii` 与 `script_regex` 字符集校验。
3. **兜底回退**：`english_fallback`（记录 `language = "en"`）→ `local_fallback`（记录 `language = "local"`）。

> **环境变量与密钥安全说明**：联网采集脚本自动读取 `HTTP_PROXY` / `HTTPS_PROXY` 代理环境变量；可选外部凭据（如 GeoNames API 的 `GEONAMES_USERNAME`，或开启 `evidence_enricher.py --enable-llm` 时的 `LLM_API_KEY` / `OPENAI_API_KEY`）均通过环境变量或命令行参数传入，请勿将任何凭据写入配置文件提交。

### 2.1 上游数据源许可合规与严格无 Share-Alike 构建

- **全宽松主干数据源**：多语言核心阶段全部基于宽松或仅需署名的开放许可数据源：**Unicode CLDR**（`Unicode License v3`）、**Wikidata**（`CC0 1.0` 多语种标签、跨语言链接标题及 `P300`/`P625`/标准代码声明）、**GeoNames**（`CC-BY 4.0` `allCountries.txt` 与 `alternateNamesV2.txt`）、**Who's On First**（`CC0 1.0` / `CC-BY 4.0`）、**OpenCC `s2hk`**（`Apache-2.0`）以及确定性音译规则（`MIT`）。
- **极致零 Share-Alike 选项**：`fetch_wikipedia_places.py` / `evidence_enricher.py` 抽取的维基百科正文/表格受 `CC BY-SA 4.0` 约束（注：Wikidata 标签与 sitelink 标题指针仍为 `CC0 1.0`）。若法务要求严格剔除任何 Share-Alike 文本证据，只需在 `run_pipeline.py` 的 `--stages` 中省略 `evidence`（`--stages init-import,cldr,enrich-ids,wikidata-standards,sitelinks,transliterate,opencc,resolve,export`）即可。完整许可证对照表见 [`data/PROVENANCE.zh.md`](../provenance-license/)。

---

## 3. 全部 12 个脚本功能与完整参数说明

### 3.1 `run_pipeline.py` —— SQLite 流水线总控编排器

按指定阶段顺序调用各子脚本，并将运行记录写入 `pipeline_runs` 表。

| 参数 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--db <PATH>` | `data/i18n_work/terrabound_i18n.db` | SQLite 多语言数仓文件路径 |
| `--input <PATH>` | `temp/stitched_global_latest.geojson` | 输入的 Schema 1 GeoJSON 文件 |
| `--output <DIR>` | `data/i18n` | 导出运行时 `<lang>.json` 语言包目录 |
| `--alternate-names <PATH>` | `data/geonames/alternateNamesV2.txt` | 传给 `sitelinks` 阶段的离线 GeoNames 多语言表路径（存在时自动启用） |
| `--geonames-all <PATH>` | `data/geonames/allCountries.txt` | 传给 `enrich-ids` 阶段的离线 GeoNames 全量表（`CC-BY 4.0`，存在时自动启用） |
| `--stages <LIST>` | `transliterate,opencc,resolve,export` | 逗号分隔的阶段列表，合法阶段名：`init-import`、`cldr`、`enrich-ids`、`wikidata-standards`、`sitelinks`、`evidence`、`transliterate`、`opencc`、`resolve`、`export`（传入未知阶段名会立即抛 `ValueError`） |
| `--import-caches-dir <DIR>` | 无 | `init-import` 阶段可选导入的已有 `data/i18n_work/*.json` 缓存目录 |
| `--evidence-countries <ISO2,...>` | 全部国家 | 透传给 `evidence_enricher.py` 的国家过滤列表 |
| `--search-entities` | `false` | 在 `evidence` 阶段开启逐实体维基全文搜索兜底 |
| `--workers <N>` | `8` | 透传给 `evidence_enricher.py` 的并发线程数 |

---

### 3.2 `db_manager.py` —— SQLite 多语言数仓管理工具

直接操作 `terrabound_i18n.db`。全局参数（置于子命令之前）：`--db <PATH>`（默认 `data/i18n_work/terrabound_i18n.db`）、`--config <PATH>`（默认 `i18n/config.json`）。

| 子命令与参数 | 功能说明 |
| --- | --- |
| `init-import --input <GEOJSON> [--import-caches-dir <DIR>]` | 初始化表结构、导入 Schema 1 实体与 WOF 名称，可选导入已有 JSON 缓存并计算初始 `resolved_names` |
| `resolve` | 重算全量 `resolved_names`、多源一致 `is_verified` 标记与 `has_conflict` 冲突状态 |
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

### 3.8 `fetch_wikipedia_places.py` —— 维基百科行政分类与跨语言词条遍历器

按国家遍历维基百科下辖行政分类（自动跟进 `colimit=max` / `lllimit=max` 全量 `continue` 分页），提取坐标、邮编、区号与跨语言词条名，通过 Wikidata QID、`STRtree` 空间落点或国别唯一核心地名关联实体并写入 `source_code = 'wikipedia'`。
- 参数：`--db <PATH>`、`--config <PATH>`、`--geojson <PATH>`（`temp/stitched_global_latest.geojson`）、`--cache <PATH>`（`data/i18n_work/wikipedia_places_cache.json`）、`--countries <ISO2,...>`、`--max-depth <N>`（`2`）、`--max-pages-per-country <N>`（`300`）、`--workers <N>`（`8`）、`--from-cache`、`--backfill-from-wikidata`（按已有 Wikidata QID 批量补拉缺失的 `P625` 坐标与被截断的跨语言词条名）、`--geonames-all <TXT>`（`data/geonames/allCountries.txt`）、`--only-missing-territories`。

---

### 3.9 `evidence_enricher.py` —— 零幻觉网页证据译名抽取器

从省级维基列表表格、跨语言模板（`{{le}}`、`{{ill}}`、`{{tsl}}`）及中文原生地区词转换（`variant=zh-cn` / `zh-hk`）中抽取双语对照地名，强制执行“译名必须作为原文子串出现”的程序化核验并记录 `evidence_url` 与 `evidence_quote`。
- 参数：`--input <GEOJSON>`（必填）、`--config <PATH>`、`--db <PATH>`、`--concordances <PATH>`、`--enrichment <PATH>`、`--output <PATH>`（`data/i18n_work/evidence_translations.json`）、`--countries <ISO2,...>`、`--langs <LIST>`、`--workers <N>`（`8`）、`--search-entities`、`--max-entity-searches <N>`（`50`），以及可选自由文本段落 LLM 辅助抽取参数（`--enable-llm`、`--llm-base-url`、`--llm-api-key` 或环境变量 `$LLM_API_KEY`/`$OPENAI_API_KEY`、`--llm-model`）。

---

### 3.10 `transliterator.py` —— 确定性语言学音译兜底引擎

仅为所有权威来源均未命中（仍处于 `english_fallback` / `local_fallback`）的 `(entity, lang)` 生成带精确规则编号（`rule` + `input`）的标准音译。当 `--db` 存在且未传 `--input` 时直接读写 SQLite 数仓；传入 `--input` 时输出 `transliterations_i18n.json`。
- 参数：`--config <PATH>`、`--db <PATH>`、`--input <GEOJSON>`、`--concordances <PATH>`、`--enrichment <PATH>`、`--evidence <PATH>`、`--output <PATH>`（`data/i18n_work/transliterations_i18n.json`）、`--langs <LIST>`。

---

### 3.11 `enrich_zhhk_opencc.py` —— 繁体中文（`zh-hk`）OpenCC 转换增强脚本

可选辅助脚本（需额外安装 `pip install opencc` 或 `opencc-python-reimplemented`）：将 `terrabound_i18n.db` 中仍回退至音译/英文的 `zh-hk` 词条，基于已核验的简体中文权威名通过 OpenCC `s2hk` 转换为香港繁体（记录 `rule_id = 'opencc_s2hk'`）。
- 参数：`--db <PATH>`（`data/i18n_work/terrabound_i18n.db`）、`--config <PATH>`（`i18n/config.json`）。

---

### 3.12 `apply_resolved_names.py` —— 将数仓审定中英文名回写至 GeoJSON

将 `terrabound_i18n.db`（`resolved_names` 表）中审定后的 `zh` 与 `en` 名称原子注入 Schema 1 GeoJSON，或通过 `--lod-dir` 直接原位刷新已编译的 `boundaries_l0.fgb`–`boundaries.fgb` 内置名称与名称索引（无需重跑耗时拓扑简化）。
- 参数：`--db <PATH>`（`data/i18n_work/terrabound_i18n.db`）、`--input <GEOJSON>`、`--output <GEOJSON>`、`--lod-dir <DIR>`（秒级原位刷新 FGB 内置中英文名）。
