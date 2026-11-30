# 在 CentOS 7 上从源码构建 pyslang 12.2.0

本目录为 SVX 的 CentOS 7 可选依赖构建配方，用于 `manifest` extra 的 SystemVerilog 源码分析。Slang 源码从上游 Git 获取。官方标签 `v12.2` 对应提交 `1130e4d42f799d2915b3253dfa9ff429f8cd3e14`，标签对象为 `e0cd2db0041e8be66aa3e7b0d8d76793f19b3461`。构建时从输入包的 Git bundle 检出并核对这两个对象。源码、PyPI 元数据和生成的本地二进制可以分别追溯。[上游正式发布](https://github.com/MikePopoloski/slang/releases/tag/v12.2) · [PyPI 正式发布](https://pypi.org/project/pyslang/12.2.0/)

## 在已准备好的虚拟机上使用

以普通用户登录 CentOS 7。源码、解释器、编译器和产物都由配方放在独立工作目录内。

```bash
cd /path/to/pyslang-build
bash centos7/rebuild.sh
bash centos7/verify.sh
```

单独执行 `bash centos7/enter.sh` 可进入编译环境。环境内的 `/job/src/slang` 是发布标签的 Git 检出，`/job/slang-build` 是可增量编译的 CMake 目录，`/job/wheels` 对应虚拟机任务目录的 `wheels/`。在该 shell 中可运行 `git -C /job/src/slang describe --tags --exact-match`、`python -V` 和 `g++ --version`。用 `exit` 返回目标系统。

## 在 macOS 或 Linux 上按组件打包

在 SVX 仓库根目录使用 Python 3.12 运行 `tools/pyslang-centos7/package.py --help` 查看组件。每个组件可独立选择，可以把生成的 tar 解包到同一个目录叠加。脚本只读取所选组件。已有构建输入可通过 `--input-dir` 提供，`--fetch` 只下载所选且缺少的输入，并对照锁定的 SHA-256 校验。源代码组件从 `--slang-repo` 指定的本地 Slang Git 克隆构造 bundle，也可通过 `--fetch` 获取固定的官方标签。两种路径都校验标签对象和提交。

```bash
# 小包，仅构建配方与上游源码及历史
python3.12 tools/pyslang-centos7/package.py --include recipe source \
  --slang-repo /path/to/slang --output source-and-recipe.tar

# 按需准备完整离线构建包
python3.12 tools/pyslang-centos7/package.py --include all --fetch --output centos7-offline.tar

# 只交付已编译的两个 wheel 及校验值
python3.12 tools/pyslang-centos7/package.py --include wheels --wheel-dir /path/to/wheels --output wheels.tar
```

`all` 包含 `recipe source deps image compiler python build-tools isolation tests`。其中 `tests` 可省略，构建后仍执行导入、解析和 ELF 验收。其余构建组件需通过同一个归档或多个归档叠加提供。一份完整包解开后，普通用户即可在 CentOS 7 x86_64 运行一键入口。宿主需提供 Bash、GNU tar、sha256sum、rpm2cpio、cpio、flock、rpm、readelf 和 ldd，并允许当前用户跟踪自己的进程。请预留至少 5 GiB 可用空间。

```bash
tar -xf centos7-offline.tar
bash pyslang-12.2.0-centos7-x86_64-cp312/build.sh
```

入口验证结束后将两个 wheel 和 `SHA256SUMS` 写到 `wheels/`，完整日志写到 `offline-build.log`。源码构建无需网络、Docker 或 sudo。[GitHub 发布说明](RELEASING.md)

脚本先按 `inputs.sha256` 核验所有输入，再以普通用户解包 PyPA manylinux2014 镜像，把 CentOS Developer Toolset 11 解到镜像内，启动 PRoot，在固定的 `/job` 路径中编译。每次进入均使用独立的环境变量。PRoot 的 ptrace 模式适配目标机的 3.10 内核。默认同时执行两个编译任务，可用 `JOBS=1 bash /path/to/svx/tools/pyslang-centos7/rebuild.sh` 降低内存峰值。验证脚本在构建环境外新建 venv，使用目标机系统动态库加载两个本地 wheel。

| 组件 | 固定输入 |
| --- | --- |
| 构建与验收解释器 | CPython 3.12.16，astral-sh/python-build-standalone 的 20261124 x86_64 GNU 构建 |
| Linux 用户空间 | PyPA manylinux2014_x86_64，镜像清单 SHA-256 `e41a4e96b1e908740d0664bcaba34455a81c7219f0c0b3e093abdc058a52f551` |
| 编译器及工具 | CentOS devtoolset-11 GCC 11.2.1、binutils 2.36.1、CMake 3.31.6、Ninja 1.11.1.4、auditwheel 6.4.2 |
| Python 前后端 | pyslang 12.2.0 使用 cp311-abi3，nanobind-backend 1.0.0 使用 cp312-cp312，两者一起供普通 CPython 3.12 使用 |
| 后端源码 | wjakob/nanobind `v3.0.1`，提交 `db4827f06f6f1680e5d4004c95fc8d69299dba8b`，包含其指定的 robin-map 子模块 |
| C++ 源码依赖 | fmt 12.2.0、上游指定的 MikePopoloski/regex boost-1.91.0、tomlplusplus v3.4.0，各自固定到提交 |

具体下载地址、提交和 SHA-256 见 [输入来源](sources.json) 与 [文件校验清单](inputs.sha256)。CentOS 的 GCC 11.2.1 标准库缺少 `std::hash<std::filesystem::path>`，会在 `Driver.cpp` 编译失败。配方从 GCC 上游 LWG 3657 提交选取 `fs_path.h` 的单个补丁段，仅应用到解包的私有工具链，并检查头文件修改前后的完整 SHA-256。[GCC 修复提交](https://github.com/gcc-mirror/gcc/commit/e3c5e8360b4e4799e1e2daf74282629248690f23) · [编译记录](evidence/gcc-compatibility.txt)

CMake 通过本地源码目录取依赖，pip 使用本地 wheel，构建使用上游提交时间作为 `SOURCE_DATE_EPOCH`。上游的项目版本号保留为 `12.2.0`，本地构建的来源以本目录、构建日志和产物 SHA-256 标识。

## 官方 wheel 的实测限制

2026-11-30 核对 GitHub 和 PyPI 时，最新稳定版为 `v12.2` / `12.2.0`。官方 x86_64 主包使用 `cp311-abi3`，支持普通 CPython 3.12，但 Linux 平台标签最低为 `manylinux_2_27`。目标机直接加载该 ELF 时报告 `libm.so.6: GLIBC_2.27 not found`。其 CPython 3.12 官方后端在同一台机器上报告 `GLIBCXX_3.4.21 not found`。两项测试均使用已按 PyPI SHA-256 校验的原始二进制。[官方 wheel 文件及标签](evidence/official-wheels.txt) · [目标机加载输出](evidence/upstream-on-centos7.txt)

## 验收结果

在目标虚拟机上运行验收，系统为 CentOS Linux 7.9.2009 x86_64、glibc 2.17、系统 libstdc++ 4.8.5，解释器为 CPython 3.12.16。两个本地 wheel 在新建虚拟环境中离线安装，`pip check` 通过。样例成功解析计数器与顶层模块，展开出 `top`，语法与编译诊断均为零。缺少 `endmodule` 的样例产生一条语法诊断。上游 Python 测试 142 项通过，依赖 mypy 和 pyright 的两项静态类型测试跳过。

| 本地包 | Python ABI | 平台 | 最高 glibc 符号 |
| --- | --- | --- | --- |
| pyslang 12.2.0 | `cp311-abi3`，已用 3.12 验证 | `manylinux2014_x86_64` / `manylinux_2_17_x86_64` | `GLIBC_2.14` |
| nanobind-backend 1.0.0 | `cp312-cp312` | `manylinux2014_x86_64` / `manylinux_2_17_x86_64` | `GLIBC_2.16` |

`auditwheel` 确认两者符合 manylinux_2_17。两个 ELF 都是 x86-64，并由目标机系统动态加载器解析 C++ 和 glibc 运行库。abi3audit 0.0.26 确认主包的最低稳定 ABI 为 CPython 3.11。本次运行验收覆盖普通 CPython 3.12 和 x86_64。在同一工作目录用交付脚本增量重跑后，两个 wheel 的 SHA-256 均与第一次构建一致。[目标机验收输出](evidence/centos7-cp312.txt) · [构建及 auditwheel 输出](evidence/wheel-build.txt) · [稳定 ABI 审计](evidence/abi3audit.json) · [发布 wheel 的重建摘要](evidence/release-sha256.txt)

已有 Python 3.12 的用户可直接在虚拟环境里离线安装本地构建的二进制。以下命令在目标机的构建任务目录下执行。

```bash
./python/bin/python3.12 -m venv run-venv
run-venv/bin/python -m pip install --no-index --only-binary=:all: \
    --find-links="$PWD/wheels" pyslang==12.2.0 nanobind-backend==1.0.0
run-venv/bin/python -m pip check
```

要在同一个离线环境中使用 SVX 的源码导出，另备与目标环境匹配的
SVX、SvTypes 和 greenlet wheel，并放入同一个 wheel 目录。选择
已要求 pyslang 12.2 的 SVX 版本后，安装并验证命令入口：

```bash
run-venv/bin/python -m pip install --no-index --only-binary=:all: \
    --find-links="$PWD/wheels" 'svx[manifest]'
run-venv/bin/python -m pip check
run-venv/bin/svx export --help
```

SVX 已在这套 CentOS 7 / CPython 3.12 环境验证离线安装、直接导出、
增量命中、审计和源码集成。首次接入时的 SVX Python 全量回归为
3042 项通过、4 项因缺少系统 C++ 编译器跳过；这 4 项随后使用隔离
编译器补测通过。上面的 142 项结果属于 pyslang 上游，两者并非同一套
测试。CentOS 7 全量回归不属于常态验收。
