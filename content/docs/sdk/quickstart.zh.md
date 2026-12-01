---
title: "SDK 快速入门"
description: "编译原生 C ABI 动态库，并使用公开样本数据运行 C 与 Python SDK 独立示例。"
weight: 10
---

本指南介绍如何编译 TerraBound C 动态库（`terrabound_ffi`）、安装 Python SDK，以及使用公开样本或自定义发布包运行独立的 C 与 Python 示例。

---

## 1. 下载预编译发布包或从源码编译

> **使用预编译包**：也可直接从 [GitHub Releases](https://github.com/TerraGroups/TerraBound/releases) 下载对应平台与架构归档（如 `terrabound-v1.0.0-linux-amd64.tar.gz`、`terrabound-v1.0.0-linux-arm64.tar.gz`、`terrabound-v1.0.0-windows-amd64.zip` 等）。解压后的目录结构为 `bin/`（CLI / Server / FGBbuilder 及 Windows `.dll`）、`lib/`、`include/terrabound.h` 与 `python/`（无多余文档/源码文件），可直接跳过本节源码编译步骤。

```bash
# 编译原生动态库（terrabound_ffi）与 FlatGeobuf 编译器
cargo build --release --locked -p terrabound-ffi -p terrabound-FGBbuilder

# 将内置合成样本编译为带空间索引的 FlatGeobuf (.fgb)
cargo run --release --locked -p terrabound-FGBbuilder -- \
  --input data/sample/sample.geojson \
  --output target/sample.fgb
```

`target/release/` 下的构建产物：
- **Windows**：`terrabound_ffi.dll`、`terrabound_ffi.dll.lib`、`terrabound_ffi.lib`
- **Linux**：`libterrabound_ffi.so`、`libterrabound_ffi.a`
- **macOS**：`libterrabound_ffi.dylib`、`libterrabound_ffi.a`

头文件：[`crates/terrabound-ffi/include/terrabound.h`](https://github.com/TerraGroups/TerraBound/blob/main/crates/terrabound-ffi/include/terrabound.h)

---

## 2. C / C++ 接入与独立示例

1. 校验 `tb_abi_version() == TB_ABI_VERSION`（`1`）。
2. 使用 `tb_engine_open_mmap` 打开 `.fgb`、`tb_engine_open_in_memory` 打开 `.geojson`，或使用 `tb_engine_open_mmap_release` 打开经校验的不可变发布包（`release.json`）。
3. 调用 `tb_resolve_json`（调用方缓冲区大小协商）解析坐标，调用 `tb_boundary_json` 查询边界（支持 `stable_id`、`adm0`、`code_scheme`、`code`、`name`、`adm1..adm4`、`bbox`、`max_level`）。
4. 使用 `tb_json_free` 释放边界结果缓冲区，使用 `tb_engine_close` 关闭引擎。

### 使用公开样本运行 [`examples/sdk/sdk_example.c`](https://github.com/TerraGroups/TerraBound/blob/main/examples/sdk/sdk_example.c)

Linux / macOS：

```bash
cc -O2 -Icrates/terrabound-ffi/include examples/sdk/sdk_example.c \
  -Ltarget/release -lterrabound_ffi -o target/sdk_example
LD_LIBRARY_PATH=target/release DYLD_LIBRARY_PATH=target/release \
  ./target/sdk_example target/sample.fgb target/sample-boundary.geojson
```

跨平台 CMake（同时支持源码仓根目录与解包后的 `release.py` 目录）：

```bash
cmake -S examples/sdk -B temp/cmake-sdk -DTERRABOUND_ROOT="$(pwd)"
cmake --build temp/cmake-sdk --config Release
```

默认情况下，`sdk_example` 会自动验证：
- 精确命中 `(0.5, 0.5)` → `match_type == "exact"`、`stable_id == "sample_district"`
- 范围外无匹配 `(10.0, 10.0)` → `match_type == "no_match"`、`resolved_level == null`
- 非法越界坐标 `(200.0, 0.0)` → 返回状态码 `-2`
- 按 `{"stable_id":"sample_district"}` 回查边界 → `numberReturned == 1`

### 真实数据集演示参数

如需验证包含真实区划与多语言词典的自定义发布包（例如中国 `CN_210711` + 日语词典，或爱尔兰 `Cork` 同名消歧），可显式传入参数：

```bash
./target/sdk_example dist/my-release/release.json target/cork.geojson \
  --lon 121.138737 --lat 40.962505 --lang ja --expect-id CN_210711 \
  --query '{"name":"Cork","adm0":"IE","adm1":"85684963"}' --expect-count 2
```

---

## 3. Python SDK 与原生库自动定位

### 安装

```bash
# 从 GitHub Release 解压目录直接安装
python -m pip install ./python

# 或从源码仓构建并安装干净 wheel（推荐用于隔离/CI 环境）
python -m pip wheel --no-deps bindings/python -w temp/wheels
python -m pip install temp/wheels/terrabound-*.whl

# 或在工作区开发期间以可编辑模式安装
python -m pip install -e bindings/python
```

### `TerraBoundEngine` 原生库定位优先级

1. 显式传入的 `library_path=...` 参数。
2. 环境变量 `TERRABOUND_LIB`（若指向不存在的文件则立即抛出 `FileNotFoundError`）。
3. 发布包同级的 `bin/` 或 `lib/` 目录（当 `release=True` 时）。
4. 源码仓 `target/release` 与 `target/debug`（若两者同时存在，优先选择构建时间更新的产物，避免旧 `release` 掩盖新编译的 `debug` 库）。

可通过 `tb.library_path` 确认实际加载的动态库路径：

```python
from terrabound import TerraBoundEngine

with TerraBoundEngine("target/sample.fgb", mode="mmap") as tb:
    print("实际加载动态库:", tb.library_path)
    res = tb.resolve(0.5, 0.5, allow_snap=False)
    assert res["match_type"] == "exact"

    # 点查询 -> 原精度边界 O(1) 唯一串联
    geojson = tb.boundary({"stable_id": res["stable_id"]})
    print("返回要素数:", geojson["numberReturned"])
```

也可以直接运行独立脚本：

```bash
python examples/sdk/python_example.py target/sample.fgb --output target/out.geojson
```

> **内存提示**：`tb_boundary_json` / `tb.boundary(...)` 会在内存中构造完整的 GeoJSON `FeatureCollection`。在内存受限设备上对大数据集查询时，请务必传入精确过滤条件（`stable_id`、`code`、`bbox` 或 `max_level`），并通过 `cache_mb=...` 或 `tb.set_cache_budget_mb(...)` 限制 `mmap` 几何缓存预算。

完整细节请参见 [Schema 与接口规范](../../reference/schema/) 与 [C / C++ 与 Python SDK 详细指南](../guide/)。
