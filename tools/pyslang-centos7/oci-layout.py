"""Expose verified PyPA Docker V2 layers to umoci via OCI descriptors."""
import hashlib
import json
import os
import sys
from pathlib import Path

inputs, layout = map(Path, sys.argv[1:])
blobs = layout / "blobs" / "sha256"
blobs.mkdir(parents=True, exist_ok=True)
manifest = json.loads((inputs / "image.json").read_bytes())

def link_blob(src, digest):
    dst = blobs / digest.removeprefix("sha256:")
    if not dst.exists():
        os.link(src, dst)

def put_json(obj):
    data = json.dumps(obj, separators=(",", ":")).encode()
    digest = hashlib.sha256(data).hexdigest()
    (blobs / digest).write_bytes(data)
    return {"mediaType": obj["mediaType"], "size": len(data), "digest": "sha256:" + digest}

link_blob(inputs / "image-config.json", manifest["config"]["digest"])
manifest["config"]["mediaType"] = "application/vnd.oci.image.config.v1+json"
for layer in manifest["layers"]:
    hexdigest = layer["digest"].split(":")[1]
    link_blob(inputs / "image" / (hexdigest + ".tgz"), layer["digest"])
    layer["mediaType"] = "application/vnd.oci.image.layer.v1.tar+gzip"
manifest["mediaType"] = "application/vnd.oci.image.manifest.v1+json"
descriptor = put_json(manifest)
descriptor["annotations"] = {"org.opencontainers.image.ref.name": "manylinux2014"}
(layout / "index.json").write_text(json.dumps({"schemaVersion": 2, "manifests": [descriptor]}))
(layout / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}')
