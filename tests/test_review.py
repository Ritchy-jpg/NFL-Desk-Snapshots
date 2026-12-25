"""Synthetic boundary cases. Never publish these fixtures."""

import copy
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from test_finals import END, GAME, START

from live.sources import stamp
from live.store import content, encode, sha
from review.evaluate import evaluate
from review.markets import identity, moves, references, tracks
from review.metrics import bucket, first, horizon, summarize
from review.report import bulletin, journal
from review.runner import publish, refresh, restore
from review.tape import put

GID = GAME["game_id"]
KO = stamp(START)


def t(minutes):
    return (KO - timedelta(minutes=minutes)).isoformat()


def offer(**updates):
    r = dict(
        gid=GID,
        key=GID + "|rushing_yards|id",
        market="rushing_yards",
        club="AA",
        event="ev",
        contract="cm",
        start=START,
        player="A",
        pid="id",
        source=t(65),
        at=t(64),
        market_p=0.5,
        ids={"True": "a", "False": "b"},
        yes=2,
        no=2,
        positive=True,
        line=4.5,
        price=2,
        p=0.6,
        ev=0.19,
        reason="EDGE",
        action="PASS",
        probabilities={"ridge": 0.55, "hybrid": 0.6},
        projections={"ridge": 6},
    )
    r.update(updates)
    return r


def bundle():
    r = offer()
    event = dict(head="h", at=r["at"], sequence=1, refs=[], rows=[r])
    case = dict(
        timeline=[event],
        intel=[dict(id="old", available=t(66)), dict(id="new", available=t(62))],
    )
    result = dict(
        game=GAME,
        plays=END,
        stats=[
            dict(
                game_id=GID,
                player_id="id",
                team="AA",
                week="16",
                season="2026",
                season_type="REG",
                rushing_yards="8",
            )
        ],
        roster=[],
    )
    return case, result, [dict(r=r, cohort="CONFIRMED", booked=None, close=None)]


class CloseTests(unittest.TestCase):
    def test_exact_quote_just_outside_and_at_cut(self):
        r = offer(action="PAPER")

        def compare(minutes):
            x = offer(at=t(29), source=t(minutes), yes=1.8, reason="LATE")
            active = tracks([r, x])[identity(r)]
            close = dict(price=1.8, source=t(minutes), at=t(29), clv=2 / 1.8 - 1)
            return moves(r, active, close)

        outside = compare(30.0001)
        self.assertIsNone(outside["official"])
        self.assertIsNone(outside["window_price"])
        self.assertGreater(outside["last_price"], 0)
        self.assertGreater(compare(30)["official"], 0)
        self.assertIsNone(compare(28)["official"])

    def test_line_move_not_price_or_official(self):
        for kind, positive, expected in [
            ("rushing_yards", True, 1),
            ("rushing_yards", False, -1),
            ("spread", True, -1),
        ]:
            r = offer(market=kind, positive=positive)
            x = dict(r, source=t(25), at=t(24), line=5.5)
            v = moves(r, tracks([r, x])[identity(r)])
            self.assertEqual(v["window_line"], expected)
            self.assertIsNone(v["last_price"])
            self.assertIsNone(v["official"])

    def test_no_stale_lookahead_or_other_game(self):
        r = offer()
        qs = [
            dict(r, at=t(20), source=t(21), reason="STALE"),
            dict(r, at=t(20), source=t(21), event="else"),
        ]
        self.assertIsNone(moves(r, tracks([r, *qs])[identity(r)])["last_line"])

    def test_poly_sign_rules_and_freshness(self):
        gid = "2026_16_HOU_PHI"
        q = dict(
            event="nfl-hou-phi-2026-12-25",
            market_type="spreads",
            market_id="1",
            kickoff_utc=START,
            reference_status="OK",
            status="OK",
            match="Texans vs. Eagles",
            league="nfl",
            provider_line="-6.5",
            question="Spread: Texans (-6.5)",
            bid=".47",
            ask=".53",
            outcome="Eagles",
            observed_at_utc=t(12),
            book_at_utc=t(12),
            rules='Overtime is included if played. "Texans" if the Texans win the game by 7 or more points. Otherwise, this market will resolve to "Eagles"',
        )
        other = dict(q, outcome="Texans")

        def check(a, b):
            return references([a, b], {gid: START}, t(10))

        self.assertEqual(check(q, other)[0]["line"], 6.5)
        for override in (
            dict(book_at_utc=t(12.01)),
            dict(provider_line="+6.5"),
            dict(rules=""),
            dict(status="THIN_BOOK"),
            dict(outcome="Texans"),
        ):
            self.assertFalse(check(dict(q, **override), other))


