---
title: "国家级基础元数据（adm0_meta.json）"
description: "语言无关的 adm0 国家/地区元数据伴随文件设计、GeoNames 构建脚本用法、Schema 1 规范与前后端接入示例。"
weight: 35
---

TerraBound 将**行政区划多语言译名**（[`<lang>.json`](../i18n-dictionaries/)）与**国家级基础元数据**（`data/meta/adm0_meta.json`）解耦存储，通过相同的 `stable_id`（`COUNTRY_<CODE>`）在应用层进行 $O(1)$ 关联。

---

## 1. 设计定位与解耦原则

- **零冗余存储**：ISO 编码、国际电话区号、货币码、邮编校验正则及国旗标识与具体语种无关，独立存放可避免在 10+ 份语言包中重复存储 10 倍静态字段。
- **不侵入核心引擎**：Rust `terrabound-core`（[`language.rs`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-core/src/language.rs)）强校验语言包 `schema_version == 1` 与 `adm0`–`adm4` 名称树；独立元数据文件不会增加坐标反查引擎的内存占用与反序列化开销。
- **缓存生命周期分离**：地名译名修订与区号/邮编规则更新互不耦合，前端可对 `adm0_meta.json`（全量约 77 KB，Gzip 后约 15 KB）设置长期强缓存。
- **无第三方外链依赖**：国旗直接使用 Unicode 区域指示符（`flag_emoji`）或由业务方按 `iso2` 映射本地矢量图标，避免 CDN 外链失效、跨区访问慢或 CSP 拦截。

---

## 2. 构建脚本说明（`TerraBound-Data/i18n/build_adm0_meta.py`）

### 2.1 上游数据源与授权合规

