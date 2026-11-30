#!/bin/bash
# Enter the prepared build root from the job directory, or run a command in it.
set -euo pipefail
recipe=$(cd "$(dirname "$0")" && pwd)
job=$(pwd -P)
test -d root-bundle/rootfs
mkdir -p private-home private-tmp
# CentOS 7 kernel 3.10 needs the ptrace-only mode of this PRoot binary.
export PROOT_NO_SECCOMP=1 PROOT_TMP_DIR="$job/private-tmp"
if [[ $# = 0 ]]; then set -- /bin/bash --noprofile --norc -i; fi
exec inputs/proot -0 -r root-bundle/rootfs -b /proc -b /dev -b "$job:/job" \
    -b "$recipe:/recipe" -w /job /usr/bin/env -i HOME=/job/private-home \
    PATH=/job/build-venv/bin:/opt/rh/devtoolset-11/root/usr/bin:/usr/local/bin:/usr/bin:/bin \
    LC_ALL=C TZ=UTC CC=gcc CXX=g++ JOBS="${JOBS:-2}" "$@"