class ReviewTests(unittest.TestCase):
    def test_read_only_cut_and_missing_result(self):
        case, result, entries = bundle()
        before = copy.deepcopy((case, result, entries))
        rows, _, _ = evaluate(case, result, entries)
        self.assertEqual((case, result, entries), before)
        self.assertEqual(rows[1]["intel_ids"], ["old"])
        self.assertEqual(rows[1]["actual"], 8)
        self.assertEqual(rows[0]["point_error"], -2)
        self.assertAlmostEqual(summarize(rows)["models"]["hybrid"]["brier"], 0.16)
        self.assertIsNone(summarize(rows)["roi"])
        for bad in (
            dict(stats=[]),
            dict(plays=dict(END, participation={})),
            dict(stats=result["stats"] * 2),
        ):
            rows, _, _ = evaluate(case, dict(result, **bad), entries)
            self.assertIsNone(rows[1]["actual"])
            self.assertIsNone(rows[1]["correct"])

    def test_cannot_reprice_or_backdate(self):
        case, result, entries = bundle()
        for bad in (
            dict(p=0.7),
            dict(at=START),
            dict(price=1.5),
            dict(at=t(66), proof="h"),
        ):
            with self.assertRaises((KeyError, ValueError)):
                evaluate(case, result, [dict(entries[0], r=offer(**bad))])

    def test_cash_only_from_ledger_and_groups(self):
        case, result, entries = bundle()
        entries[0].update(
            r=offer(action="PAPER"), booked=dict(at=t(-1440), y=1, profit=9.9)
        )
        rows, _, _ = evaluate(case, result, entries)
        row = rows[-1]
        self.assertEqual(summarize(rows)["roi"], 0.99)
        self.assertEqual(
            summarize([dict(row, booked=dict(row["booked"], y=None, profit=0))])["roi"],
            None,
        )
        self.assertEqual(len(first([row, row, dict(row, positive=False)])), 1)
        self.assertEqual(len(first([row, dict(row, line=3.5)])), 2)
        self.assertEqual(
            [bucket(x) for x in (-0.01, 0, 0.03, 0.05)],
            ["negative", "0–3", "3–5", "≥5"],
        )
        self.assertEqual(horizon(24), "12–24")
        self.assertEqual(horizon(24.1), "24–48")
        self.assertEqual(horizon(72), "48–72")
        bygame = summarize([row, row, dict(row, gid="other", y=0)])["models"]["hybrid"]
        self.assertAlmostEqual(bygame["brier_game"], 0.26)
        self.assertNotEqual(bygame["brier_game"], bygame["brier"])

    def test_versioned_correction_and_no_mutation(self):
        case, result, entries = bundle()
        at = KO + timedelta(days=1)
        s = dict(
            starts={GID: START},
            head="h",
            suspended=[],
            primary={"k": entries[0]["r"]},
            settled={},
            closes={},
        )
        e = dict(s, primary={}, watch={})
        snapshot = copy.deepcopy((s, e))
        with (
            tempfile.TemporaryDirectory() as folder,
            patch("review.runner.assemble", return_value={GID: case}),
        ):
            root = Path(folder)
            state = restore(root)

            def process(result):
                with patch("review.runner.collect", return_value=[(GID, result, {})]):
                    refresh(root, state, s, e, at, None, lambda: at)
                return state["games"][GID]

            old = process(result)
            at += timedelta(hours=7)
            self.assertEqual(old, process(result))
            changed = dict(result, stats=[dict(result["stats"][0], rushing_yards="2")])
            at += timedelta(hours=7)
            updated = process(changed)
            self.assertNotEqual(old["proof"], updated["proof"])
            self.assertEqual(old["case"], updated["case"])
            correction = content(root, "review-results", updated["proof"])
            self.assertEqual(correction["prev"], old["proof"])
            self.assertEqual(
                content(root, "review-results", old["proof"])["data"], result
            )
            self.assertEqual((s, e), snapshot)
            self.assertTrue(journal(state["games"].values()))
            self.assertIn("PAPER", bulletin(updated["public"]))
            html = root / "site/index.html"
            html.parent.mkdir()
            html.write_text("h /*REVIEW:START*/null/*REVIEW:END*/")
            updated["public"]["intel"] = [dict(title="</script>")]
            publish(root, state, s, at.isoformat())
            self.assertNotIn("</script>", html.read_text())

    def test_corrupt_or_lost_index(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            state = restore(root)
            state["tip"] = put(root, "ledger", dict(index=sha(state)))
            with self.assertRaises(ValueError):
                restore(root)
            (root / "review-index.json").write_bytes(encode(dict(state, sequence=8)))
            with self.assertRaises(ValueError):
                restore(root)
