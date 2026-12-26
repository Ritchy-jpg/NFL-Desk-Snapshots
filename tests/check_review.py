"""Opt-in real check. The argument must be a complete cycle-34 checkout, read only."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from live.store import content
from review.outcomes import SOURCES
from review.runner import restore, run

GAME = "2026_16_HOU_PHI"


def check(ledger, files):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name in ("early-state.json", "checkpoint.json"):
            shutil.copyfile(ledger / name, root / name)
        for kind in (
            "events",
            "context",
            "observations",
            "books.json",
            "intel",
            "early",
        ):
            shutil.copytree(ledger / "history" / kind, root / "history" / kind)
        live = json.loads((root / "checkpoint.json").read_bytes())
        assert (
            live["sequence"] == 34
            and live["head"]
            == "4f176daf21d63e06f644d4eeec9acd463a8286bedf3c5421c10404eb5c059841"
        )
        (root / "site").mkdir()
        (root / "site/index.html").write_text(
            live["head"] + "/*REVIEW:START*/null/*REVIEW:END*/"
        )

        def source(url):
            key = next(k for k, v in SOURCES.items() if v == url)
            return (
                files / ("pbp.csv.gz" if key == "pbp" else key + ".csv")
            ).read_bytes()

        def hashes():
            return [
                hashlib.sha256((root / name).read_bytes()).hexdigest()
                for name in ("checkpoint.json", "early-state.json")
            ]

        before = hashes()
        state = run(root, load=source)
        assert restore(root) == state
        assert (
            run(
                root,
                load=lambda _: (_ for _ in ()).throw(AssertionError("redundant fetch")),
            )
            == state
        )
        assert hashes() == before
        game = state["games"][GAME]
        rev = content(root, "review-revision", game["revision"])
        detail = content(root, "review-detail", rev["details"])
        scores = {p["cohort"]: p for p in detail["parts"] if p["by"] == "all"}
        for label, n, graded, brier in [
            ("OBS", 5606, 4867, None),
            ("CONFIRMED", 37, 31, 0.2458),
            ("EARLY", 22, 20, 0.2335),
            ("WATCH", 19, 15, 0.2244),
        ]:
            p = scores[label]
            assert (p["n"], p["scored"]) == (n, graded) and p["roi"] is None
            if brier:
                assert round(p["models"]["hybrid"]["brier"], 4) == brier
            assert p["moves"]["official"]["n"] == 0
        assert scores["OBS"]["contracts"] == 299
        assert scores["CONFIRMED"]["paired"]["Polymarket"]["hybrid"]["n"] == 2
        signals = [r for r in detail["rows"] if r["cohort"] != "OBS"]
        (paper,) = [r for r in signals if r["action"] == "PAPER"]
        assert paper["player"] == "Tank Bigsby" and paper["actual"] == 69
        v = paper["decomposition"]
        assert (
            abs(v["rate_component"] + v["volume_component"] - paper["point_error"])
            < 1e-8
        )
        (woody,) = [
            r
            for r in signals
            if r["cohort"] == "EARLY"
            and r["player"] == "Woody Marks"
            and r["market"] == "rushing_yards"
        ]
        assert (
            woody["actual"] == 68
            and woody["movement"]["outside_line"] == 20
            and woody["movement"]["window_line"] is None
        )
        news = content(root, "review-case", game["case"])["intel"]
        assert any(
            "Barkley" in i["title"]
            and i["kind"] == "editorial"
            and i["id"] in paper["intel_ids"]
            for i in news
        )
        assert any(
            i.get("pid") == paper["pid"]
            and i["kind"] == "depth"
            and i["id"] not in paper["intel_ids"]
            for i in news
        )
        print(
            "Houston–Philadelphia · results, decisions, signed moves and information timing OK"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("sources", type=Path)
    args = parser.parse_args()
    check(args.ledger, args.sources)
