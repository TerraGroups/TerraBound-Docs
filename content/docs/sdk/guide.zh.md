---
title: "C / C++ 与 Python SDK 详细指南"
description: "terrabound-ffi C ABI 内存管理、Python SDK 封装、动态库定位顺序与不可变发布包接入详解。"
weight: 20
---

本手册面向需要在 C/C++、Python、移动端或嵌入式环境中集成 TerraBound 离线引擎的开发者。

---

## 1. 支持平台与构建目标

本地快速构建当前宿主平台动态库与 FGB 编译器：

```bash
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson --output target/sample.fgb
```

通过 `tools/build/build_sdk.py` 可交叉编译以下平台目标（桌面端含 CLI / Server / Builder / FFI，移动端含 FFI 静态库/动态库）：

| Target | 适用平台 | 交付库文件 | 最低要求 |
| --- | --- | --- | --- |
| `x86_64-pc-windows-msvc` | Windows x64 | `.dll` / `.dll.lib` / `.lib` | Windows 10+，VC++ 运行库 |
| `aarch64-pc-windows-msvc` | Windows ARM64 | `.dll` / `.dll.lib` / `.lib` | Windows 10/11 ARM64 |
| `x86_64-unknown-linux-gnu` | Linux x86-64 | `.so` / `.a` | glibc 2.17+ |
| `aarch64-unknown-linux-gnu` | Linux ARM64 | `.so` / `.a` | glibc 2.17+ |
| `armv7-unknown-linux-gnueabihf` | Linux ARMv7 hard-float | `.so` / `.a` | glibc 2.17+ |
| `x86_64-apple-darwin` | Intel macOS | `.dylib` / `.a` | macOS 11.0+ |
| `aarch64-apple-darwin` | Apple Silicon macOS | `.dylib` / `.a` | macOS 11.0+ |
| `aarch64-linux-android` | Android arm64-v8a | `.so` / `.a` | Android API 24+ |
| `armv7-linux-androideabi` | Android armeabi-v7a | `.so` / `.a` | Android API 24+ |
| `x86_64-linux-android` | Android x86_64 | `.so` / `.a` | Android API 24+ |
| `aarch64-apple-ios` | iOS 真机 ARM64 | `.a` | iOS 13.0+ |
| `aarch64-apple-ios-sim` | Apple Silicon iOS 模拟器 | `.a` | iOS 13.0+ |
| `x86_64-apple-ios` | Intel iOS 模拟器 | `.a` | iOS 13.0+ |

---

## 2. 引擎初始化与加载模式

头文件位于 [`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)。建议在应用启动时初始化一次引擎句柄，并在整个进程生命周期内并发只读复用：

| 函数 | 加载模式 | 语言词典 | 适用场景 |
| --- | --- | --- | --- |
| `tb_engine_open_mmap_release(manifest)` | `mmap` 按需读取 | 自动校验并加载随包词典 | **生产推荐**（低内存、SHA-256 完整性校验） |
| `tb_engine_open_mmap(fgb_path)` | `mmap` 按需读取 | 无外部词典 | 直接加载已编译的 `.fgb`（内置中/英/本地名） |
| `tb_engine_open_in_memory_release(manifest)` | 全内存加载 | 自动校验并加载随包词典 | 内存充裕、追求极限热查吞吐 |
| `tb_engine_open_in_memory(path)` | 全内存加载 | 无外部词典 | 直接加载 GeoJSON 或小规模 `.fgb` |

> **注意**：在引擎句柄打开期间，底层 `.fgb` 与发布目录文件必须保持只读不可变。更新数据时请打包到新目录后切换句柄，切勿原地覆盖已打开的 `.fgb`。

---

## 3. 坐标反查行政区划（`tb_resolve_json`）

- `options` 支持 `coord_type`（`wgs84` / `gcj02` / `bd09`）、`allow_snap`（默认 `true`；严格判定面内命中请设为 `false`）、`snap_threshold_meters`（默认 `50000`，上限 `100000`）与 `lang`。
- 返回状态码：`0` 成功；`1` 缓冲区不足（按写回的 `required` 字节数扩容重试，`required` 含结尾 `\0`）；`-1` 空指针/参数契约错误；`-2` 非法坐标（如经度 `200`）或非法选项；`-3` 序列化错误。
- **结果消费要点**：先判断 `match_type`（`exact` / `nearest_snap` / `no_match`）与 `resolved_level`。当 `match_type == "no_match"` 时，`stable_id` 与 `resolved_level` 均为 `null`，`adm0.code` 为占位码 `"ZZ"`，不可将 `"ZZ"` 当作真实国家。

---

## 4. 按 `stable_id` / 代码 / 名称反查完整边界（`tb_boundary_json`）

支持筛选字段：`stable_id`、`adm0`、`code_scheme`、`code`、`name`、`adm1`、`adm2`、`adm3`、`adm4`、`bbox`、`max_level`（不支持未知或空白字段）。推荐直接用点查询返回的 `stable_id` 精确取回对应实体边界：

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

> **内存与大结果说明**：`tb_boundary_json` 会在 SDK 内部一次性分配完整 GeoJSON 结果内存（无流式分块）；低内存设备上请避免传 `NULL`/`{}` 导出全库，应通过 `stable_id`、`code`、`bbox` 或 `max_level` 限定查询范围，并可通过 `tb_engine_set_cache_budget_bytes` 调整 `mmap` 缓存上限。

### 独立 C 示例编译运行

[`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c) 与 [`examples/sdk/CMakeLists.txt`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/CMakeLists.txt) 默认支持仓库公开样本（`target/sample.fgb`、`data/sample/sample.geojson` 或打包后的样本 `release.json`）：

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT=.
cmake --build temp/cmake-sdk --config Release
./temp/cmake-sdk/Release/sdk_example target/sample.fgb target/out.geojson
```

如需验证包含特定国家与多语言词典的真实数据包，可通过 `--lon`、`--lat`、`--lang`、`--expect-id`、`--query`、`--expect-count` 覆盖预期条件。

---

## 5. Python SDK 安装、库定位与排障

### 安装方式

```bash
# 构建标准 wheel 并安装（CI 与独立虚拟环境推荐）
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# 或源码仓开发模式安装
python -m pip install -e bindings/python
```

### 原生动态库选择优先级

`TerraBoundEngine` 按以下顺序定位 `terrabound_ffi` 动态库，并可通过 `tb.library_path` 核查实际加载文件：
1. 显式传入的 `library_path=...` 参数（不存在立即抛 `FileNotFoundError`）；
2. 环境变量 `TERRABOUND_LIB`（设置了但文件缺失时立即抛 `FileNotFoundError`，不会静默回退到其他目录）；
3. `release=True` 时发布包目录内的 `bin/` 或 `lib/`；
4. 源码仓内运行时自动扫描 `target/release` 与 `target/debug`——若两者同时存在，**优先选择修改时间更新的构建产物**，避免旧 `release` 动态库遮蔽刚编译的 `debug` 动态库。
5. 加载后自动校验 `tb_abi_version() == 1`，版本错配抛出 `TerraBoundError("ABI mismatch: ...")`。

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap") as tb:
    print("Loaded library:", tb.library_path)
    hit = tb.resolve(0.5, 0.5, allow_snap=False)
    boundary = tb.boundary({"stable_id": hit["stable_id"]})
    assert boundary["numberReturned"] == 1
```

也可直接运行独立示例脚本：`python examples/sdk/python_example.py target/sample.fgb`。
