# Wheel license notices

The wheel preparation script copies the files in `common` and the matching
distribution directory into each wheel's `.dist-info/licenses/`. The source
versions and the scope of the included notices are listed below.

| Material | Provenance |
| --- | --- |
| slang MIT license and Boost license text | [slang v12.2, commit 1130e4d42](https://github.com/MikePopoloski/slang/tree/1130e4d42f799d2915b3253dfa9ff429f8cd3e14), including vendored Boost and Martin Moene's expected-lite |
| Boost.Regex | [MikePopoloski/regex, commit 2b3ac083](https://github.com/MikePopoloski/regex/tree/2b3ac0834f31086c6e3c0e0ceb8516e427d5c39d), Boost Software License 1.0 |
| fmt | [fmtlib/fmt, commit 1be298e1](https://github.com/fmtlib/fmt/tree/1be298e1bd68957e4cd352e1f676f00e07dcfb57), MIT |
| tomlplusplus | [marzer/tomlplusplus, commit 30172438](https://github.com/marzer/tomlplusplus/tree/30172438cee64926dc41fdd9c11fb3ba5b2ba9de), MIT |
| BS.thread_pool | [Barak Shoshany, v5.1.0](https://github.com/bshoshany/thread-pool/tree/v5.1.0), MIT |
| nanobind | [wjakob/nanobind, commit db4827f0](https://github.com/wjakob/nanobind/tree/db4827f06f6f1680e5d4004c95fc8d69299dba8b), BSD-3-Clause |
| robin-map | [Tessil/robin-map, commit 4ec1bf19](https://github.com/Tessil/robin-map/tree/4ec1bf19c6a96125ea22062f38c2cf5b958e448e), MIT |
| pybind11 | [pybind/pybind11, v3.0.1](https://github.com/pybind/pybind11/tree/v3.0.1), BSD-3-Clause notice for portions adapted by nanobind |
| GCC runtime support | [GCC 11.2](https://gcc.gnu.org/releases.html), GPLv3 and GCC Runtime Library Exception 3.1, for library code incorporated by the GCC 11 build |

The Linux system shared libraries are resolved at runtime. The notices here
cover the dependency wheels. SVX itself is distributed under its own license. See the wheel build
and CentOS 7 verification records in `../evidence/`.
