#!/usr/bin/env python3
"""Pack selected components of the CentOS 7 build into an overlayable tar."""
import argparse
import hashlib
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

RECIPE = Path(__file__).resolve().parent
ROOT = "pyslang-12.2.0-centos7-x86_64-cp312"
GROUPS = {
    "recipe": "one-command build and verification scripts, locks, documentation",
    "source": "slang Git bundle at the pinned upstream tag",
    "deps": "fmt, regex, tomlplusplus, nanobind, robin-map source",
    "image": "PyPA manylinux2014 image and its manifest",
    "compiler": "CentOS GCC 11 RPMs and the GCC header backport",
    "python": "standalone CPython 3.12",
    "build-tools": "CMake, Ninja, scikit-build-core, auditwheel and Python dependencies",
    "isolation": "PRoot and umoci",
    "tests": "pytest and its dependencies",
    "wheels": "prebuilt runtime wheels and their SHA256SUMS",
}
BUILD_GROUPS = set(GROUPS) - {"wheels"}
RECIPE_FILES = (
    "README.md", "RELEASING.md", "build.sh", "enter.sh", "inputs.sha256",
    "oci-layout.py", "offline-build.sh", "package.py", "rebuild.sh", "smoke.py",
    "sources.json", "verify.sh", "wheel-licenses.py",
)


def group_for(name):
    directory = name.split("/", 1)[0]
    return {
        "slang.bundle": "source", "deps": "deps",
        "image": "image", "image.json": "image", "image-config.json": "image",
        "rpms": "compiler", "gcc-lwg3657.patch": "compiler",
        "cpython312.tgz": "python", "pip": "build-tools",
        "proot": "isolation", "umoci": "isolation", "test": "tests",
    }[directory]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_bundle(record, staging, repository):
    # Git pack bytes can vary across Git versions and repository layouts.
    # Verify the object IDs instead of assuming a specific pack encoding.
    tag = "refs/tags/" + record["tag"]
    for ref, expected in [(tag, record["tag_object"]), (tag + "^{}", record["commit"])]:
        actual = subprocess.check_output(
            ["git", "-C", str(repository), "rev-parse", ref], text=True
        ).strip()
        if actual != expected:
            raise ValueError(f"Expected {ref} at {expected}, found {actual}")
    bundle = staging / "slang.bundle"
    subprocess.run(["git", "-C", str(repository), "bundle", "create", str(bundle), tag],
                   check=True)
    subprocess.run(["git", "-C", str(repository), "bundle", "verify", str(bundle)],
                   check=True, stdout=subprocess.DEVNULL)
    return bundle


def get_input(record, inputs, staging, fetch, slang_repo):
    name = record["path"]
    if name == "slang.bundle":
        if inputs and (inputs / name).is_file() and sha256(inputs / name) == record["sha256"]:
            return inputs / name
        if slang_repo is not None:
            return source_bundle(record, staging, slang_repo)
        if not fetch:
            raise ValueError("Missing inputs/slang.bundle. Supply --input-dir, --slang-repo, or --fetch.")
        with tempfile.TemporaryDirectory(prefix="slang-source-", dir=staging) as temporary:
            repository = Path(temporary) / "slang"
            subprocess.run(
                ["git", "clone", "--single-branch", "--branch", record["tag"],
                 record["source"], str(repository)],
                check=True,
            )
            return source_bundle(record, staging, repository)

    path = inputs / name if inputs else None
    if path is None or not path.is_file():
        if not fetch:
            raise ValueError(f"Missing inputs/{name}. Supply --input-dir or use --fetch.")
        path = staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--retry", "3", "--retry-all-errors", "--output", str(path),
                        record["url"]], check=True)
    if sha256(path) != record["sha256"]:
        raise ValueError(f"SHA-256 mismatch for {path}")
    return path


def add_file(archive, path, name, executable=False):
    entry = archive.gettarinfo(str(path.resolve()), f"{ROOT}/{name}")
    if not entry.isfile():
        raise ValueError(f"Expected regular file: {path}")
    entry.mode = 0o755 if executable or path.stat().st_mode & 0o111 else 0o644
    entry.uid = entry.gid = 0
    entry.uname = entry.gname = ""
    entry.mtime = 1795186165
    with path.open("rb") as stream:
        archive.addfile(entry, stream)


def add_wheels(archive, directory):
    manifest = directory / "SHA256SUMS"
    names = set()
    for line in manifest.read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        if Path(name).name != name or not name.endswith(".whl") or name in names:
            raise ValueError(f"Invalid wheel manifest entry: {name}")
        names.add(name)
        path = directory / name
        if sha256(path) != expected:
            raise ValueError(f"SHA-256 mismatch for {path}")
        add_file(archive, path, f"wheels/{name}")
    if len(names) != 2 or not all(
        any(name.startswith(prefix) for name in names)
        for prefix in ("pyslang-12.2.0-", "nanobind_backend-1.0.0-")
    ):
        raise ValueError("SHA256SUMS must list the pinned pyslang and nanobind-backend wheels")
    add_file(archive, manifest, "wheels/SHA256SUMS")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Components:\n" + "\n".join(f"  {k:12} {v}" for k, v in GROUPS.items())
        + "\n  all          all build components, excluding prebuilt wheels",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--include", nargs="+", choices=[*GROUPS, "all"], action="extend",
                        required=True)
    parser.add_argument("--input-dir", type=Path, help="directory containing cached locked inputs")
    parser.add_argument("--fetch", action="store_true", help="download selected missing inputs")
    parser.add_argument("--slang-repo", type=Path, help="local slang Git clone with the pinned release tag")
    parser.add_argument("--wheel-dir", type=Path, help="wheel directory containing SHA256SUMS")
    parser.add_argument("--output", type=Path, required=True, help="new .tar file")
    args = parser.parse_args()
    selected = set(args.include)
    if "all" in selected:
        selected = (selected - {"all"}) | BUILD_GROUPS
    if "wheels" in selected and args.wheel_dir is None:
        parser.error("--include wheels requires --wheel-dir")

    try:
        output = args.output.resolve()
        if output.exists():
            raise FileExistsError(output)
        records = json.loads((RECIPE / "sources.json").read_text())
        with tempfile.TemporaryDirectory(prefix=".pyslang-pack-", dir=output.parent) as temp:
            staging = Path(temp)
            draft = staging / "package.tar"
            with tarfile.open(draft, "w", format=tarfile.PAX_FORMAT) as archive:
                if "recipe" in selected:
                    for name in RECIPE_FILES:
                        add_file(archive, RECIPE / name, f"centos7/{name}")
                    for directory in ("licenses", "evidence"):
                        for path in sorted((RECIPE / directory).rglob("*")):
                            if path.is_file():
                                add_file(archive, path, f"centos7/{path.relative_to(RECIPE)}")
                    add_file(archive, RECIPE / "offline-build.sh", "build.sh", executable=True)
                for record in records:
                    name = record["path"]
                    if group_for(name) in selected:
                        path = get_input(record, args.input_dir, staging, args.fetch, args.slang_repo)
                        add_file(archive, path, f"inputs/{name}", name in {"proot", "umoci"})
                        if staging in path.parents:
                            path.unlink()
                if "wheels" in selected:
                    add_wheels(archive, args.wheel_dir)
            # A hard link publishes the finished file without replacing an existing archive.
            output.hardlink_to(draft)
        print(f"{output} ({output.stat().st_size / 1024**2:.2f} MiB)")
        print("Included:", ", ".join(group for group in GROUPS if group in selected))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Packaging failed: {error}\n")


if __name__ == "__main__":
    main()
