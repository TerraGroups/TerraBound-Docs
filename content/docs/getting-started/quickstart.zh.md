---
title: 5 分钟快速上手
description: 编译工作区、生成示例 FlatGeobuf 数据集，并体验 CLI、HTTP 服务与 Docker 部署。
weight: 20
---

## 环境要求

- **Rust**（稳定版工具链，2021 Edition）
- **Python 3.11+**（可选，用于 Python SDK、拓扑审计器与集成测试）

## 1. 编译与测试

```bash
git clone https://github.com/TerraGroups/TerraBound.git
cd terrabound
cargo build --workspace --locked
cargo test --workspace --locked
```

## 2. 使用公开样本完成端到端验证

使用内置 MIT 合成测试样本 `data/sample/sample.geojson`（方形测试区 `[0, 0]–[1, 1]`，`stable_id = "sample_district"`）：

```bash
# 1. 编译 GeoJSON 为带空间索引的 FlatGeobuf (.fgb)
cargo run --locked -p terrabound-FGBbuilder -- --input data/sample/sample.geojson --output target/sample.fgb

# 2. 精确命中 (0.5, 0.5) -> match_type="exact", stable_id="sample_district", resolved_level=3, adm0.code="FR"
cargo run --locked -p terrabound-cli -- resolve --data target/sample.fgb --mode mmap --lon 0.5 --lat 0.5 --snap false --json

# 3. 样本范围外无匹配 (10.0, 10.0) -> match_type="no_match", stable_id=null, adm0.code="ZZ"
cargo run --locked -p terrabound-cli -- resolve --data target/sample.fgb --mode mmap --lon 10.0 --lat 10.0 --snap false --json

# 4. 按点查询返回的 stable_id 精确取回完整 GeoJSON 边界
cargo run --locked -p terrabound-cli -- boundary --data target/sample.fgb --mode mmap --stable-id sample_district --geojson

# 5. 查看数据集模式、要素数与空间包围盒
cargo run --locked -p terrabound-cli -- info --data target/sample.fgb --mode mmap
```

## 3. 启动 HTTP 微服务

```bash
# 直接加载单文件原精度 FGB
cargo run --locked -p terrabound-server -- --data target/sample.fgb --mode mmap --host 127.0.0.1 --port 8080

# 或构建并挂载 L0–L3 多级 LOD 目录（默认强制校验 boundaries.fgb 存在以保证点查询原精度）
cargo run --locked -p terrabound-FGBbuilder -- --input data/sample/sample.geojson --lod-dir temp/lods
cargo run --locked -p terrabound-server -- --lod-dir temp/lods --mode mmap --host 127.0.0.1 --port 8080
```

### Docker 启动

```bash
docker build -t terrabound-server .
docker run --rm -p 8080:8080 terrabound-server
```

## 下一步

- 通过 C/C++ 或 Python 嵌入引擎：[SDK 快速入门](../../sdk/quickstart/)
- 构建全球/中国真实行政区划与多语言词典：[数据采集与词典总览](../../data-pipelines/overview/)
- 查阅完整 HTTP/C ABI 字段、错误码与生产运维规范：[Schema 与接口规范](../../reference/schema/)
