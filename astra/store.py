"""Rebuildable local SQLite catalogue of immutable, compressed NFL inputs."""

import gzip
import hashlib
import sqlite3
from pathlib import Path

from .pipeline import archive


def index(root):
    with sqlite3.connect(root / "history.sqlite") as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS inputs (source TEXT,digest TEXT,raw_size INTEGER,path TEXT UNIQUE, PRIMARY KEY(source,digest))"
        )
        for path in sorted((root / "history").glob("*/*.gz")):
            data = gzip.decompress(path.read_bytes())
            if hashlib.sha256(data).hexdigest() != path.stem:
                raise ValueError(path)
            db.execute(
                "INSERT OR IGNORE INTO inputs VALUES(?,?,?,?)",
                (path.parent.name, path.stem, len(data), str(path.relative_to(root))),
            )
        print(
            db.execute("SELECT source,count(*) FROM inputs GROUP BY source").fetchall()
        )


if __name__ == "__main__":
    root = Path(".astra")
    for pattern in (
        "????????_??????_gp_native_nfl.csv",
        "????????_??????_gp_main_nfl.csv",
    ):
        for path in sorted(Path("output").glob(pattern)):
            archive(root, path.name[16:], path.read_bytes())
    index(root)