- **主数据源**：[GeoNames `countryInfo.txt`](https://download.geonames.org/export/dump/countryInfo.txt)，采用 **CC BY 4.0** 许可（无 ODbL 传染性，详见[数据来源与许可合规](../provenance-license/)）。
- **辅助标准化源**：ITU-T E.164 国际电话区号补充表、Unicode 区域指示符旗帜编码。

### 2.2 命令行用法

脚本位于 [`TerraBound-Data/i18n/build_adm0_meta.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/build_adm0_meta.py)：

```bash
# 在 TerraBound-Data 仓库根目录执行：
# 1. 默认在线构建：自动拉取 GeoNames countryInfo.txt 并输出到 data/meta/adm0_meta.json
python i18n/build_adm0_meta.py

# 2. 离线 / 自定义路径构建：从本地 countryInfo.txt 读取并输出到指定路径
python i18n/build_adm0_meta.py --input-file path/to/countryInfo.txt --output data/meta/adm0_meta.json
```

**CLI 参数说明**：

| 参数 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `--output` | `data/meta/adm0_meta.json` | 输出 JSON 文件路径（自动创建父目录） |
| `--input-file` | `None` | 可选本地 `countryInfo.txt` 路径；未指定时自动在线下载 |

### 2.3 内置规范化与数据清洗规则

1. **ITU-T E.164 区号兜底**：为 `countryInfo.txt` 中缺失电话区号的地区补充标准 E.164 区号：
   - `XK`（科索沃）：`+383`、`AQ`（南极洲）：`+672`、`BV`（布韦岛）：`+47`、`GS`（南乔治亚和南桑威奇群岛）：`+500`、`HM`（赫德岛和麦克唐纳群岛）：`+672`、`TF`（法属南部领地）：`+262`、`UM`（美国本土外小岛屿）：`+1`、`PN`（皮特凯恩群岛）：`+64`。
2. **北美编号计划（NANP）多区号规范化**：针对同时列有多个 `+1-xxx` 区号的国家/地区（如多米尼加 `COUNTRY_DO` 为 `["+1-809", "+1-829"]`），主区号 `calling_code` 统一归一化为 `"+1"`，并在可选字段 `calling_codes` 中保留完整区号数组。
3. **现实邮编修正**：香港（`COUNTRY_HK`）与澳门（`COUNTRY_MO`）在实际寄递体系中不使用邮政编码，构建时自动将 `postal_format` 与 `postal_regex` 置为 `null`。
4. **TerraBound / WOF 历史与合成 `stable_id` 兼容**：
   - 别名键：`COUNTRY_KO`（映射至 `XK` 科索沃）、`COUNTRY_XZ`（映射至 `CC` 科科斯〔基林〕群岛）。
   - 非 ISO 合成实体：`COUNTRY_UN`（联合国，`🇺🇳`）、`COUNTRY_XS`（索马里兰，区号 `+252`）、`COUNTRY_XX`（锡亚琴冰川）、`COUNTRY_XY`（阿什莫尔和卡捷群岛，区号 `+61`），这类条目的 `iso2` 为 `null`。
5. **正则预编译校验**：所有非空 `postal_regex` 在写入前均经过 Python `re.compile` 校验，非法正则自动丢弃（置为 `null`）。

---

## 3. 数据结构规范（Schema 1）

### 3.1 顶层结构

| 字段名 | 类型 | 示例值 | 说明 |
| :--- | :--- | :--- | :--- |
| `schema_version` | `integer` | `1` | 数据结构版本号，与 TerraBound Schema 1 对齐 |
| `identity_schema` | `integer` | `1` | 身份标识规范版本号，对应 `COUNTRY_*` `stable_id` 体系 |
| `source` | `string` | `"GeoNames countryInfo.txt (CC BY 4.0) + ITU-T E.164"` | 数据来源声明 |
| `license` | `string` | `"CC-BY-4.0"` | 元数据产物授权协议标识 |
| `adm0` | `object` | `{ "COUNTRY_CN": { ... } }` | 以 `stable_id` 为键的国家/地区元数据字典（当前共 258 条） |

### 3.2 单条元数据 `adm0.<stable_id>` 字段定义

| 字段名 | 类型 | 可为 `null` | 说明 | 示例 |
| :--- | :--- | :---: | :--- | :--- |
| `iso2` | `string \| null` | 是 | 2 位字母国家/地区代码（大写；非 ISO 的 WOF 合成条目如 `COUNTRY_UN`/`COUNTRY_XS`/`COUNTRY_XX`/`COUNTRY_XY` 为 `null`） | `"CN"` |
| `iso3` | `string \| null` | 是 | ISO 3166-1 alpha-3 三位字母代码 | `"CHN"` |
| `iso_numeric` | `string \| null` | 是 | 三位补零 ISO 数字代码（无官方数字代码时为 `null`） | `"156"` |
| `calling_code` | `string \| null` | 是 | E.164 主国际电话区号 | `"+86"` |
| `calling_codes` | `string[]` *(可选)* | — | 当国家/地区存在多个区间区号时出现（仅 1 个区号时不输出该键） | `["+1-809", "+1-829"]` |
| `flag_emoji` | `string \| null` | 是 | 由 `iso2` 生成的 Unicode 旗帜 Emoji | `"🇨🇳"` |
| `currency` | `string \| null` | 是 | ISO 4217 货币代码（如南极洲 `COUNTRY_AQ` 为 `null`） | `"CNY"` |
| `continent` | `string \| null` | 是 | 两位大洲代码（`AF`/`AN`/`AS`/`EU`/`NA`/`OC`/`SA`） | `"AS"` |
| `tld` | `string \| null` | 是 | 国家及地区顶级域名（小写，带点号前缀） | `".cn"` |
| `postal_format` | `string \| null` | 是 | 人类可读的邮编掩码格式（`#` 表示数字，`@` 表示字母） | `"######"` |
| `postal_regex` | `string \| null` | 是 | 经过预编译校验的邮编正则表达式 | `"^(\\d{6})$"` |

### 3.3 产物示例片段

```json
{
  "schema_version": 1,
  "identity_schema": 1,
  "source": "GeoNames countryInfo.txt (CC BY 4.0) + ITU-T E.164",
  "license": "CC-BY-4.0",
  "adm0": {
    "COUNTRY_CN": {
      "iso2": "CN",
      "iso3": "CHN",
      "iso_numeric": "156",
      "calling_code": "+86",
      "flag_emoji": "🇨🇳",
      "currency": "CNY",
      "continent": "AS",
      "tld": ".cn",
      "postal_format": "######",
      "postal_regex": "^(\\d{6})$"
    },
    "COUNTRY_HK": {
      "iso2": "HK",
      "iso3": "HKG",
      "iso_numeric": "344",
      "calling_code": "+852",
      "flag_emoji": "🇭🇰",
      "currency": "HKD",
      "continent": "AS",
      "tld": ".hk",
      "postal_format": null,
      "postal_regex": null
    },
    "COUNTRY_DO": {
      "iso2": "DO",
      "iso3": "DOM",
      "iso_numeric": "214",
      "calling_code": "+1",
      "flag_emoji": "🇩🇴",
      "currency": "DOP",
      "continent": "NA",
      "tld": ".do",
      "postal_format": "#####",
      "postal_regex": "^(\\d{5})$",
      "calling_codes": [
        "+1-809",
        "+1-829"
      ]
    }
  }
}
```

---

## 4. 接入与使用示例

### 4.1 前端 TypeScript：与语言包合并构建级联选择器并校验邮编

```ts
interface Adm0MetaEntry {
  iso2: string | null;
  iso3: string | null;
  iso_numeric: string | null;
  calling_code: string | null;
  calling_codes?: string[];
  flag_emoji: string | null;
  currency: string | null;
  continent: string | null;
  tld: string | null;
  postal_format: string | null;
  postal_regex: string | null;
}

interface Adm0MetaFile {
  schema_version: number;
  identity_schema: number;
  adm0: Record<string, Adm0MetaEntry>;
}

const CHILD_KEYS = ['adm1', 'adm2', 'adm3', 'adm4'] as const;

function buildChildren(node: Record<string, any>): any[] {
  const result: any[] = [];
  for (const key of CHILD_KEYS) {
    const group = node[key];
    if (!group) continue;
    for (const [id, child] of Object.entries<any>(group)) {
      const sub = buildChildren(child);
      result.push({
        value: id,
        label: child.name,
        ...(sub.length ? { children: sub } : {}),
      });
    }
  }
  return result;
}

// 1. 关联 zh.json 与 adm0_meta.json 生成带国旗与区号的国家级选项
export function buildCountryCascaderOptions(
  langPack: { adm0: Record<string, any> },
  metaFile: Adm0MetaFile,
) {
  return Object.entries(langPack.adm0).map(([stableId, node]) => {
    const meta = metaFile.adm0[stableId];
    const flag = meta?.flag_emoji ?? '';
    const phone = meta?.calling_code ? ` (${meta.calling_code})` : '';
    const svgUrl = meta?.iso2 ? `/assets/flags/${meta.iso2.toLowerCase()}.svg` : undefined;
    const children = buildChildren(node);

    return {
      value: stableId,
      label: `${flag} ${node.name}${phone}`.trim(),
      meta,
      svgUrl,
      ...(children.length ? { children } : {}),
    };
  });
}

// 2. 地址表单提交时校验邮政编码
export function validatePostalCode(
  stableId: string,
  postalCode: string,
  metaFile: Adm0MetaFile,
): boolean {
  const regexStr = metaFile.adm0[stableId]?.postal_regex;
  if (!regexStr) return true; // 例如 COUNTRY_HK / COUNTRY_MO 无邮编
  return new RegExp(regexStr).test(postalCode.trim());
}
```

### 4.2 后端 Python：查询区号与校验邮编

```python
import json
import re
from pathlib import Path

meta_doc = json.loads(Path("data/meta/adm0_meta.json").read_text(encoding="utf-8"))
adm0_meta = meta_doc["adm0"]

def get_calling_code(stable_id: str) -> str | None:
    return (adm0_meta.get(stable_id) or {}).get("calling_code")

def is_valid_postal(stable_id: str, postal_code: str) -> bool:
    pattern = (adm0_meta.get(stable_id) or {}).get("postal_regex")
    if not pattern:
        return True
    return bool(re.match(pattern, postal_code.strip()))

print(get_calling_code("COUNTRY_CN"))          # "+86"
print(is_valid_postal("COUNTRY_CN", "430000")) # True
print(is_valid_postal("COUNTRY_HK", ""))       # True
```
