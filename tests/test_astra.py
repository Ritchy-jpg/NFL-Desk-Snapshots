"""Synthetic fixtures only. No HTTP, no historical performance assertions."""

import hashlib
import io
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from astra.backfill import extract
from astra.markets import age, fresh_gp, normalize, paper
from astra.models import audit, backtest, market
from astra.pipeline import archive, benchmark_games
from astra.view import render
from polymarket_scanner import public_json

NOW = datetime(2026, 1, 1, 17, 0, tzinfo=UTC)


def game(n=1):
    return dict(
        game_id=str(n),
        season="2025",
        week=str(n),
        home_team="KC",
        away_team="NE",
        home_score="24",
        away_score="21",
        gameday="2026-01-01",
        gametime="13:00",
        location="Home",
        home_moneyline="110",
        away_moneyline="-130",
        spread_line="3",
        home_spread_odds="-110",
        away_spread_odds="-110",
        total_line="45",
        over_odds="-110",
        under_odds="-110",
    )


def quote(n=1):
    return dict(
        game=str(n),
        market="moneyline",
        side="1",
        fresh=True,
        price=2,
        ev=0.1,
        stamp=NOW.isoformat(),
    )


class AstraTests(unittest.TestCase):
    def test_gp_is_stricter_than_benchmark(self):
        self.assertTrue(fresh_gp(NOW, (NOW - timedelta(minutes=5)).isoformat()))
        self.assertFalse(
            fresh_gp(NOW, (NOW - timedelta(minutes=5, seconds=1)).isoformat())
        )
        self.assertFalse(fresh_gp(NOW, (NOW + timedelta(seconds=1)).isoformat()))

    def test_time_cutoff(self):
        self.assertEqual(45, age(NOW, (NOW - timedelta(minutes=45)).isoformat()))
        self.assertGreater(
            age(NOW, (NOW - timedelta(minutes=45, seconds=1)).isoformat()), 45
        )
        with self.assertRaises(ValueError):
            age(NOW, "2026-01-01")

    def test_spread_sign(self):
        row = dict(market_type="spread", selection="2 (+3.5)", line="-3.5")
        self.assertEqual(("spread", -3.5, False), normalize(row))
        with self.assertRaises(ValueError):
            normalize(dict(row, line="3.5"))
        self.assertEqual(-3, market(game(), "spread")[0])

    def test_no_yac_substitution(self):
        with self.assertRaises(KeyError):
            normalize({"market_type_id": "765"})

    def test_past_only(self):
        games = [dict(game(i), gameday=f"2025-11-{i:02}") for i in range(1, 10)]
        a = backtest(games, NOW)
        games[6]["home_score"] = "0"
        b = backtest(games, NOW)
        self.assertEqual(a[0]["7"], b[0]["7"])
        self.assertNotEqual(a[0]["8"], b[0]["8"])
        self.assertEqual(0, a[2]["all spread"]["model"]["n"])
        self.assertEqual(0, a[2]["all total"]["model"]["n"])

    def test_scores(self):
        r = audit([dict(p=0.75, win=1), dict(p=0.25, win=0)], "p")
        self.assertAlmostEqual(r["brier"], 0.0625)
        self.assertEqual(len(r["calibration"]), 2)

    def test_bank_cap_and_idempotence(self):
        gs = [game(i) for i in range(7)]
        qs = [quote(i) for i in range(7)]
        allowed = {q["game"] for q in qs}
        ledger = {}
        self.assertEqual(0, paper(ledger, qs, gs, NOW, set())["exposure"])
        for _ in range(2):
            self.assertEqual(50, paper(ledger, qs, gs, NOW, allowed)["exposure"])
        self.assertEqual(len(ledger), 5)

    def test_no_stale_or_late_entry(self):
        self.assertFalse(
            paper({}, [dict(quote(), fresh=False)], [game()], NOW, {"1"})["ledger"]
        )
        self.assertFalse(
            paper({}, [quote()], [game()], NOW + timedelta(days=2), {"1"})["ledger"]
        )

    def test_settlement_and_clv(self):
        ledger = {}
        paper(ledger, [quote()], [game()], NOW, {"1"})
        later = NOW + timedelta(minutes=40)
        paper(
            ledger,
            [dict(quote(), stamp=later.isoformat(), price=1.6)],
            [game()],
            later,
            set(),
        )
        self.assertAlmostEqual(0.25, ledger["1"]["clv"])
        for _ in range(2):
            self.assertEqual(
                510, paper(ledger, [], [game()], NOW + timedelta(days=2), set())["bank"]
            )

    def test_benchmark_requires_complete_match(self):
        gp = dict(
            market_type="moneyline",
            start_date="2026-01-01T18:00:00Z",
            match="KC Chiefs vs. NE Patriots",
        )
        p = dict(
            start_time=gp["start_date"],
            match="Kansas City Chiefs vs New England Patriots",
            market_type="moneyline",
            analysis_status="AVAILABLE_AT_COLLECTION",
            mapping_status="MAPPED",
            price_status="VALID",
            bookmaker="pinnacle",
            outcome_name="1",
        )
        self.assertFalse(benchmark_games([p], [gp], [game()]))
        self.assertEqual(
            {"1"}, benchmark_games([p, dict(p, outcome_name="2")], [gp], [game()])
        )

    def test_archive(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            digest = archive(root, "test", b"x")
            self.assertEqual(digest, archive(root, "test", b"x"))
            self.assertNotEqual(digest, archive(root, "test", b"y"))
            self.assertEqual(2, len(list(root.rglob("*.gz"))))

    def test_rescue(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("polymarket_quotes.csv", "league,event\nncaa,a\nnfl,b\n")
        raw = buf.getvalue()
        with tempfile.TemporaryDirectory() as d:
            meta = {
                "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "created_at": NOW.isoformat(),
            }
            self.assertEqual(extract(Path(d), meta, raw)["rows"], 1)
            with self.assertRaises(ValueError):
                extract(Path(d), meta, raw + b"x")

    def test_safe_html(self):
        self.assertNotIn("</script><img", render({"label": "</script><img"}, [], []))

    @patch("polymarket_scanner.time.sleep")
    @patch("polymarket_scanner.urllib.request.urlopen")
    def test_transient_only(self, get, sleep):
        get.side_effect = [TimeoutError(), io.BytesIO(b"[]")]
        self.assertEqual([], public_json("https://example.invalid", 1))
        get.side_effect = HTTPError("", 403, "blocked", {}, None)
        with self.assertRaises(HTTPError):
            public_json("https://example.invalid", 1)
        self.assertEqual(3, get.call_count)
