---
title: "ADM0 Country Metadata (adm0_meta.json)"
description: "Locale-invariant adm0 metadata sidecar design, GeoNames builder script CLI, Schema 1 specification, and frontend/backend integration examples."
weight: 35
---

TerraBound separates **multi-language administrative names** ([`<lang>.json`](../i18n-dictionaries/)) from **locale-invariant country/territory metadata** (`data/meta/adm0_meta.json`). Both files share the exact same `stable_id` keys (`COUNTRY_<CODE>`), enabling $O(1)$ lookups at the application layer.

---

## 1. Design Rationale & Decoupling Principles

- **Zero Duplication**: ISO codes, E.164 calling codes, currencies, postal regexes, and flag identifiers are language-independent; keeping them in a sidecar avoids duplicating static metadata 10x across all language packs.
- **Preserves Core Engine Performance**: Rust `terrabound-core` ([`language.rs`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-core/src/language.rs)) strictly validates `schema_version == 1` and parses only the `adm0`–`adm4` name tree. Leaving extra business fields out keeps reverse-geocoding memory usage and load latency unaffected.
- **Independent Cache Lifecycles**: Translation updates and calling-code/postal-rule updates evolve independently; frontends can cache `adm0_meta.json` (~77 KB raw, ~15 KB gzipped) aggressively.
- **No External Image Dependencies**: Flags are stored as Unicode Regional Indicator Symbols (`flag_emoji`) alongside `iso2`, letting applications map local SVG sprites (`flags/{iso2}.svg`) without third-party CDN fragility or CSP issues.

---

## 2. Builder Script (`TerraBound-Data/i18n/build_adm0_meta.py`)

### 2.1 Upstream Sources & Licensing

