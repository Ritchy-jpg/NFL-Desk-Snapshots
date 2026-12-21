"""Rescue expiring, same-repository artifacts in small bounded batches."""

import csv
import hashlib
import io
import json
import os
import subprocess
import zipfile
from pathlib import Path

from .pipeline import archive, dump, read


def extract(root, artifact, raw):
    if "sha256:" + hashlib.sha256(raw).hexdigest() != artifact["digest"]:
        raise ValueError("digest")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entry = z.getinfo("polymarket_quotes.csv")
        if entry.file_size > 64000000:
            raise ValueError("size")
        rows = [r for r in read(z.read(entry)) if r["league"] == "nfl"]
    digest = None
    if rows:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
        digest = archive(root, "polymarket.csv", buf.getvalue().encode())
    return dict(digest=digest, created_at=artifact["created_at"], rows=len(rows))


def api(endpoint):
    return subprocess.check_output(
        [
            "gh",
            "api",
            "repos/"
            + os.environ["GITHUB_REPOSITORY"]
            + "/actions/artifacts"
            + endpoint,
        ],
        stderr=subprocess.DEVNULL,
        timeout=30,
    )


def main():
    root = Path(".astra")
    path = root / "rescued.json"
    saved = json.loads(path.read_text()) if path.exists() else {}
    failures = root / "rescue_failures.json"
    retries = json.loads(failures.read_text()) if failures.exists() else {}
    items = []
    for page in range(1, 11):
        batch = json.loads(api(f"?per_page=100&page={page}"))["artifacts"]
        items.extend(batch)
        if len(batch) < 100:
            break
    attempts = 0
    for a in sorted(reversed(items), key=lambda item: retries.get(str(item["id"]), 0)):
        run = a.get("workflow_run") or {}
        key = str(a["id"])
        if (
            a["expired"]
            or key in saved
            or not a["name"].startswith("polymarket-pregame-")
            or run.get("head_branch") != "main"
            or run.get("head_repository_id") != int(os.environ["GITHUB_REPOSITORY_ID"])
            or not a.get("digest")
            or a["size_in_bytes"] > 20000000
        ):
            continue
        attempts += 1
        try:
            saved[key] = extract(root, a, api("/" + key + "/zip"))
            retries.pop(key, None)
        except (
            subprocess.SubprocessError,
            KeyError,
            ValueError,
            zipfile.BadZipFile,
            csv.Error,
        ):
            retries[key] = retries.get(key, 0) + 1
            print("::warning::Artifact unavailable or invalid", key)
        if attempts >= 10:
            break
    dump(path, saved)
    dump(failures, retries)
    print("Verified artifact count", len(saved))


if __name__ == "__main__":
    main()
