---
title: "FGB 编译、拓扑审计与发布打包"
description: "terrabound-FGBbuilder 编译器、L0-L3 多级 LOD、独立二维拓扑审计、多平台交叉编译与不可变发布打包。"
weight: 20
---

本目录包含 TerraBound 引擎侧的 FGB 编译包装脚本、独立二维多边形拓扑审计器、多平台 SDK 交叉编译与不可变发布打包工具。

> **需要上游数据采集（WOF、天地图、Natural Earth、HDX）或多语言词典（`i18n`）构建脚本？**
> 相关流水线已拆分至独立项目 **`TerraBound-Data`**（`../../TerraBound-Data`）。

使用 `tools/check_geometry.py` 前请先安装最小 Python 依赖：

```bash
pip install -r tools/requirements.txt
```

（仅包含 `flatbuffers>=23.0` 与 `shapely>=2.0.0`。）

---

## 1. 引擎侧工具脚本速查表

| 脚本 / 二进制 | 功能定位 | 详细参数参考 |
| --- | --- | --- |
| `terrabound-FGBbuilder` / [`run_builder.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/run_builder.py) | 将 Schema 1 GeoJSON/FGB 编译为带空间索引的 `.fgb` 或 `L0`–`L3` 四档 LOD | [见下文 §3](#3-fgb-编译器与包装脚本参数说明) |
| [`bin/build_fgb.sh`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/build_fgb.sh) / [`bin/build_fgb.bat`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/build_fgb.bat) / [`bin/run_builder.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/bin/run_builder.py) | 跨平台快捷启动脚本（原样透传参数至 `tools/run_builder.py`） | [见下文 §3](#3-fgb-编译器与包装脚本参数说明) |
| [`check_geometry.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/check_geometry.py) | 独立 `.fgb` / `.geojson` 二维多边形拓扑审计器 | [见下文 §4](#4-独立几何拓扑审计工具check_geometrypy) |
| [`geojson_stream.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/geojson_stream.py) | 低内存流式读取 RFC 7946 `FeatureCollection` 的底层基础模块 | 供 `check_geometry.py` 内部调用 |
| [`build/release.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/release.py) | 当前宿主平台不可变发布包打包与 SHA-256 校验工具 | [见下文 §5.1](#51-单平台发布打包与校验toolsbuildreleasepy) |
| [`build/build_sdk.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/build_sdk.py) | 面向 13 个桌面/Android/iOS 目标平台的交叉编译脚本 | [见下文 §5.2](#52-多平台-sdk-交叉编译toolsbuildbuild_sdkpy) |
| [`build/inspect_sdk.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/inspect_sdk.py) | 目标二进制架构、`glibc` 基线、macOS `@rpath` 与 C ABI 导出符号核验器 | [见下文 §5.3](#53-二进制架构与-c-abi-符号核验toolsbuildinspect_sdkpy) |
| [`build/release_matrix.py`](https://github.com/TerraGroups/TerraBound/blob/main/tools/build/release_matrix.py) | 多平台统一数据/词典绑定发布打包与确定性压缩归档工具 | [见下文 §5.4](#54-多平台矩阵打包与归档toolsbuildrelease_matrixpy) |

---

## 2. 快速上手：编译与审计 Schema 1 GeoJSON

所有输入均要求坐标系为 **WGS-84（`EPSG:4326`）**，坐标顺序 `[longitude, latitude]`，几何为闭合二维 `Polygon`/`MultiPolygon`（跨越 `±180°` 日期变更线的多边形须预先切分）。

```bash
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson \
  --output target/sample.fgb

python tools/check_geometry.py target/sample.fgb --output target/geometry-report.json
```

如需将普通 GIS GeoJSON 或 Who's On First / 天地图权威图层转换为 Schema 1 GeoJSON 并构建多语言词典，请使用独立项目 **`TerraBound-Data`**（`../../TerraBound-Data`）。

---

## 3. FGB 编译器与包装脚本参数说明

### 为什么推荐编译为 FlatGeobuf (`.fgb`)？
- **内置 Packed Hilbert R-Tree**：文件头自带紧凑空间索引，无需全表扫描即可定位候选区域。
- **亚秒级 `MmapEngine` 启动**：在 45,586 个原精度多边形数据集（`boundaries.fgb`，`1,025.8 MiB`，Windows x86\_64，AMD Ryzen AI Max+ 395，`--release`，热页缓存，默认 `64 MiB` LRU 几何缓存）实测中，`mmap` 打开耗时 **`571–593 ms`**（启动解码多边形数为 `0`），而同文件 `in-memory` 全量解码校验耗时 **`64.20 s`**；`mmap` 首跳未缓存单点解码 + PIP 约 **`88 µs`**，热缓存 8 城市循环 P50/P99 为 **`3 µs` / `8 µs`**。

### `terrabound-FGBbuilder` 与 `tools/run_builder.py` 参数表

`python tools/run_builder.py`（以及 `tools/bin/build_fgb.sh`、`tools/bin/build_fgb.bat`）会将命令行参数原样转发给 `terrabound-FGBbuilder`：若 `tools/bin/<platform>/` 下存在通过 SHA-256 旁路清单校验的预编译二进制则直接调用，否则自动回退执行 `cargo run --release --locked --bin terrabound-FGBbuilder`。不带参数运行 `run_builder.py` 时默认等价于 `--input data/stitched_global_l2.geojson --lod-dir data/lods`。

> **构建工作区共用唯一原精度主库（`data/lods/boundaries.fgb`），无需重复编译**：
> `--lod-dir data/lods` 生成的 `boundaries.fgb`（注意 `L3` 指缩放细节第 4 档 `zoom >= 12`，并非 `adm4`）本身就是无损原精度（`0.0°`、`max_level=None`）的 FlatGeobuf 主库，完整保留输入中的所有行政层级（标准 WOF 与 `stitcher.py` 产物最深为 `adm3` 区县级，`adm4` 为 `null`），与单独执行 `--output <file.fgb> --simplify 0` 的产物完全一致。**在本地构建工作区中，无需额外编译或存放 `data/terrabound_global_boundaries_l2.fgb` / `data/terrabound.fgb`**，全链路直接以 `data/lods/boundaries.fgb` 作为输入源：
> - `terrabound-server --lod-dir data/lods --mode mmap`（进程内 `primary` 点查询主库与 `L3` 高比例尺边界层通过 `Arc` 共享同一个引擎实例与同一块 LRU 缓存，无需再传 `--data`）
> - `terrabound-cli --data data/lods/boundaries.fgb ...` 及 C / Python SDK（`TerraBoundEngine("data/lods/boundaries.fgb", mode="mmap")`）
> - `check_geometry.py`、`prepare_release_languages.py`、`release.py`、`release_matrix.py`（直接传 `--data data/lods/boundaries.fgb` 作为输入源）
>
> 仅在纯离线 SDK/CLI 场景、完全不需要 `l0`–`l2` 地图渲染简化层时，才使用 `--output <file.fgb>` 单独构建一个文件。

| 参数 | 必填 | 默认值 | 功能说明 |
| --- | --- | --- | --- |
| `-i, --input <PATH>` | 是 | — | 输入的 Schema 1 `.geojson`/`.json` 或 `.fgb` 文件路径 |
| `-o, --output <PATH>` | 未传 `--lod-dir` 时必填 | — | 输出 `.fgb`（或 `.geojson`/`.json`）路径；先写临时文件并重载逐实体核对一致后原子替换 |
| `-s, --simplify <DEG>` | 否 | `0.0` | 共享边界一致的 Visvalingam-Whyatt 保拓扑简化容差（单位：度；`0.0` 表示无损原精度） |
| `--max-level <0..5>` | 否 | 保留全部层级 | 将深于该层级的行政面向上溶解（dissolve）至父级轮廓（`0`=国家，`1`=省/州，`2`=地市，`3`=区县，`4`=乡镇，`5`=村居） |
| `--lod-dir <DIR>` | 未传 `--output` 或 `--index-*` 时必填 | — | 在临时目录依次生成 `boundaries.fgb`（`0.0°`）、`boundaries_l2.fgb`（`0.001°`）、`boundaries_l1.fgb`（`max_level=1, 0.01°`）、`boundaries_l0.fgb`（`max_level=0, 0.05°`），全部校验通过后原子落盘；任一档失败均非零退出 |
| `--skip-l3` | 否 | `false` | 配合 `--lod-dir` 使用，跳过生成 `boundaries.fgb`（适用于服务端启动时通过 `--data` 复用已有原精度主库） |
| `--build-sidecar-index` | 否 | `false` | 与 `--output <file.fgb>` 配合使用，编译同时在旁路写出只读 `.tbidx` 属性索引 |
| `--index-fgb <PATH>` | 独立旁路建索引模式 | — | 为已有 `.fgb` 文件构建只读 `.tbidx` 旁路索引，**不修改原 `.fgb` 文件**（详见 [运行期 ADM4–ADM5 扩展切片](../extensions-adm4-adm5/)） |
| `--index-fgb-dir <DIR>` | 独立旁路建索引模式 | — | 批量为目录 `<DIR>` 内所有 `*.fgb` 分片构建 `.tbidx` 旁路索引，不改动原 `.fgb` 文件 |

---

## 4. 独立几何拓扑审计工具（`check_geometry.py`）

使用 `flatbuffers` 与 `shapely`/GEOS 独立解码并审计 **FlatGeobuf v3（`.fgb`）** 或 **GeoJSON `FeatureCollection`（`.geojson`/`.json`）**：

```bash
python tools/check_geometry.py target/sample.fgb --output target/geometry-report.json
python tools/check_geometry.py target/custom.fgb --source target/custom_schema1.geojson --output target/audit.json
```

| 参数 | 必填 | 功能说明 |
| --- | --- | --- |
| `input` | 是 | 待审计的 `.fgb` 或 `.geojson`/`.json` 文件路径（位置参数） |
| `--source <PATH>` | 否 | 可选上游 Schema 1 GeoJSON；当 `.fgb` 检出问题要素时，自动回查该 `stable_id` 在进入 Rust 编译器前的几何有效性（`stitched_input_status`） |
| `--output <PATH>` | 是 | 输出 JSON 质量审计报告路径 |

- **审计范围**：逐要素二维多边形拓扑检查（环闭合、有限 WGS-84 范围、跨日期变更线切分、GEOS 自交/孔洞合法性及正面积），报告包含 `declared_features`、`invalid_features`、`reasons` 及每个问题要素的 `stable_id` 与处置建议（`disposition`）。不替代相邻多边形无缝覆盖认证或权属审查。
- **退出状态码**：`0` = 全部要素通过（`quality_gate_passed: true`）；`1` = 存在拓扑非法要素（详见 `issues`）；`2` = 文件缺失、截断损坏或容器格式错误（输出 `container_error`）。

---

## 5. 发布打包与跨平台构建脚本（`tools/build/`）

### 5.1 单平台发布打包与校验（`tools/build/release.py`）

编译当前宿主平台 `--release --locked` 二进制，核验数据集（单主库或完整 LOD 目录）与可选 `i18n` 语言包，复制 `provenance.json` 许可附件，并在**新建的独立交付目录（`--output <DIR>`）**中生成带全文件 SHA-256 账本的不可变发布包（`release.json`）。

> **统一命名与零冗余打包**：
> - 仅需单主库（纯 CLI / SDK）：传 `--data <file.fgb>`，包内写入 `data/boundaries.fgb`（`release.json` 中 `"dataset": "data/boundaries.fgb"`）。
> - 需要完整多级 LOD（服务端 + CLI + SDK 通用）：传 `--lod-dir data/lods`（与 `--data` 二选一），包内直接写入 `data/boundaries.fgb` 与 `data/boundaries_l0.fgb`..`boundaries_l2.fgb`，全部纳入 SHA-256 账本，并在 `release.json` 中记录 `"dataset": "data/boundaries.fgb"` 与 `"lods": {...}`。服务端只需 `terrabound-server --release <dir>/release.json` 即可一次性验签并加载全部档位，且 `primary` 与 `L3` 在内存共享同一个 `boundaries.fgb` 实例。

| 子命令与参数 | 必填 | 功能说明 |
| --- | --- | --- |
| `pack --data <PATH>` | 与 `--lod-dir` 二选一 | 输入的经校验 `.fgb` 或 `.geojson` 单主库文件（打包至 `<output>/data/boundaries.<ext>`） |
| `pack --lod-dir <DIR>` | 与 `--data` 二选一 | 输入的 LOD 目录（须含 `boundaries.fgb`，自动一并打包存在的 `boundaries_l0.fgb`..`boundaries_l2.fgb` 至 `<output>/data/` 并写入 `release.json` 的 `lods` 字段） |
| `pack --provenance <PATH>` | 是 | `schema_version: 1` 的来源清单，须含每个数据源的 `id`、`version`、`acquired_from`、`sha256`、`crs`、`coverage` 与本地 `license_materials` 附件 |
| `pack --i18n <DIR>` | 否 | 可选多语言包目录（含 `manifest.json` 与 `<lang>.json`） |
| `pack --extension <PATH>` | 否（可重复） | 将 ADM4–ADM5 扩展 `.fgb` 分片（及同目录 `.tbidx`，若存在）打包至 `data/extensions/` 并写入 `release.json` `"extensions"` |
| `pack --output <DIR>` | 是 | 新建不可变发布输出目录（目录不可预先存在） |
| `verify <MANIFEST>` | 是 | 独立校验已有 `release.json` 的 `release_id` 及目录内所有文件的字节长度与 SHA-256 摘要 |

### 5.2 多平台 SDK 交叉编译（`tools/build/build_sdk.py`）

支持构建 13 个目标平台（`x86_64-pc-windows-msvc`、`aarch64-pc-windows-msvc`、`x86_64-unknown-linux-gnu`、`aarch64-unknown-linux-gnu`、`armv7-unknown-linux-gnueabihf`、`x86_64-apple-darwin`、`aarch64-apple-darwin`、`aarch64-linux-android`、`armv7-linux-androideabi`、`x86_64-linux-android`、`aarch64-apple-ios`、`aarch64-apple-ios-sim`、`x86_64-apple-ios`），输出产物与 `<output-root>/<target>/build.json`。

| 参数 / 环境变量 | 默认值 | 功能说明 |
| --- | --- | --- |
| `--target <TRIPLE>` | 必填 | 上述 13 个 Rust 目标三元组之一 |
| `--output-root <DIR>` | `dist/sdk-builds` | 各目标编译产物与 `build.json` 的输出根目录 |
| `--jobs <N>` | `6` | `CARGO_BUILD_JOBS` 并行编译线程数 |
| `TERRABOUND_CROSS_TOOLCHAIN` | `temp/cross-toolchain/python` | Linux / macOS 交叉编译所需的 `cargo-zigbuild` 与 `zig` 工具目录 |
| `ANDROID_NDK_HOME` | 环境变量（Android 必填） | Android NDK 根目录（使用 API 24 Clang 链接器） |
| `MSVC_VC_TOOLS_DIR` / `WIN_SDK_LIB_DIR` / `MSVC_ARM64_LIB` | 环境变量（Win ARM64 交叉编译） | 在 Windows x64 主机交叉编译 `aarch64-pc-windows-msvc` 时的 MSVC 与 SDK 库目录 |

### 5.3 二进制架构与 C ABI 符号核验（`tools/build/inspect_sdk.py`）

```bash
python tools/build/inspect_sdk.py dist/sdk-builds
```

调用 Rust 工具链自带的 LLVM 工具（`llvm-readobj`、`llvm-objdump`、`llvm-nm`）逐一核验 `<build_root>/*/build.json` 产物的机器架构（ELF/PE/Mach-O/静态库归档）、Apple 真机/模拟器平台标记、Linux `GLIBC_ <= 2.17`、macOS `@rpath/libterrabound_ffi.dylib` 以及 `terrabound.h` 声明的全部 `tb_*` 导出符号，生成 `architecture.json`。

### 5.4 多平台矩阵打包与归档（`tools/build/release_matrix.py`）

将通过架构核验的多平台构建产物、同一份 `.fgb` 数据集、绑定该数据集摘要的多语言包（含 `dataset-binding.json`）及 `provenance.json` 组装为各平台不可变发布目录并压缩归档：

| 子命令与参数 | 必填 | 功能说明 |
| --- | --- | --- |
| `pack --target <TRIPLE>` | 是 | 目标三元组 |
| `pack --build-root <DIR>` | 是 | `build_sdk.py` 与 `inspect_sdk.py` 的产物根目录 |
| `pack --data <PATH>` | 与 `--lod-dir` 二选一 | 与 `dataset-binding.json` 匹配的 `.fgb` 单主库文件 |
| `pack --lod-dir <DIR>` | 与 `--data` 二选一 | 包含 `boundaries.fgb`（须与 `dataset-binding.json` 匹配）及 `boundaries_l0.fgb`..`boundaries_l2.fgb` 的 LOD 目录 |
| `pack --i18n <DIR>` | 是 | 由 `prepare_release_languages.py` 生成的语言包目录 |
| `pack --extension <PATH>` | 否（可重复） | 附带打包 ADM4–ADM5 扩展 `.fgb` 分片（及同目录 `.tbidx`）至 `data/extensions/` |
| `pack --provenance <PATH>` | 是 | 上游来源清单 `provenance.json` |
| `pack --output-root <DIR>` | 是 | 输出根目录（生成 `<output-root>/<target>/release.json`，仅保留运行必需产物，不包含 `docs/`、`CHANGELOG.md`、`Cargo.lock` 或 `examples/`） |
| `archive <DIRECTORY> <OUTPUT>` | 是 | 将 `<DIRECTORY>` 打包为确定性元数据的 `.zip` 或 `.tar.gz` 压缩包，归档前缀自动映射为干净的 `<os>-<arch>` 名称（例如 `terrabound-1.0.0-linux-amd64`，不含 `unknown`） |
