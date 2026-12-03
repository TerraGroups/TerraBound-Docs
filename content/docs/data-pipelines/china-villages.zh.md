---
title: "中国村居（ADM4–ADM5）扩展切片流水线"
description: "在 TerraBound-Data 中处理分省乡镇（ADM4）与村居（ADM5）矢量数据、执行坐标系纠偏与国标校验并构建扩展 .fgb + .tbidx 分片与中文语言包。"
weight: 25
---

**`TerraBound-Data`** 中的 `etl/china_villages/` 流水线用于将分省乡镇（`ADM4`）与村居社区（`ADM5`）矢量源清洗为标准 Schema 1 GeoJSON，编译带旁路索引的分省扩展分片（`.fgb` + `.tbidx`），结合规范 `ADM0`–`ADM3` 主库与国家统计局参考表校正上级层级归属，并产出合并后的中文语言包。

生成的分省 `.fgb` 与 `.tbidx` 文件无需重编全球主库 `boundaries.fgb`，可直接通过 `--extension` / `--extension-dir` 或 C/Python SDK 动态挂载，详见 [运行期 ADM4–ADM5 扩展切片](../../engine/extensions-adm4-adm5/)。

---

## 1. 模块组成说明

| 文件 | 职责 |
| --- | --- |
| `process_china_villages.py` | 端到端主调度脚本：解压读取、编码与几何修复、偏移坐标系检测纠偏、上级层级推导、Schema 1 流式写出、调用 `terrabound-FGBbuilder` 编译及生成分省/全国中文语言包 |
| `repair_and_verify_fgb.py` | 编译后质检与修复工具：比对标准 `ADM0`–`ADM3` 主库及统计局参考表（`2024` + `2010–2023`）校正省市区边界归属，并重出校验通过的 `.fgb`/`.tbidx` 与语言包 |
| `authority.py` | 国家统计局 5 级区划代码（`2024` + `2010–2023`）与港澳台校验引擎（`ProvinceNbsAuthority`），提供 UTF-8/GBK 乱码修复与中英文名称归一化 |
| `crs_detector.py` | 基于天地图参考系检测伪 WGS-84（`GCJ-02` / `BD-09`）偏移并执行逆向纠偏（`gcj02_to_wgs84`、`bd09_to_wgs84`） |
| `dbf_reader.py` | 底层字节级 DBF + Shapefile 读取器，兼容截断 UTF-8 表头与混合 GBK 编码属性值 |
| `province_rules.py` | 覆盖 33 个省级行政单元的规则注册表（`ProvinceSpec`），定义数据源选择、去重与字段提取规则 |
| `run_pipeline.sh` / `run_repair.sh` | 适用于受限内存主机的 Linux `systemd-run` 资源限额运行包装脚本 |

---

## 2. 常用命令与参数

> **Shapefile 读取依赖**：通过 `dbf_reader.iter_shp_records` 读取 `.shp` 文件需安装 `pyshp`（`pip install pyshp`）。

```bash
# 运行全部分省村居 ETL 与 FGB 扩展分片编译（断点续跑已完成省份）
python etl/china_villages/process_china_villages.py --resume

# 指定单个或多个省份运行，或仅重新汇总全国语言包与报告
python etl/china_villages/process_china_villages.py --provinces guangdong,zhejiang
python etl/china_villages/process_china_villages.py --finalize-only

# 结合标准 ADM0–ADM3 主库对已编译分片执行二次核验与修复
python etl/china_villages/repair_and_verify_fgb.py --resume
```

| 参数（`process_china_villages.py` 与 `repair_and_verify_fgb.py`） | 说明 |
| --- | --- |
| `--provinces <SLUGS>` | 逗号分隔的省份标识列表（默认处理全部 33 个已注册省级单元） |
| `--resume` | 跳过 `state/progress.json`（或 `state/repair_progress.json`）中已标记完成的省份 |
| `--finalize-only` | 跳过分省编译阶段，仅重新合并全国中文语言包与汇总报告 |