- **Primary Source**: [GeoNames `countryInfo.txt`](https://download.geonames.org/export/dump/countryInfo.txt), licensed under **CC BY 4.0** (zero ODbL contagion; see [Provenance & License Matrix](../provenance-license/)).
- **Supplemental Normalization**: ITU-T E.164 calling-code fallbacks and Unicode Regional Indicator Symbol flag generation.

### 2.2 CLI Usage

Script location: [`TerraBound-Data/i18n/build_adm0_meta.py`](https://github.com/TerraGroups/TerraBound-Data/blob/main/i18n/build_adm0_meta.py)

```bash
# Run from the TerraBound-Data repository root:
# 1. Default online build: fetches GeoNames countryInfo.txt and writes data/meta/adm0_meta.json
python i18n/build_adm0_meta.py

# 2. Offline / custom output build from a local countryInfo.txt copy
python i18n/build_adm0_meta.py --input-file path/to/countryInfo.txt --output data/meta/adm0_meta.json
```

**CLI Options**:

| Option | Default | Description |
| :--- | :--- | :--- |
| `--output` | `data/meta/adm0_meta.json` | Output JSON file path (parent directories are created automatically) |
| `--input-file` | `None` | Optional local `countryInfo.txt` file path; downloads upstream when omitted |

### 2.3 Built-in Normalization & Data Hygiene Rules

1. **ITU-T E.164 Calling-Code Fallbacks**: Populates territories missing calling codes in `countryInfo.txt`:
   - `XK` (Kosovo): `+383`, `AQ` (Antarctica): `+672`, `BV` (Bouvet Island): `+47`, `GS` (South Georgia & South Sandwich Islands): `+500`, `HM` (Heard & McDonald Islands): `+672`, `TF` (French Southern Territories): `+262`, `UM` (U.S. Minor Outlying Islands): `+1`, `PN` (Pitcairn Islands): `+64`.
2. **NANP Multi-Area-Code Normalization**: When a territory lists multiple `+1-xxx` codes (e.g., `COUNTRY_DO` has `["+1-809", "+1-829"]`), `calling_code` is normalized to `"+1"` while the full list is preserved in the optional `calling_codes` array.
3. **Real-World Postal Code Corrections**: `COUNTRY_HK` (Hong Kong) and `COUNTRY_MO` (Macau) do not use postal codes; both `postal_format` and `postal_regex` are set to `null`.
4. **TerraBound / WOF Legacy & Synthetic `stable_id` Compatibility**:
   - Aliases: `COUNTRY_KO` (aliases canonical `XK` Kosovo metadata) and `COUNTRY_XZ` (aliases canonical `CC` Cocos (Keeling) Islands metadata).
   - Non-ISO WOF synthetic entries: `COUNTRY_UN` (United Nations, `🇺🇳`), `COUNTRY_XS` (Somaliland, `+252`), `COUNTRY_XX` (Siachen Glacier), and `COUNTRY_XY` (Ashmore and Cartier Islands, `+61`), where `iso2` is `null`.
5. **Regex Compile Verification**: Every non-null `postal_regex` is validated via Python `re.compile`; invalid patterns are discarded as `null`.

---

## 3. Data Schema (Schema 1)

### 3.1 Top-Level Fields

| Field | Type | Example | Description |
| :--- | :--- | :--- | :--- |
| `schema_version` | `integer` | `1` | Data structure version aligned with TerraBound Schema 1 |
| `identity_schema` | `integer` | `1` | Identity schema version aligned with `COUNTRY_*` `stable_id` keys |
| `source` | `string` | `"GeoNames countryInfo.txt (CC BY 4.0) + ITU-T E.164"` | Upstream data attribution |
| `license` | `string` | `"CC-BY-4.0"` | Metadata artifact license identifier |
| `adm0` | `object` | `{ "COUNTRY_CN": { ... } }` | Map of `stable_id` -> country/territory metadata object (258 entries) |

### 3.2 Entry Fields (`adm0.<stable_id>`)

| Field | Type | Nullable | Description | Example |
| :--- | :--- | :---: | :--- | :--- |
| `iso2` | `string \| null` | Yes | Two-letter uppercase code (canonical ISO code on aliases; `null` on non-ISO WOF synthetic entries `COUNTRY_UN`/`COUNTRY_XS`/`COUNTRY_XX`/`COUNTRY_XY`) | `"CN"` |
| `iso3` | `string \| null` | Yes | ISO 3166-1 alpha-3 three-letter code | `"CHN"` |
| `iso_numeric` | `string \| null` | Yes | Zero-padded 3-digit ISO numeric code (`null` if unassigned) | `"156"` |
| `calling_code` | `string \| null` | Yes | Primary E.164 international dialing code | `"+86"` |
| `calling_codes` | `string[]` *(optional)* | — | Present only when multiple dialing codes apply | `["+1-809", "+1-829"]` |
| `flag_emoji` | `string \| null` | Yes | Unicode Regional Indicator flag derived from `iso2` | `"🇨🇳"` |
| `currency` | `string \| null` | Yes | ISO 4217 currency code (`null` for `COUNTRY_AQ`) | `"CNY"` |
| `continent` | `string \| null` | Yes | Two-letter continent code (`AF`/`AN`/`AS`/`EU`/`NA`/`OC`/`SA`) | `"AS"` |
| `tld` | `string \| null` | Yes | Lowercase country-code top-level domain with leading dot | `".cn"` |
| `postal_format` | `string \| null` | Yes | Human-readable postal mask (`#` = digit, `@` = letter) | `"######"` |
| `postal_regex` | `string \| null` | Yes | Compile-checked postal validation regex | `"^(\\d{6})$"` |

### 3.3 Sample Output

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

## 4. Integration Examples

### 4.1 Frontend TypeScript: Cascading Selector & Postal Code Validation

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

// 1. Join en.json / zh.json with adm0_meta.json by stable_id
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

// 2. Validate a postal code using adm0_meta.json
export function validatePostalCode(
  stableId: string,
  postalCode: string,
  metaFile: Adm0MetaFile,
): boolean {
  const regexStr = metaFile.adm0[stableId]?.postal_regex;
  if (!regexStr) return true; // e.g., COUNTRY_HK / COUNTRY_MO have no postal code
  return new RegExp(regexStr).test(postalCode.trim());
}
```

### 4.2 Backend Python: Calling Code Lookup & Postal Validation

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
