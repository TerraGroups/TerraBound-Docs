---
title: "C / C++ 与 Python SDK 详细指南"
description: "terrabound-ffi C ABI 函数签名、输入/输出参数结构、Python SDK API 详解与多架构发布包接入规范。"
weight: 20
---

本手册面向需要在 C/C++、Python、移动端或嵌入式环境中集成 TerraBound 离线引擎的开发者，涵盖多架构发布包结构、C ABI（`ABI 1`）完整接口参数及 Python SDK API 参考。

---

## 1. 预编译发布包（`v1.0.0+`）与构建目标

### 1.1 GitHub Release 预编译归档包

[GitHub Releases](https://github.com/TerraGroups/TerraBound/releases) 提供六个开箱即用的平台归档包及统一 `SHA256SUMS` 校验文件。包名统一使用 `<os>-<arch>` 标识（已去除构建三元组中的 `unknown` / `pc` / `msvc` / `apple-darwin` 冗余段）：

| 发布归档文件（`v1.1.0`） | 适用平台与 CPU 架构 | 解压后目录结构与核心产物 |
| --- | --- | --- |
| `terrabound-v1.1.0-linux-amd64.tar.gz` | Linux x86-64（`amd64`） | `bin/`、`include/terrabound.h`、`lib/libterrabound_ffi.so` & `.a`、`python/`、`LICENSE` |
| `terrabound-v1.1.0-linux-arm64.tar.gz` | Linux ARM64（`arm64` / AArch64） | `bin/`、`include/terrabound.h`、`lib/libterrabound_ffi.so` & `.a`、`python/`、`LICENSE` |
| `terrabound-v1.1.0-windows-amd64.zip` | Windows x64（`amd64`） | `bin/`（含 `.exe` 与 `terrabound_ffi.dll`）、`include/terrabound.h`、`lib/`（`.dll.lib` / `.lib`）、`python/`、`LICENSE` |
| `terrabound-v1.1.0-windows-arm64.zip` | Windows ARM64（`arm64`） | `bin/`（含 `.exe` 与 `terrabound_ffi.dll`）、`include/terrabound.h`、`lib/`（`.dll.lib` / `.lib`）、`python/`、`LICENSE` |
| `terrabound-v1.1.0-macos-amd64.tar.gz` | Intel macOS（`amd64`） | `bin/`、`include/terrabound.h`、`lib/libterrabound_ffi.dylib` & `.a`、`python/`、`LICENSE` |
| `terrabound-v1.1.0-macos-arm64.tar.gz` | Apple Silicon macOS（`arm64`） | `bin/`、`include/terrabound.h`、`lib/libterrabound_ffi.dylib` & `.a`、`python/`、`LICENSE` |

解压后的纯净发布包目录结构示例（不包含 `docs/`、`CHANGELOG.md`、`examples/` 或样本数据集）：

```text
terrabound-v1.1.0-linux-amd64/
├── LICENSE
├── bin/
│   ├── terrabound-FGBbuilder
│   ├── terrabound-cli
│   └── terrabound-server
├── include/
│   └── terrabound.h
├── lib/
│   ├── libterrabound_ffi.a
│   └── libterrabound_ffi.so
└── python/
    ├── README.md
    ├── pyproject.toml
    └── terrabound/
        └── __init__.py
```

### 1.2 从源码构建与交叉编译目标映射

在宿主平台快速编译原生动态库与 FGB 编译器：

```bash
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson --output target/sample.fgb
```

使用 `tools/build/build_sdk.py --target <TRIPLE>` 交叉编译、`tools/build/release_matrix.py archive` 打包时，内部工具链所需 Rust `--target` 三元组与最终发布包 `<os>-<arch>` 标识的对应关系如下：

| 发布包标识 (`<os>-<arch>`) | Rust Target 三元组 (`--target`) | 适用平台 | 交付库文件 | 最低要求 |
| --- | --- | --- | --- | --- |
| `windows-amd64` | `x86_64-pc-windows-msvc` | Windows x64 | `.dll` / `.dll.lib` / `.lib` | Windows 10+，VC++ 运行库 |
| `windows-arm64` | `aarch64-pc-windows-msvc` | Windows ARM64 | `.dll` / `.dll.lib` / `.lib` | Windows 10/11 ARM64 |
| `linux-amd64` | `x86_64-unknown-linux-gnu` | Linux x86-64 | `.so` / `.a` | glibc 2.17+ |
| `linux-arm64` | `aarch64-unknown-linux-gnu` | Linux ARM64 | `.so` / `.a` | glibc 2.17+ |
| `linux-arm` | `armv7-unknown-linux-gnueabihf` | Linux ARMv7 hard-float | `.so` / `.a` | glibc 2.17+ |
| `macos-amd64` | `x86_64-apple-darwin` | Intel macOS | `.dylib` / `.a` | macOS 11.0+ |
| `macos-arm64` | `aarch64-apple-darwin` | Apple Silicon macOS | `.dylib` / `.a` | macOS 11.0+ |
| `android-arm64` | `aarch64-linux-android` | Android arm64-v8a | `.so` / `.a` | Android API 24+ |
| `android-arm` | `armv7-linux-androideabi` | Android armeabi-v7a | `.so` / `.a` | Android API 24+ |
| `android-amd64` | `x86_64-linux-android` | Android x86_64 | `.so` / `.a` | Android API 24+ |
| `ios-arm64` | `aarch64-apple-ios` | iOS 真机 ARM64 | `.a` | iOS 13.0+ |
| `ios-sim-arm64` | `aarch64-apple-ios-sim` | Apple Silicon iOS 模拟器 | `.a` | iOS 13.0+ |
| `ios-sim-amd64` | `x86_64-apple-ios` | Intel iOS 模拟器 | `.a` | iOS 13.0+ |

---

## 2. C ABI：版本探测与引擎生命周期管理

头文件：[`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)（`TB_ABI_VERSION = 1`）。建议在进程启动时打开一次 `tb_engine_t*` 句柄，跨只读工作线程并发复用。

### 2.1 导出函数总览

| C 函数签名 | 输入参数 | 返回值与内存约定 |
| --- | --- | --- |
| `uint32_t tb_abi_version(void)` | 无 | 返回 `1`（`TB_ABI_VERSION`）；任何调用前必须校验 |
| `const char *tb_version(void)` | 无 | 返回静态只读 UTF-8 版本字符串（如 `"1.0.0"`），**不可**释放 |
| `tb_engine_t *tb_engine_open_mmap_release(const char *manifest_path)` | `manifest_path`: `release.json` UTF-8 路径 | 成功返回非空句柄，校验失败/文件缺失返回 `NULL`；**生产推荐** |
| `tb_engine_t *tb_engine_open_mmap(const char *path)` | `path`: 已校验 `.fgb` UTF-8 路径 | 成功返回非空句柄，头/索引校验失败返回 `NULL`（内置名） |
| `tb_engine_t *tb_engine_open_in_memory_release(const char *manifest_path)` | `manifest_path`: `release.json` UTF-8 路径 | 全内存加载发布包及全部随包多语言词典；失败返回 `NULL` |
| `tb_engine_t *tb_engine_open_in_memory(const char *path)` | `path`: `.geojson` 或 `.fgb` UTF-8 路径 | 全内存加载并构建 R\*-Tree；失败返回 `NULL` |
| `int32_t tb_engine_attach_extension(tb_engine_t *engine, const char *path)` | `engine`: 引擎句柄；`path`: 扩展 `.fgb` 分片路径（自动探测旁路 `.tbidx`） | 在并发查询前挂载只读 ADM4–ADM5 分片；`0` 成功、`-1` 空指针、`-2` 校验/加载失败（详见 [运行期 ADM4–ADM5 扩展切片](../../engine/extensions-adm4-adm5/)） |
| `int32_t tb_engine_attach_extension_dir(tb_engine_t *engine, const char *dir)` | `engine`: 引擎句柄；`dir`: 分片目录路径（若含 `extensions.json` 按其配置加载） | 在并发查询前发现并挂载目录下全部 `.fgb` 分片；`0` / `-1` / `-2` |
| `int32_t tb_engine_load_i18n_dir(tb_engine_t *engine, const char *dir)` | `engine`: 引擎句柄；`dir`: `i18n` 目录路径（含 `manifest.json` 与 `<lang>.json`） | 在并发查询前校验 SHA-256 并事务式合并多语言词典；`0` / `-1` / `-2` |
| `int32_t tb_engine_set_cache_budget_bytes(const tb_engine_t *engine, size_t bytes)` | `engine`: 引擎句柄；`bytes`: LRU 几何缓存上限（字节；`0` 清空并禁用） | `0` 成功；`1` 当前为全内存模式（无操作）；`-1` `engine == NULL` |
| `int32_t tb_convert_coord(double lon, double lat, const char *from_coord, const char *to_coord, double *out_lon, double *out_lat)` | `from_coord`/`to_coord`: `"wgs84"` / `"cgcs2000"` / `"gcj02"` / `"bd09"` | `0` 成功；`-1` 空指针；`-2` 坐标越界或类型无效 |
| `void tb_engine_close(tb_engine_t *engine)` | `engine`: 引擎句柄（允许传 `NULL`） | 所有查询结束后调用一次释放资源 |

```c
// 并发查询前挂载扩展目录、指定覆盖分片与附加多语言包
tb_engine_t *engine = tb_engine_open_mmap("data/boundaries.fgb");
if (engine) {
    tb_engine_attach_extension_dir(engine, "data/extensions");
    tb_engine_attach_extension(engine, "data/hotfix/440305_adm5.fgb");
    tb_engine_load_i18n_dir(engine, "data/i18n_44_zh");
}
```

> **注意**：`mmap` 引擎运行期间，底层 `.fgb` 与发布目录文件必须保持只读不可变。更新数据时请写入新目录并新建句柄切换，切勿原地覆盖已打开文件。

---

## 3. C ABI：坐标反查行政区划（`tb_resolve_json`）

```c
int32_t tb_resolve_json(
    const tb_engine_t *engine,
    double lon,
    double lat,
    const char *options,
    char *output,
    size_t capacity,
    size_t *required
);
```

### 3.1 输入参数表

| 参数 | 类型 | 必填 / 约束 | 说明 |
| --- | --- | --- | --- |
| `engine` | `const tb_engine_t *` | 必填，非空 | 已打开的引擎句柄 |
| `lon` | `double` | 必填，`[-180.0, 180.0]` 有限浮点数 | 经度（NaN / Inf 或越界返回 `-2`） |
| `lat` | `double` | 必填，`[-90.0, 90.0]` 有限浮点数 | 纬度（NaN / Inf 或越界返回 `-2`） |
| `options` | `const char *` | 可选（传 `NULL` 使用默认值） | UTF-8 JSON 字符串，字段详见下表 |
| `output` | `char *` | 探测长度时可传 `NULL` | 接收结果 JSON 的调用方缓冲区（不可与输入指针重叠） |
| `capacity` | `size_t` | 探测长度时传 `0` | `output` 可用字节容量 |
| `required` | `size_t *` | 必填，非空 | 写回完整 JSON 所需字节数（**含结尾 `\0`**）；发生错误时写回 `0` |

`options` JSON 字段（均为可选）：

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `coord_type` | `string` | `"wgs84"` | 输入坐标系：`"wgs84"`、`"gcj02"`、`"bd09"` |
| `allow_snap` | `bool` | `true` | 是否启用近岸/岛屿测地线吸附；严格判定面内命中须设为 `false` |
| `snap_threshold_meters` | `number` | `50000.0` | 最大吸附半径（米），有效范围 `(0, 100000]` |
| `lang` | `string \| null` | `null` | 目标语言代码（如 `"zh"`、`"zh-hk"`、`"en"`、`"ja"`、`"fr"`），决定 `display_names` 与多语言格式化地址 |

### 3.2 返回状态码

| 状态码 | 含义与调用方处理 |
| --- | --- |
| `0` | 成功：`output[0..required-1]` 为完整 NUL 结尾 UTF-8 JSON |
| `1` | `output` 缓冲区不足（或 `output == NULL` 探测模式）：按 `*required` 分配内存后重试 |
| `-1` | 指针契约错误（`engine == NULL`、`required == NULL`、`capacity > 0` 但 `output == NULL`，或非 UTF-8） |
| `-2` | 坐标越界/非有限数值，或 `options` JSON / 参数非法 |
| `-3` | 内部 JSON 序列化失败 |

### 3.3 返回 JSON 字段结构（`ResolveResult`）

| 字段 | JSON 类型 | 说明 |
| --- | --- | --- |
| `stable_id` | `string \| null` | 命中的最深层实体唯一标识（`disputed_area` / `no_match` 时为 `null`） |
| `match_type` | `string` | `"exact"`（精确命中）、`"nearest_snap"`（边界吸附）、`"disputed_area"`（严格模式跨界微缝隙）、`"no_match"`（未命中） |
| `resolved_level` | `integer \| null` | 命中深度：`0` (`adm0`) .. `5` (`adm5`)；未命中/争议区为 `null` |
| `formatted_address` | `string` | 按目标 `lang` 格式化的完整行政地址 |
| `formatted_address_en` | `string` | 标准英文完整地址（由小到大逗号分隔） |
| `adm0` | `AdminUnit` | 国家/地区层级（必存在；未命中或争议区时 `adm0.code == "ZZ"`） |
| `adm1` .. `adm5` | `AdminUnit` | 省/州、市、区县、街镇、村居层级对象（为 `None` 时字段省略不输出） |
| `hierarchy_codes` | `string[]` | 从 `adm0` 到最深层级的 `code` 数组；`no_match`/`disputed_area` 时为 `[]` |
| `display_names` | `object` | 各层级译名映射 `{"adm0": {"name": "...", "language": "..."}, ...}` |
| `snap_distance_meters` | `number` | 到最近边界的测地线距离（仅 `nearest_snap` / `disputed_area` 时存在） |
| `latency_us` | `integer` | 本次查询耗时（微秒） |

其中 `AdminUnit` 对象包含：`stable_id`（`string`）、`code_scheme`（`string`）、`code`（`string`）、`name`（`{"zh": "...", "en": "...", "local"?: "..."}`）与可选 `local_type`（`string`）。

完整返回 JSON 示例：

```json
{
  "stable_id": "sample_district",
  "display_names": {
    "adm0": { "name": "Synthetic", "language": "en" },
    "adm1": { "name": "Sample Province", "language": "en" },
    "adm3": { "name": "Sample District", "language": "en" }
  },
  "match_type": "exact",
  "resolved_level": 3,
  "formatted_address": "Synthetic Sample Province Sample District",
  "formatted_address_en": "Sample District, Sample Province, Synthetic",
  "adm0": {
    "stable_id": "sample_country",
    "code_scheme": "synthetic",
    "code": "XX",
    "name": { "zh": "合成国家", "en": "Synthetic", "local": "Synthetic" }
  },
  "adm1": {
    "stable_id": "sample_province",
    "code_scheme": "synthetic",
    "code": "XX-01",
    "name": { "zh": "样本省", "en": "Sample Province", "local": "Sample Province" }
  },
  "adm3": {
    "stable_id": "sample_district",
    "code_scheme": "synthetic",
    "code": "XX-01-01",
    "name": { "zh": "样本区", "en": "Sample District", "local": "Sample District" }
  },
  "hierarchy_codes": ["XX", "XX-01", "XX-01-01"],
  "latency_us": 18
}
```

---

## 4. C ABI：完整原精度边界反查（`tb_boundary_json`）

```c
int32_t tb_boundary_json(const tb_engine_t *engine, const char *query, tb_json_t **result);
const char *tb_json_data(const tb_json_t *result);
size_t tb_json_length(const tb_json_t *result);
void tb_json_free(tb_json_t *result);
```

### 4.1 输入参数与 `query` JSON 筛选字段

- `engine`：已打开的引擎句柄（必填）。
- `query`：UTF-8 JSON 字符串（`BoundaryQuery`）；**传 `NULL` 或 `"{}"` 表示显式导出全库全部要素**。若传入非空白查询，须至少提供以下一个非空白字段，**传入未知字段或空白字符串将返回 `-2`**：

| `query` 字段 | 类型 | 说明 |
| --- | --- | --- |
| `stable_id` | `string` | 精确实体唯一标识（推荐直接复用 `tb_resolve_json` 返回值，$O(1)$ 命中） |
| `adm0` | `string` | 国家/地区 `adm0.code`（如 `"CN"`、`"FR"`、`"US"`） |
| `code_scheme` | `string` | 代码体系标识（如 `"gb2260"`、`"wof"`、`"synthetic"`） |
| `code` | `string` | 行政代码（如 `"440305"`） |
| `name` | `string` | 政区中/英/本地名称或常用后缀简称（大小写无关） |
| `adm1` / `adm2` / `adm3` / `adm4` / `adm5` | `string` | 各上级/本级名称或代码消歧条件 |
| `bbox` | `number[4]` | 视口包围盒 `[min_lon, min_lat, max_lon, max_lat]`（WGS-84 范围且 `min_lon <= max_lon`） |
| `max_level` | `integer` | 最大行政深度限制：`0`..=`5` |

### 4.2 返回状态码与输出结构

| 状态码 | 含义 |
| --- | --- |
| `0` | 成功：`*result` 指向完整原精度 GeoJSON `FeatureCollection` UTF-8 缓冲；须使用 `tb_json_free` 释放 |
| `-1` | 指针契约错误（`engine == NULL`、`result == NULL`、`*result` 未先清空为 `NULL` 等） |
| `-2` | `query` 非法 JSON、包含未知字段、空白过滤条件、越界 `bbox` 或 `max_level > 5` |
| `-3` | JSON 序列化错误 |
| `-4` | 完整结果缓冲区分配或长度超出限制 |

输出 JSON 为标准 RFC 7946 `FeatureCollection`：
- 顶层：`{"type": "FeatureCollection", "numberReturned": <usize>, "features": [...]}`
- 每个 `Feature` 包含：`type` (`"Feature"`)、`id` (`stable_id`)、`bbox` (`[f64; 4]`)、`geometry` (`{"type": "MultiPolygon", "coordinates": ...}`)、以及 `properties`（`schema_version`、`id`、`stable_id`、`source_id`、`code`、`name`、`name_en`、`level`、`formatted_address`、`formatted_address_en`、`adm0`、`adm1`..`adm4`、可选 `adm5`、`centroid` `[lon, lat]`）。

C 示例调用代码：

```c
tb_json_t *res = NULL;
const char *q = "{\"stable_id\":\"sample_district\"}";
if (tb_boundary_json(engine, q, &res) == 0) {
    const char *json = tb_json_data(res);
    size_t len = tb_json_length(res); // 不含结尾 NUL
    /* 消费 json[0..len) */
    tb_json_free(res);
}
```

> **内存说明**：`tb_boundary_json` 会在 SDK 内部一次性分配完整结果内存（无流式分页）；低内存设备上请务必通过 `stable_id`、`code`、`bbox` 或 `max_level` 限定查询范围，并通过 `tb_engine_set_cache_budget_bytes` 控制 `mmap` 缓存上限。

### 4.3 独立 C 示例编译运行

[`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c) 与 [`examples/sdk/CMakeLists.txt`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/CMakeLists.txt) 支持源码仓与解压后的发布包目录：

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT=.
cmake --build temp/cmake-sdk --config Release
./temp/cmake-sdk/Release/sdk_example target/sample.fgb target/out.geojson
```

---

## 5. Python SDK 安装、库定位与完整 API 参考

### 5.1 安装方式

```bash
# 方式 A：从 GitHub Release 解压后的发布目录安装（目录内自带 python/）
python -m pip install ./python

# 方式 B：从源码仓构建 wheel 安装
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# 方式 C：源码仓开发模式安装
python -m pip install -e bindings/python
```

### 5.2 原生动态库定位优先级

`TerraBoundEngine` 按以下顺序定位 `terrabound_ffi` 动态库，可通过只读属性 `tb.library_path` 核查实际路径：
1. 显式 `library_path=...` 参数（不存在立即抛 `FileNotFoundError`）；
2. 环境变量 `TERRABOUND_LIB`（路径缺失立即抛 `FileNotFoundError`，不静默回退）；
3. `release=True` 时 `release.json` 同级目录下的 `bin/` 或 `lib/`；
4. 源码仓内自动扫描 `target/release` 与 `target/debug`（两者同时存在时优先选择修改时间更新的产物）。
5. 自动校验 `tb_abi_version() == 1`（`EXPECTED_ABI_VERSION`），不匹配时抛出 `TerraBoundError`。

### 5.3 Python API 输入参数与返回值详解

#### `TerraBoundEngine(path, *, mode="in_memory", release=False, cache_mb=None, library_path=None, extensions=None, extension_dir=None, i18n_dirs=None)`

| 参数 | 类型与默认值 | 说明 |
| --- | --- | --- |
| `path` | `str \| Path`（必填） | 数据集路径（`.fgb` / `.geojson`），或当 `release=True` 时传 `release.json` 路径 |
| `mode` | `str = "in_memory"` | 执行模式：`"in_memory"` 或 `"mmap"`（非法值抛 `ValueError`） |
| `release` | `bool = False` | 设为 `True` 时将 `path` 视为 `release.json`，校验全部文件 SHA-256 并加载随包词典 |
| `cache_mb` | `int \| None = None` | 设置共享 `mmap` / 叠加层 LRU 几何缓存上限（MiB；默认 64 MiB） |
| `library_path` | `str \| Path \| None = None` | 显式指定原生动态库路径 |
| `extensions` | `Sequence[str \| Path] \| None = None` | 按顺序追加挂载的 ADM4–ADM5 扩展 `.fgb` 分片列表（后挂载覆盖前者） |
| `extension_dir` | `str \| Path \| None = None` | 扩展 `.fgb` 分片目录（早于 `extensions` 加载；若存在 `extensions.json` 按其配置加载） |
| `i18n_dirs` | `Sequence[str \| Path] \| None = None` | 按顺序校验并事务式合并的多语言包目录列表 |

- 只读属性：`tb.library_path -> Path`、`tb.version -> str`（静态库版本字符串）。
- 运行期挂载方法（请在并发查询前调用）：
  - `tb.attach_extension(path: str | Path) -> None`
  - `tb.attach_extension_dir(extension_dir: str | Path) -> None`
  - `tb.load_i18n_dir(i18n_dir: str | Path) -> None`
- 资源管理：支持 `with TerraBoundEngine(...) as tb:` 上下文管理，或显式调用 `tb.close()`。详见 [运行期 ADM4–ADM5 扩展切片](../../engine/extensions-adm4-adm5/)。

挂载扩展目录、显式覆盖分片与区域语言包示例：

```python
with TerraBoundEngine(
    "data/boundaries.fgb",
    mode="mmap",
    cache_mb=128,
    extension_dir="data/extensions",
    extensions=["data/hotfix/440305_adm5.fgb"],
    i18n_dirs=["data/i18n_44_zh"],
) as tb:
    res = tb.resolve(113.95, 22.54, lang="zh-CN")
    print(res["adm4"], res.get("adm5"))
```

#### `tb.resolve(lon, lat, *, coord_type="wgs84", allow_snap=True, snap_threshold_meters=50000.0, lang=None) -> dict`

| 参数 | 类型与默认值 | 说明 |
| --- | --- | --- |
| `lon`, `lat` | `float`（必填） | 经度 `[-180, 180]`、纬度 `[-90, 90]` |
| `coord_type` | `str = "wgs84"` | `"wgs84"` / `"gcj02"` / `"bd09"` |
| `allow_snap` | `bool = True` | 是否允许边界吸附 |
| `snap_threshold_meters` | `float = 50000.0` | 最大吸附距离（米，上限 `100000.0`） |
| `lang` | `str \| None = None` | 目标语言代码（如 `"zh"`、`"zh-hk"`、`"en"`、`"ja"`） |

- **返回值**：解析为 Python `dict`，键与上文 [`ResolveResult` 返回 JSON 字段表](#33-返回-json-字段结构resolveresult) 完全一致；失败（如越界坐标）抛出 `TerraBoundError`。

#### `tb.boundary(query=None, *, coord_type=None, output_coord_type=None) -> dict`

| 参数 | 类型与默认值 | 说明 |
| --- | --- | --- |
| `query` | `dict \| None = None` | 筛选字典，支持键同 [`BoundaryQuery` 筛选字段表](#41-输入参数与-query-json-筛选字段)；`None` 或 `{}` 导出全库 |
| `coord_type` | `str \| None = None` | 可选，指定筛选条件中 `bbox` 的输入坐标系（`"wgs84"` / `"gcj02"` / `"bd09"`） |
| `output_coord_type` | `str \| None = None` | 可选，指定输出几何的坐标系（`"wgs84"` / `"cgcs2000"` / `"gcj02"` / `"bd09"`） |

- **返回值**：标准 GeoJSON `FeatureCollection` 字典（`{"type": "FeatureCollection", "numberReturned": int, "features": [...]}`）。

#### `tb.convert_coord(lon, lat, from_coord, to_coord) -> tuple[float, float]`

在 `"wgs84"`、`"cgcs2000"`、`"gcj02"` 与 `"bd09"` 之间转换经纬度坐标，返回 `(out_lon, out_lat)`，输入无效时抛出 `TerraBoundError`。

#### 缓存控制方法

- `tb.set_cache_budget_bytes(num_bytes: int) -> bool`：动态调整 `mmap` LRU 缓存字节上限（`0` 清空并禁用；返回 `True` 表示生效，`False` 表示当前为 `in_memory` 模式）。
- `tb.set_cache_budget_mb(mb: int) -> bool`：按 MiB 调整缓存预算的便捷封装。

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap", cache_mb=64) as tb:
    print("Loaded library:", tb.library_path, "version:", tb.version)
    hit = tb.resolve(0.5, 0.5, allow_snap=False, lang="zh")
    assert hit["match_type"] == "exact"
    boundary = tb.boundary({"stable_id": hit["stable_id"]})
    assert boundary["numberReturned"] == 1
```
