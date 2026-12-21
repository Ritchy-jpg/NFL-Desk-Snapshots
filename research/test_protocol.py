"""Offline regression and invariance checks for the frozen study."""

from datetime import UTC, datetime, timedelta
from unittest import TestCase

import numpy as np
import pandas as pd

from astra.models import market, result

from . import fit
from .evaluate import DEST, account, positions, settlement
from .features import elo_delta, team_frame
from .fit import fold, hybrid, residual_probability, team_columns
from .inputs import choose, usable
from .players import VALUES, lagged

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class ResearchTests(TestCase):
    def test_calendar_separation(self):
        data = pd.DataFrame({"season": [2022, 2023, 2024, 2025, 2026], "week": [1] * 5})
        for year in range(2024, 2027):
            a, b, c = fold(data, year)
            self.assertLess(a.season.max(), b.season.min())
            self.assertLess(b.season.max(), c.season.min())
        data.loc[4, "week"] = 16
        with self.assertRaises(ValueError):
            fold(data, 2026)

    def test_observation_window(self):
        published = NOW - timedelta(minutes=10)
        self.assertTrue(usable(published - timedelta(minutes=5), published, NOW))
        self.assertFalse(
            usable(published - timedelta(minutes=5, seconds=1), published, NOW)
        )
        self.assertFalse(usable(NOW, NOW, NOW))
        self.assertFalse(usable(published + timedelta(seconds=1), published, NOW))

    def test_market_pair(self):
        over = dict(kind="total", price=1.9, odd_id="1", side=True, line=41.5)
        under = dict(over, odd_id="2", side=False)
        self.assertIsNone(choose([over, over, under]))
        self.assertIsNone(choose([over, dict(under, line=40.5)]))
        self.assertEqual("2", choose([over, under])["other_id"])

    def test_sign_push_and_reverse(self):
        game = dict(
            spread_line="3",
            home_spread_odds="-110",
            away_spread_odds="-110",
            home_score="24",
            away_score="21",
            home_moneyline="-130",
            away_moneyline="120",
            total_line="45",
            over_odds="-110",
            under_odds="-110",
        )
        line, home, away = market(game, "spread")
        self.assertEqual(-3, line)
        self.assertEqual(0, settlement(result(game, "spread", line), False, away))
        self.assertEqual(0, settlement(result(game, "total", 45), True, 1.9))
        self.assertGreater(
            settlement(result(game, "spread", line + 0.5), True, home), 0
        )
        self.assertEqual(
            -10, settlement(result(game, "spread", line + 0.5), False, away)
        )
        self.assertIsNone(settlement(np.nan, True, home))

    def test_elo_opponent_adjustment(self):
        self.assertGreater(elo_delta(0, 100, False, 1), elo_delta(0, -100, False, 1))
        self.assertEqual(elo_delta(0, 0, False, 0), 0)

    def test_team_stats_and_score_not_seen_until_embargo(self):
        fixtures = {}
        box = {}
        for i in range(9):
            gid = str(i)
            fixtures[gid] = dict(
                home_team="A",
                away_team="B",
                season=2025,
                week=i + 1,
                gameday=(NOW + timedelta(days=7 * i)).date().isoformat(),
                gametime="12:00",
                location="Home",
                home_score="24",
                away_score="20",
            )
            for club in "AB":
                box[gid, club] = dict(
                    passer_player_id=club,
                    size=20,
                    sum=2,
                    epa=0.1,
                    drop=0.1,
                    rush=0.1,
                    success=0.5,
                    plays=60,
                    possessions=10,
                    pace=28,
                    rz_visits=3,
                    rz_td=1,
                )
        initial = team_frame(fixtures, box, {})
        fixtures["7"]["home_score"] = "0"
        box["7", "A"]["epa"] = 50
        changed = team_frame(fixtures, box, {})
        pd.testing.assert_frame_equal(initial.iloc[:2], changed.iloc[:2])
        self.assertNotEqual(initial.iloc[-1].elo, changed.iloc[-1].elo)
        self.assertNotEqual(
            initial.iloc[-1].home_off_epa, changed.iloc[-1].home_off_epa
        )

    def test_player_label_and_snap_do_not_change_same_game_features(self):
        d = pd.DataFrame(
            [
                dict(
                    game_id=str(n),
                    player_id="p",
                    team="A",
                    position="RB",
                    season=2024,
                    week=n + 1,
                    start=NOW + timedelta(days=n * 7),
                    **dict.fromkeys(VALUES, 1.0),
                )
                for n in range(7)
            ]
        )
        a = lagged(d, {})
        d.loc[5, ["rushing_yards", "pct", "carries"]] = [120, 0.2, 28]
        b = lagged(d, {})
        cols = ["rushing_yards_8", "snap_change", "carry_change", "rushing_yards_opp"]
        pd.testing.assert_series_equal(a.loc[5, cols], b.loc[5, cols])
        self.assertNotEqual(a.loc[6, "carry_change"], b.loc[6, "carry_change"])
        d.loc[6, "start"] = d.loc[5, "start"] + timedelta(hours=2)
        with self.assertRaises(ValueError):
            lagged(d, {})

    def test_probabilities(self):
        p = residual_probability([0, 2, 4], [1, 1, 1], [1, 1], [0.5, 2.5])
        self.assertGreater(p[0], p[1])
        self.assertTrue(0.5 < hybrid(0.5, 0.8) < 0.8)

    def test_selection_not_conditioned_on_results(self):
        rows = [
            dict(
                period=1,
                gid=str(i),
                price=2.0,
                other=1.9,
                prob=0.7,
                published="00",
                start=str(i),
                player_id="a",
                line=0.5,
                delta=1,
                commit="",
                odd_id="x",
                other_id="y",
            )
            for i in range(7)
        ]
        d = pd.DataFrame(rows)
        first = positions(d, "prob")
        self.assertEqual(5, len(first))
        d.loc[0, "delta"] = np.nan
        d.loc[1, "delta"] = 0
        second = positions(d, "prob")
        self.assertEqual([r["gid"] for r in first], [r["gid"] for r in second])
        self.assertIsNone(second[0]["net"])
        self.assertEqual(0, second[1]["net"])
        self.assertAlmostEqual(9.9, second[2]["net"])
        summary = account(second, [1], np.zeros((10, 1), dtype=int))
        self.assertEqual(1, summary["unresolved"])
        self.assertEqual(4, summary["bets"])

    def test_report_and_frozen_cutoff(self):
        data = pd.read_csv(DEST / "predictions.csv.gz")
        self.assertFalse(((data.season == 2026) & (data.week >= 15)).any())
        self.assertFalse(data.duplicated(["gid", "source", "kind", "player_id"]).any())
        self.assertTrue(data.query("source=='GP-single'").p_market.isna().all())
        self.assertTrue(data.query("source=='GP-single'").p_hybrid.isna().all())
        for row in data[data.source != "NFL"].itertuples():
            self.assertTrue(
                usable(
                    *map(datetime.fromisoformat, [row.stamp, row.published, row.start])
                )
            )
        for r in pd.read_csv(DEST / "metrics.csv").itertuples():
            sample = data[
                (data.source == r.source) & (data.kind == r.market) & data.win.notna()
            ]
            self.assertEqual(len(sample), r.n)
            self.assertAlmostEqual(
                ((sample["p_" + r.model] - sample.win) ** 2).mean(), r.brier, places=7
            )

    def test_prepared_columns_exclude_prices_and_outcome(self):
        frame = pd.read_parquet(fit.ROOT / "teams.parquet")
        frame["line"] = 0
        frame["delta"] = 1
        frame["price"] = 2
        x, variants = team_columns(frame, "spread")
        self.assertNotIn("price", x)
        self.assertNotIn("delta", x)
        self.assertIn("qb_change", variants["ridge"])
        np.testing.assert_allclose(
            x.qb_change, frame.home_qb_change - frame.away_qb_change
        )
        self.assertIn("out", variants["health"])
        np.testing.assert_allclose(x.out, frame.home_out - frame.away_out)
