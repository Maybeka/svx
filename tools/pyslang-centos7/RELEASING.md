# 在 GitHub 发布 CentOS 7 构建

SVX 可在自己的 GitHub 仓库发布一条独立的依赖 Release，标签使用
`pyslang-v12.2.0-centos7-cp312.1`。标签指向包含本配方的 SVX 提交。
发布说明标明这两个 wheel 供 SVX 的 `manifest` extra 在 CentOS 7 x86_64 /
CPython 3.12 上使用，并列明官方源码来源
`MikePopoloski/slang@1130e4d42f799d2915b3253dfa9ff429f8cd3e14` 和
`wjakob/nanobind@db4827f06f6f1680e5d4004c95fc8d69299dba8b`。

Release 上传以下三个附件。许可证声明已嵌入两个 wheel，Git 仓库保留[许可证清单](licenses/README.md)。[GitHub Releases 文档](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)

- `pyslang-12.2.0-cp311-abi3-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`
- `nanobind_backend-1.0.0-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`
- `SHA256SUMS`

构建脚本在编译和 auditwheel 修复之后嵌入许可证声明，更新 `METADATA` 和 `RECORD`。一键入口在 CentOS 7 验收通过后生成 `SHA256SUMS`。发布前核对这三个附件的名称和摘要。

在 CentOS 7 x86_64 的 CPython 3.12 虚拟环境中，从附件下载目录运行以下命令：

```bash
sha256sum -c SHA256SUMS
python -m pip install --no-index --only-binary=:all: \
    --find-links=. pyslang==12.2.0 nanobind-backend==1.0.0
python -m pip check
```
