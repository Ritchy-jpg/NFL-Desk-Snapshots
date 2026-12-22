"""Fail closed before publishing a broken or partial history."""

import gzip
import hashlib
import json
from pathlib import Path


def check(root, publishing=False):
    live = json.loads((root / "ledger.json").read_text())
    status = json.loads((root / "status.json").read_text())
    if status["paper"]["ledger"] != live:
        raise ValueError("inconsistent virtual ledger")
    if not publishing:
        return
    manifests = list((root / "runs").glob("*.json"))
    if not manifests:
        raise ValueError("no run manifest")
    newest = json.loads(max(manifests).read_text())
    if (
        newest.get("offline")
        or newest["asof"] != status["asof"]
        or newest["hashes"] != status["hashes"]
    ):
        raise ValueError("inconsistent capture")
    if (
        newest["ledger_sha256"]
        != hashlib.sha256((root / "ledger.json").read_bytes()).hexdigest()
    ):
        raise ValueError("ledger checksum")
    for source, digest in newest["hashes"].items():
        if not (root / "history" / source / (digest + ".gz")).is_file():
            raise ValueError("missing snapshot")
    for p in (root / "history").glob("*/*.gz"):
        if hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest() != p.stem:
            raise ValueError("corrupt snapshot")


if __name__ == "__main__":
    import sys

    check(Path(".astra"), sys.argv[1] == "publish")
