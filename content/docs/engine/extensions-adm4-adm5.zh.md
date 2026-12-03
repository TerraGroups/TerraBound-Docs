---
title: "运行期 ADM4–ADM5 扩展切片（Extension）"
description: "无需重编译全局 boundaries.fgb，运行期按需挂载分区域 ADM4（乡镇街道）与 ADM5（村居社区）FlatGeobuf 扩展切片，支持零扫描磁盘 R-Tree 与 .tbidx 旁路索引。"
weight: 30
---

**TerraBound（辨疆）** 支持在服务启动、命令行调用或 SDK 初始化阶段，以只读方式动态挂载分区域的 **ADM4**（乡镇/街道）与 **ADM5**（村/社区）FlatGeobuf（`.fgb`）扩展切片，无需重新编译全球 `boundaries.fgb` 或 `boundaries_l0.fgb`..`boundaries_l2.fgb`。

> **区分“运行期扩展（Extension）”与“编译期覆盖（`custom_overlays`）”**：
> - **运行期扩展（`TerraBound`）**：在不改动全局主库 `.fgb` / `release.json` 的前提下，按需向下扩展 `ADM4`–`ADM5` 层级解析深度。
> - **编译期覆盖（`TerraBound-Data`）**：在 ETL 构库阶段用权威边界整体替换特定国家的 `ADM0`–`ADM4` 底图并裁除重叠的 WOF 多边形，详见 [行政边界 ETL 与自定义覆盖](../../data-pipelines/etl-boundaries/#22-custom_overlays)。

---

## 1. 核心架构与优先级规则

1. **零全表扫描的磁盘空间索引**：每个 `.fgb` 扩展分片均保留内置 FlatGeobuf R-Tree（`index_node_size >= 2`）。点查与视口范围查询仅按字节偏移直接读取命中要素，并通过全局 `SharedGeometryCache` 统一控制内存预算。
2. **可选只读 `.tbidx` 旁路索引**：提前生成 `<stem>.tbidx`（或 `<name>.fgb.tbidx`）后，代码查询（`code` / `stable_id` / 规范名称）与元数据读取可实现 `O(1)` 定位，且通过指纹校验与 `.fgb` 强绑定（文件变更或损坏立即拒绝加载）。未生成 `.tbidx` 的 `.fgb` 仍可回退至头部元数据或一次性属性扫描正常运行。
3. **三层解析优先级与后挂载优先（Last-Wins）**：
   - **Tier 3（最高优先级）**：已挂载的 ADM4–ADM5 扩展分片（按**逆序**检索，即同精度匹配时后挂载的切片胜出）；
   - **Tier 2**：`Mmap` 模式主库（L3）；
   - **Tier 1**：`InMemory` 兜底主库。
   在 Tier 3 与主库检索内部均采用两阶段匹配（优先严格点落面 `Exact`，无直接命中时再做边界容差 `Snap`）。
4. **视口联动避让（Parent Suppression）**：在地图视口请求携带 `bbox`、`zoom` 与 `max_level=4|5` 时，若某 `ADM3` 区县（或存在 `ADM5` 时的 `ADM4` 乡镇）已被挂载的扩展分片覆盖，引擎会自动抑制输出该父级面几何，避免上下级重叠绘制。

---

## 2. 扩展切片编译与格式前置条件

所有由 Schema 1 GeoJSON 编译生成的 `.fgb` 扩展分片必须通过 `FgbLayout` 校验，方可被引擎加载：

| 校验维度 | 强制要求 |
| --- | --- |
| 容器格式 | FlatGeobuf v3（`.fgb`），且必须启用内置空间 R-Tree（`index_node_size >= 2`） |
| 几何维度与类型 | 二维平面 XY（严禁 Z/M/T 坐标），几何类型须为 `Polygon` 或 `MultiPolygon` |
| 坐标系 | `EPSG:4326`（WGS-84）或 `EPSG:4490`（CGCS2000） |
| Schema 结构 | 仅包含 1 个名为 `properties` 的 `String` 字段，内含 `schema_version == 1` 与 `identity_schema == 1` |
| 旁路索引（可选） | 自动探测 `<stem>.tbidx` 或 `<file>.fgb.tbidx`；若指纹与 `.fgb` 不匹配将阻止启动 |

使用 `terrabound-FGBbuilder` 一键编译带旁路索引的扩展切片：

```bash
# 编译带内置 R-Tree 的 .fgb 并同时输出 .tbidx 旁路索引
terrabound-FGBbuilder --input gd_adm4_adm5.geojson --output extensions/44_guangdong.fgb --build-sidecar-index

# 或在不修改原 .fgb 文件的前提下批量补建旁路索引
terrabound-FGBbuilder --index-fgb-dir extensions/
```

编译器全部参数与拓扑审计（`tools/check_geometry.py`）见 [FGB 编译器与几何审计](../fgb-compiler-and-audit/)。

---

## 3. CLI、HTTP 服务与 SDK 挂载方式

* `--extension <PATH>` 与 `--i18n <DIR>` 为**可重复参数**（按传入顺序加载，后挂载扩展优先生效）。
* `--extension-dir <DIR>` 接收**单个目录路径**（先于显式 `--extension` 参数加载）。

```bash
# 启动 HTTP 服务：加载不可变发布包 + 扩展目录 + 热修复覆盖分片 + 附加语言包
terrabound-server \
  --release release.json \
  --extension-dir /data/extensions \
  --extension /data/hotfix/440305_adm5.fgb \
  --i18n /data/i18n_44_zh \
  --host 127.0.0.1 --port 8080

# CLI 点查询与数据集摘要查看
terrabound-cli \
  --data data/boundaries.fgb \
  --extension extensions/44_guangdong.fgb \
  resolve 113.95 22.54

terrabound-cli \
  --data data/boundaries.fgb \
  --extension-dir extensions/ \
  info
```

C ABI（`tb_engine_attach_extension`、`tb_engine_attach_extension_dir`）与 Python SDK（`extensions=`、`extension_dir=`、`tb.attach_extension*`）完整示例代码见 [多语言 SDK 使用指南](../../sdk/guide/)。

---

## 4. `extensions.json` 清单与发布包打包规范

### 4.1 目录清单文件（`extensions.json`）

当 `--extension-dir` 目录下存在 `extensions.json` 时，引擎按数组顺序（而非文件名字典序）依次校验并挂载启用的分片：

```json
{
  "extensions": [
    {
      "file": "44_guangdong_adm4.fgb",
      "enabled": true,
      "sha256": "可选小写十六进制摘要"
    },
    {
      "file": "4403_shenzhen_adm5.fgb",
      "enabled": true
    },
    {
      "file": "experimental_patch.fgb",
      "enabled": false
    }
  ]
}
```

加载安全与校验约束：
- **`file`**：必须为仅含正常路径段的相对路径（禁止 `..` 与绝对路径），且规范化真实路径不可通过符号链接越出扩展目录范围。
- **`enabled`**：可选布尔值，缺省为 `true`；设为 `false` 时直接跳过。
- **`sha256`**：可选 SHA-256 十六进制摘要；若声明且与文件内容不匹配，启动/挂载立即报错中止。
- 若目录中不存在 `extensions.json`，引擎自动按文件名字典序挂载该目录下所有 `*.fgb` 文件。

### 4.2 不可变发布包整合（`release.py` / `release_matrix.py`）

发布打包工具通过**可重复参数 `--extension <FILE.fgb>`** 打包扩展分片（打包子命令不提供 `--extension-dir` 参数）：

```bash
python tools/build/release.py pack \
  --lod-dir dist/lods \
  --i18n dist/i18n \
  --extension extensions/44_guangdong_adm4.fgb \
  --extension extensions/4403_shenzhen_adm5.fgb \
  --provenance provenance.json \
  --output dist/terrabound-release
```

打包规则说明：
- 每个输入路径必须为存在的 `.fgb` 文件，且文件名不可重名。
- 分片会被复制至 `<output>/data/extensions/<filename>`（若同目录存在 `<stem>.tbidx` 会自动一并复制）。
- 所有扩展 `.fgb` 及 `.tbidx` 均计入 `release.json` `files` SHA-256 账本，并在 `"extensions"` 数组登记；运行时通过 `--release` 打开发布包会自动完成验签与挂载。
