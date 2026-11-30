#!/bin/bash
# Run as an ordinary user in a dedicated directory containing inputs/.
set -euo pipefail
export LC_ALL=C
recipe=$(cd "$(dirname "$0")" && pwd)
job=$(pwd -P)
test "$(uname -sm)" = "Linux x86_64"
exec 9>"$job/.rebuild.lock"
flock -n 9 || { echo "Another rebuild is using $job" >&2; exit 1; }
# The Git bundle is checked by its annotated tag and commit in build.sh.
(
    cd inputs
    include_tests=0
    if [[ -d test ]]; then include_tests=1; fi
    awk -v include_tests="$include_tests" '$2 != "slang.bundle" && ($2 !~ /^test\// || include_tests)' \
        "$recipe/inputs.sha256" | sha256sum --quiet --check
)
test -r inputs/slang.bundle
mkdir -p private-tmp
if [[ ! -x python/bin/python3.12 ]]; then
    staging=$(mktemp -d "$job/.python.XXXXXXXX")
    tar -xzf inputs/cpython312.tgz -C "$staging"
    mv "$staging/python" python
    rmdir "$staging"
fi
if [[ ! -d root-bundle ]]; then
    ./python/bin/python3.12 "$recipe/oci-layout.py" inputs oci
    staging=$(mktemp -d "$job/.rootfs.XXXXXXXX")
    inputs/umoci unpack --rootless --image oci:manylinux2014 "$staging/bundle"
    mv "$staging/bundle" root-bundle
    rmdir "$staging"
fi
header=/opt/rh/devtoolset-11/root/usr/include/c++/11/bits/fs_path.h
if [[ ! -f root-bundle/devtoolset-11.ready ]]; then
    (
        cd root-bundle/rootfs
        for rpm in "$job"/inputs/rpms/*.rpm; do rpm2cpio "$rpm" | cpio -idum --quiet; done
    )
    echo "ecd885190190d96a740844f9199220646e413514da0a3607ef719241911b6339  root-bundle/rootfs$header" | sha256sum --check

    # Apply only GCC's installed header hunk. The second hunk updates a GCC test.
    awk '/^diff --git / { keep = ($3 == "a/libstdc++-v3/include/bits/fs_path.h") } keep' \
        inputs/gcc-lwg3657.patch | bash "$recipe/enter.sh" patch --batch --fuzz=0 --no-backup-if-mismatch "$header"
fi
echo "cf740614040425a343442de71ebbfb17337cb1a98d14399d765c38375c15de6e  root-bundle/rootfs$header" | sha256sum --check
touch root-bundle/devtoolset-11.ready
exec bash "$recipe/enter.sh" /bin/bash /recipe/build.sh
