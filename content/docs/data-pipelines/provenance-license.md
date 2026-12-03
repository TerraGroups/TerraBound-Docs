---
title: "Data Provenance & Licensing"
description: "Upstream dataset provenance, permissive license matrix, prohibited Share-Alike/non-commercial terms, and required attributions."
weight: 40
---

The TerraBound engine source code, SDKs, and build tools are licensed under the [MIT License](https://github.com/TerraGroups/TerraBound/blob/main/LICENSE). Spatial boundary datasets and multi-language name dictionaries remain governed by their respective upstream data licenses; third-party real-world geographic datasets are not distributed in this source repository.

## Repository-Bundled Data

- [`data/sample/sample.geojson`](https://github.com/TerraGroups/TerraBound/blob/main/data/sample/sample.geojson): A synthetic square test polygon authored by project contributors under the MIT License. It is intended solely for unit testing and functional demonstrations and makes no real-world administrative coverage claims.

## Integrating External Datasets

When building real-world global or regional offline bundles via `etl/`, observe the following requirements:

1. **Coordinate Reference System (CRS)**: All inputs and outputs use WGS-84 (`EPSG:4326`) with `[longitude, latitude]` coordinate order. If a raw upstream dataset declares another CRS (such as `EPSG:4490`), reproject it explicitly to WGS-84 before ingestion.
2. **Provenance Ledger (`provenance.json`)**: Packaging an immutable release bundle with `TerraBound/tools/build/release.py pack` requires a `schema_version: 1` provenance manifest recording `id`, `version`, `acquired_from`, `sha256`, `crs`, `coverage`, and non-empty `license_materials` (local license attachment paths) for every upstream source. Reference fixture: `TerraBound/data/sample/provenance.json`.
3. **Compliance & Overlay Isolation**: When replacing global base polygons with national authoritative datasets for specific countries or regions, configure `mandatory_excluded_countries` together with `--policy-mask` to guarantee zero positive-area overlap between overseas base polygons and authoritative local overlays.

---

## Upstream Data License Matrix

> **Permissive-First Policy**: TerraBound's ETL and i18n pipelines enforce commercially permissive, non-Share-Alike upstream sources (`CC0`, `CC-BY 4.0`, `CC BY-IGO`, `Unicode License`, `Licence Ouverte / Etalab`, `Public Domain`), automatically rejecting `ODbL`, `CC BY-SA`, and non-commercial datasets (such as GADM).

| Tier | Upstream Source | Tool / Script in Repo | License | Commercial Use | Share-Alike ("Viral" on Data Bundle)? | Required Obligations When Distributing Data |
| --- | --- | --- | --- | :---: | :---: | --- |
| **Permissive / Attribution-Only** | **Who's On First (`whosonfirst-data-admin-*`)** | `downloader.py`, `stitcher.py`, `prepare_release_languages.py` | **CC0 1.0** (WOF scaffold/edits) + **CC-BY 4.0 / CC0** per `src:geom` (`whosonfirst-sources`) | Yes | **No** | Attribution to Who's On First & upstream `CC-BY` sources (Quattroshapes, GeoNames, etc.) |
| **Permissive / Public Domain** | **Natural Earth (`ne_10m_*`)** | `backfill_boundaries.py` (`by_country`, Admin-1 `by_wof_id`) | **CC0 / Public Domain** | Yes | **No** | None (attribution appreciated) |
| **Permissive / Attribution-Only** | **geoBoundaries (`gbOpen`)** | `backfill_boundaries.py` (`by_wof_id`, `source=geoboundaries:<id>`) | Per layer: **CC BY 3.0 IGO / CC BY 4.0 / Public Domain** accepted; `ODbL`, `CC BY-SA`, non-commercial and "Other" layers rejected automatically | Yes | **No** | Cite geoBoundaries (Runfola et al. 2020) and the per-layer license and original source |
| **Permissive / Public Domain** | **Wikidata (`labels`, `P300`, `P625`, standards claims)** | `fetch_concordance_i18n.py`, `enrich_wikidata_standards.py`, `enrich_concordances.py` | **CC0 1.0** | Yes | **No** | None |
| **Permissive / Attribution-Only** | **Unicode CLDR** | `enrich_concordances.py cldr` | **Unicode License v3** | Yes | **No** | Include Unicode copyright & permission notice |
| **Permissive / Attribution-Only** | **GeoNames (`allCountries.txt`, `alternateNamesV2.txt`, `countryInfo.txt`)** | `enrich_concordances.py enrich-ids`, `fetch_concordance_i18n.py`, `build_adm0_meta.py` | **CC-BY 4.0** | Yes | **No** | Attribution to GeoNames (`https://www.geonames.org/`) |
| **Share-Alike Content (Optional)** | **Wikipedia Article / Table Text** | `fetch_wikipedia_places.py`, `evidence_enricher.py` | **CC BY-SA 4.0** *(structured Wikidata labels/sitelinks are CC0)* | Yes | **Conditional** | Short factual place names generally lack copyrightability, but strict zero-Share-Alike builds may also omit `wikipedia` / `web_evidence` in favor of `wikidata` (`CC0`) |
| **Non-Commercial / Restricted** | **GADM (`gadm.org`)** | *(Not bundled; do not use commercially)* | **GADM Custom Non-Commercial** | **No** | — | **Prohibits commercial use and redistribution** without a separate commercial license |

---

## Permissive Boundary Backfill & Multilingual Coverage

All bundled pipelines rely exclusively on commercially permissive datasets (`CC0`, `CC-BY 4.0`, `Unicode License`, and open national statistical/cadastral releases):

### 1. Permissive Subnational Polygon Backfill (`etl/backfill_boundaries.py`)

`backfill_boundaries.py` runs strictly permissive sources in order:

1. Local curated layers (`--local-backfill-dir`, fetched by `etl/fetch_permissive_boundaries.py`).
2. Natural Earth 10m Admin-0/Admin-1 (`CC0`).
3. geoBoundaries `gbOpen`, gated on each layer's `boundaryLicense`.

Any pre-existing non-permissive or Share-Alike entries (`ODbL`, `CC BY-SA`, non-commercial, or GADM) are dropped automatically before saving. Every record carries `source` and `license` fields.

Measured on 2026-11-27 against the full 472-record WOF Point-only gap list (237 of those records are in the excluded `TW`/`HK`, leaving 235 in scope):

| Result | Count | Detail |
| --- | ---: | --- |
| Filled from local curated layers | 153 | See the source table below |
| Filled by geoBoundaries | 44 | `CC BY 3.0 IGO` 24 (`ARM` 23, `TLS` 1); `Public Domain` 19 (`BRN` 13, `BLZ` 3, `BIH`/`BWA`/`LBN` 1 each); `CC BY 4.0` 1 (`TUV`) |
| Filled by Natural Earth Admin-1 | 4 | `CC0` (`GN` 2, `AE` 1, `KW` 1) |
| Country polygons (`by_country`) | 2 | `KO`/`XK` from Natural Earth Admin-0 (`BQ`/`SJ` have no standalone Natural Earth 10m polygon) |
| Not license-eligible | 7 layers | geoBoundaries `KIR ADM2`, `LKA ADM1`, `MWI ADM3`, `ARE ADM1` (`ODbL`); `TKM ADM2` (`CC BY-SA 3.0`); `LSO ADM2`, `TUV ADM3` (`Other - Direct Permission`) |
| Still unfilled (in scope) | 34 | No permissive source; see below |

In total, 201 of the 235 in-scope records have permissive polygons. Every local layer is declared with its license in `etl/config.json` (`compliance.permissive_backfill.local_sources[]`). The fetcher refuses a source whose declared license fails the gate.

| Local source (`id`) | Records | License | Attribution |
| --- | ---: | --- | --- |
| `hdx_cod_ab_fsm_adm2` | 65 | `CC BY-IGO` | FSM Division of Statistics / Pacific Community (SPC) SDD, via OCHA HDX COD-AB |
| `hdx_cod_ab_mwi_adm2` | 22 | `CC BY-IGO` | National Statistical Office of Malawi, via OCHA HDX COD-AB |
| `hdx_cod_ab_kir_adm2` | 19 | `CC BY-IGO` | Kiribati National Statistics Office / Pacific Community (SPC) SDD, via OCHA HDX COD-AB (`Tarawa` = union of North Tarawa, South Tarawa and Betio) |
| `hdx_cod_ab_mhl_adm1` | 5 | `CC BY-IGO` | Marshall Islands Economic Policy, Planning and Statistics Office / Pacific Community (SPC) SDD, via OCHA HDX COD-AB |
| `tiger_gu_cousub`, `tiger_vi_cousub`, `tiger_as_cousub` | 13 / 7 / 2 | Public Domain (U.S. Government Work) | U.S. Census Bureau, TIGERweb County Subdivisions |
| `georep_nc_communes` | 13 | Licence Ouverte v2.0 (Etalab) | Gouvernement de la Nouvelle-Calédonie / DITTT (BDADMIN-NC), via Géorep |
| `pf_communes` | 6 | `CC-BY` | Section Cadastre-Topographie, Direction des affaires foncières de la Polynésie française, via data.gouv.fr (communes dissolved by name) |
| `ign_gp_departement` | 1 | Licence Ouverte v2.0 (Etalab) | IGN ADMIN EXPRESS, via geo.api.gouv.fr (communes dissolved into the department) |

The source URLs and retrieval dates are in `data/wof_raw/permissive_boundaries/sources.json`. Ship the attribution lines above with any distributed bundle that includes these polygons. Public Domain sources need no attribution, but listing them is recommended.

The matcher refuses unsafe matches:

- A polygon is never assigned to two records.
- A polygon lying mostly inside a *different* Natural Earth country is rejected. Territories that Natural Earth folds into their sovereign, such as `GP` inside France, count as the same country. This rejects WOF records whose `iso:country` contradicts their coordinates.
- Records with an empty WOF country take one inferred from Natural Earth Admin-0. A curated per-country file overrides that inference when it has a same-named polygon within ~11 km.
- Records with an inferred country need a Wikidata, ISO, or name match.
- A plain nearest-polygon match is allowed only for curated per-country files.

The 34 in-scope records that remain unfilled:

| Records | Why no permissive polygon |
| --- | --- |
| `LS` 10 constituencies | geoBoundaries `LSO ADM2` is `Other - Direct Permission`. The COD-AB `adm2` layer contains community councils, which are a different unit. |
| `AM` 6 | Pre-1995 raions (e.g. Echmiadzin, Abovyan); today's `ARM` layers contain communities. |
| `TT` 3 wards | No permissive ward layer found. |
| `TK` 3 (`Atafu`, `Nukunonu`, `Fakaofo`) | No permissive layer found. |
| `ME` 2, `BW` 2 | Wrong WOF country (Croatian/Albanian and Namibian places); the country guard rejects them. |
| `XX` 2 (`Leh`, `Punch`) | Disputed placeholder country. |
| `TM` 1, `AE` 1, `BN` 1, `FK` 1 | `TKM ADM2` is `CC BY-SA`; `ARE ADM1` is `ODbL`; `Bukok` and `West Falkland` have no matching permissive layer. |
| `LK` 1, `HK` 1 | Defunct `North Eastern` province; `Kowloon` lies in the excluded `HK`. |

`stitcher.py --fallback-missing-counties` keeps these areas free of land holes. For any country touched by supplemental polygons, it emits WOF's native `macrocounty` → `region` (`adm1`) → `country` (`adm0`) polygons (`CC0` / `CC-BY 4.0`) as residuals of the finer levels, so those points resolve at a coarser level.

When adding sources:

- Check each dataset's license on its own page before declaring it.
- Use only `CC0`, `CC BY` (including `CC BY-IGO`), Licence Ouverte / Etalab, or Public Domain.
- Never use `CC BY-SA`, `CC BY-NC`, `CC BY-ND`, `ODbL`, or "direct permission" terms.
- Avoid GADM (`gadm.org`): its license forbids commercial use and redistribution.
- US Census TIGER does not cover the freely associated states (`FM`, `MH`, `PW`).
- IGN ADMIN EXPRESS does not cover `NC` or `PF`.

### 2. Permissive Multilingual Coverage & Cross-Verification (`i18n/`)

The `i18n/` toolchain builds global multilingual dictionaries purely from permissive sources:

1. **Recover `gn:id` & `wd:id` Concordances**: Run `enrich_concordances.py enrich-ids --geonames-all data/geonames/allCountries.txt --resolve-wd-from-gn --search-wikidata` (`CC-BY 4.0` + `CC0`) to spatially and lexically link entities cleanly.
2. **Pull Exhaustive Permissive Authority Labels**: Run `enrich_concordances.py cldr` (`Unicode License`) and `fetch_concordance_i18n.py --alternate-names data/geonames/alternateNamesV2.txt --refresh-sitelinks` (`CC0` Wikidata labels + `P36` capital / `P138` eponymous seat fallback + `CC-BY 4.0` GeoNames offline dump), supplemented by native WOF `name:<lang>_x_preferred` properties (`CC0` / `CC-BY 4.0`).
3. **Upgrade `zh-hk` & Long-Tail Scripts Deterministically**: Run `enrich_zhhk_opencc.py` (Apache-2.0 OpenCC `s2hk` over verified `zh` names) followed by `transliterator.py` (MIT rule-based phonetic transliteration + localized administrative suffixes).

### 3. Permissive Coordinates & National Standard Codes

- **Entity Coordinates (for spatial matching)**: Uses **Wikidata `P625` (`CC0`)** (queried by `fetch_wikipedia_places.py --backfill-from-wikidata`) and **GeoNames `allCountries.txt` (`CC-BY 4.0`)**.
- **`ISO 3166-2` & National Standard Codes**: Uses **Wikidata `P300` (`ISO 3166-2`, 4,168+ entities) and 40+ national code properties (`CC0`)** via `enrich_wikidata_standards.py`, combined with **Unicode CLDR subdivision codes** (`enrich_concordances.py cldr`).
