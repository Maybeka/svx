#!/usr/bin/env python3
"""Embed release license notices in wheels and regenerate their RECORDs."""
import argparse
import base64
import csv
import hashlib
import io
import os
import tempfile
import zipfile
from pathlib import Path

LICENSE_ROOT = Path(__file__).resolve().parent / "licenses"
DISTRIBUTIONS = {"pyslang": "12.2.0", "nanobind_backend": "1.0.0"}
ZIP_DATE = (2026, 11, 20, 16, 9, 24)


def add_record_row(writer, name, data):
    digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=")
    writer.writerow((name, "sha256=" + digest.decode("ascii"), len(data)))


def update_metadata(data, names):
    header, separator, body = data.partition(b"\n\n")
    lines = header.split(b"\n")
    if not separator or lines[0] not in (
        b"Metadata-Version: 2.1", b"Metadata-Version: 2.2", b"Metadata-Version: 2.4"
    ):
        raise ValueError("Unexpected wheel metadata format")
    lines[0] = b"Metadata-Version: 2.4"
    lines = [line for line in lines if not line.startswith(b"License-File: ")]
    lines.extend(f"License-File: {name}".encode() for name in sorted(names))
    return b"\n".join(lines) + separator + body


def add_file(archive, name, data):
    entry = zipfile.ZipInfo(name, ZIP_DATE)
    entry.compress_type = zipfile.ZIP_DEFLATED
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data)


def annotate(wheel):
    distribution, version = wheel.name.split("-")[:2]
    if DISTRIBUTIONS.get(distribution) != version:
        raise ValueError(f"Unexpected distribution or version: {wheel.name}")
    info = f"{distribution}-{version}.dist-info"
    metadata = f"{info}/METADATA"
    record = f"{info}/RECORD"
    license_dir = f"{info}/licenses/"
    sources = {
        path.name: path.read_bytes()
        for directory in ("common", distribution)
        for path in sorted((LICENSE_ROOT / directory).iterdir())
        if path.is_file()
    }
    rows = io.StringIO(newline="")
    writer = csv.writer(rows, lineterminator="\n")

    with tempfile.TemporaryDirectory(prefix=".wheel-licenses-", dir=wheel.parent) as temp:
        draft = Path(temp) / wheel.name
        with zipfile.ZipFile(wheel) as original, zipfile.ZipFile(draft, "w") as updated:
            if {record + ".jws", record + ".p7s"} & set(original.namelist()):
                raise ValueError("Cannot annotate a signed wheel")
            existing = {
                name.removeprefix(license_dir): original.read(name)
                for name in original.namelist()
                if name.startswith(license_dir) and not name.endswith("/")
            }
            for name, data in sources.items():
                if name in existing and existing[name] != data:
                    raise ValueError(f"License would replace different upstream text: {name}")
                existing[name] = data
            if not sources:
                raise ValueError(f"Missing notices for {distribution}")
            for entry in original.infolist():
                name = entry.filename
                if name == record or name.startswith(license_dir) or entry.is_dir():
                    continue
                data = original.read(entry)
                if name == metadata:
                    data = update_metadata(data, existing)
                updated.writestr(entry, data)
                add_record_row(writer, name, data)
            for name, data in sorted(existing.items()):
                add_file(updated, license_dir + name, data)
                add_record_row(writer, license_dir + name, data)
            writer.writerow((record, "", ""))
            add_file(updated, record, rows.getvalue().encode())
        os.chmod(draft, wheel.stat().st_mode & 0o777)
        draft.replace(wheel)
    print(f"Embedded {len(existing)} license files in {wheel.name}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, nargs="+")
    for path in parser.parse_args().wheel:
        annotate(path)
