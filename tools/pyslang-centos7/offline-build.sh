#!/bin/bash
# In the portable archive this script sits next to inputs/ and centos7/.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ $(uname -sm) != "Linux x86_64" ||
      $(getconf GNU_LIBC_VERSION) != "glibc 2.17" ]]; then
    echo "Run this bundle on CentOS 7 x86_64 (glibc 2.17)." >&2
    exit 1
fi
{
    bash centos7/rebuild.sh &&
    bash centos7/verify.sh &&
    (cd wheels && sha256sum -- *.whl > SHA256SUMS) &&
    printf '\nBuild and verification passed. Wheels: %s/wheels\n' "$PWD"
} 2>&1 | tee offline-build.log
