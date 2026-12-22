"""Only synthetic fixtures: never enter the production journal."""

import json
import os
import subprocess
import tempfile
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

from astra.models import kickoff
from astra.pipeline import GP
from live.__main__ import render
from live.engine import account, cycle, decide, initial, metrics
from live.inference import frozen
from live.sources import context, forecast, official_names
from live.store import append, restore, verify

REPO = Path(__file__).resolve().parents[1]
MODEL, DIGEST = frozen()
GID = "2026_16_ARI_NO"
GAME = dict(
    home_team="NO",
    away_team="ARI",
    game_id=GID,
    week="16",
    gameday="2026-12-27",
    gametime="13:00",
    home_score="",
    away_score="",
    location="Home",
    roof="dome",
)
START = kickoff(GAME)
FIRST = START - timedelta(hours=3)


def feed(t=FIRST, line=14.5):
    rows = [
        dict(
            match="NO vs. ARI",
            event_id="test",
            market_type_id="225",
            market_type="total",
            market_name="Total (prolongations incluses)",
            market_id="market",
            odd_status="0",
            odd_id=str(i),
            line=str(line),
            selection=f"{side} de {line}",
            price=("3.50" if i == 0 else "1.35"),
            start_date=START.isoformat(),
            source_observed_at=t.isoformat(),
        )
        for i, side in enumerate(("Plus", "Moins"))
    ]
    return dict(
        games={GID: GAME.copy()},
        gp={GP[0]: rows, GP[1]: []},
        alerts=[],
        sources={},
        context={},
        stats=[],
        books=[],
        raw_books=0,
    )


def add_player(d):
    player = "Marvin Harrison Jr."
    pid = MODEL["names"]["ARI|" + player.casefold()]
    for i, r in enumerate(d["gp"][GP[0]]):
        d["gp"][GP[1]].append(
            dict(
                match=r["match"],
                source_observed_at=r["source_observed_at"],
                event_id="test",
                short_name=player + " (ARI)",
                player=player,
                market="Réceptions (prolongations)",
                market_type_id="767",
                selection=player
                + " (ARI) "
                + ("Plus" if i == 0 else "Moins")
                + " de 4.5",
                odd_id="p" + str(i),
                odd_status="0",
                price="1.95",
                line="4.5",
                raw_sv="4.5",
                child_market_id="prop",
            )
        )
    return pid


def step(root, t):
    before = restore(root, DIGEST)
    s = deepcopy(before)
    d = feed(t)
    rows, counts = cycle(s, d, MODEL, t)
    append(root, before, s, d, rows, counts)
    render(root, s, d, rows, counts)
    return s


class Prospective(unittest.TestCase):
    def setUp(self):
        self.s = initial(DIGEST)

    def test_locked_snapshot(self):
        self.assertEqual(
            DIGEST, "fdbfcae577b9110d9efd104c25dd9752cc0386605063cf90fbea609c9c4dd81b"
        )
        self.assertEqual(len(MODEL["teams"]), 48)
        self.assertEqual(account(self.s), (500, 0))

    def test_cycle_clv_settle_once_and_calibration(self):
        rows, _ = cycle(self.s, feed(), MODEL, FIRST)
        self.assertEqual(rows[0]["action"], "PAPER")
        self.assertEqual(account(self.s), (500, 10.1))
        original = deepcopy(self.s["primary"])
        t = START - timedelta(minutes=21)
        cycle(self.s, feed(t, 15.5), MODEL, t)
        self.assertFalse(self.s["closes"])
        t += timedelta(minutes=1)
        close = feed(t)
        close["gp"][GP[0]][0]["price"] = "1.8"
        cycle(self.s, close, MODEL, t)
        self.assertAlmostEqual(metrics(self.s)["clv"], 3.5 / 1.8 - 1)
        rows, _ = cycle(self.s, feed(START), MODEL, START)
        self.assertFalse(rows)
        final = feed()
        final["games"][GID].update(home_score="17", away_score="7")
        cycle(self.s, final, MODEL, START + timedelta(hours=23))
        self.assertFalse(self.s["settled"])
        cycle(self.s, final, MODEL, START + timedelta(hours=24))
        self.assertEqual(account(self.s), (524.9, 0))
        v = metrics(self.s)
        self.assertEqual(v["n"], 1)
        self.assertAlmostEqual(v["roi"], 2.49)
        self.assertEqual(v["calibration"][0]["y"], 1)
        self.assertAlmostEqual(v["reference"]["brier"], (1 - 1.35 / 4.85) ** 2)
        final["games"][GID].update(home_score="0")
        cycle(self.s, final, MODEL, START + timedelta(days=2))
        self.assertEqual(self.s["primary"], original)
        self.assertEqual(account(self.s), (524.9, 0))
        with self.assertRaises(ValueError):
            cycle(self.s, final, MODEL, FIRST)

    def test_loss_drawdown(self):
        cycle(self.s, feed(), MODEL, FIRST)
        final = feed()
        final["games"][GID].update(home_score="0", away_score="7")
        cycle(self.s, final, MODEL, START + timedelta(days=1))
        self.assertAlmostEqual(metrics(self.s)["dd"], 10.1 / 500)
        self.assertAlmostEqual(metrics(self.s)["roi"], -1.01)

    def test_moneyline_push_control(self):
        d = feed()
        for i, r in enumerate(d["gp"][GP[0]]):
            r.update(
                market_type_id="219",
                market_type="moneyline",
                market_name="Vainqueur (prolongations)",
                selection=str(i + 1),
            )
        rows, _ = cycle(self.s, d, MODEL, FIRST)
        self.assertEqual(rows[0]["reason"], "CONTROL")
        d["games"][GID].update(home_score="10", away_score="10")
        cycle(self.s, d, MODEL, START + timedelta(days=1))
        self.assertEqual(metrics(self.s)["n"], 0)
        self.assertIsNone(metrics(self.s)["roi"])
        self.assertIsNone(next(iter(self.s["settled"].values()))["y"])

    def test_age_void_and_malformed(self):
        for delay, why in [(301, "STALE"), (-1, None)]:
            d = feed(FIRST - timedelta(seconds=delay))
            rows, _ = cycle(initial(DIGEST), d, MODEL, FIRST)
            self.assertEqual(rows[0]["reason"] if rows else None, why)
        for t, why in [
            (START - timedelta(days=2), "EARLY"),
            (START - timedelta(minutes=9), "LATE"),
        ]:
            rows, _ = cycle(initial(DIGEST), feed(t), MODEL, t)
            self.assertEqual(rows[0]["reason"], why)
        for invalid in [
            dict(price="NaN"),
            dict(odd_status="1"),
            dict(market_type_id="223"),
            dict(market_name="1ère période"),
            dict(market_id="other"),
        ]:
            d = feed()
            d["gp"][GP[0]][0].update(invalid)
            rows, _ = cycle(initial(DIGEST), d, MODEL, FIRST)
            self.assertTrue(all(r["reason"] == "NO_PAIR" for r in rows))
        d = feed()
        d["gp"][GP[0]].pop()
        rows, _ = cycle(self.s, d, MODEL, FIRST)
        self.assertEqual(rows[0]["reason"], "NO_PAIR")
        self.assertFalse(self.s["primary"])

    def test_role_injury_and_missing_stat_not_zero(self):
        d = feed()
        pid = add_player(d)
        d["context"][GID] = dict(injuries={pid: "Out"})
        cycle(self.s, d, MODEL, FIRST)
        key = GID + "|receptions|" + pid
        self.assertEqual(self.s["primary"][key]["reason"], "UNAVAILABLE")
        d["games"][GID].update(home_score="20", away_score="10")
        d["stats"] = [dict(game_id=GID, player_id=pid, team="NO", receptions="8")]
        cycle(self.s, d, MODEL, START + timedelta(days=1))
        self.assertNotIn(key, self.s["settled"])
        d["stats"][0].update(team="ARI", receptions="0")
        cycle(self.s, d, MODEL, START + timedelta(days=2))
        self.assertEqual(self.s["settled"][key]["y"], 0)
        self.assertEqual(metrics(self.s, "receptions")["n"], 1)

    def test_reschedule_suspends(self):
        cycle(self.s, feed(), MODEL, FIRST)
        d = feed()
        d["games"][GID].update(gametime="14:00", home_score="24", away_score="0")
        cycle(self.s, d, MODEL, START + timedelta(days=2))
        self.assertEqual(self.s["suspended"], [GID])
        self.assertFalse(self.s["settled"])

    def test_flex_before_first_decision(self):
        early = START - timedelta(days=3)
        cycle(self.s, feed(early), MODEL, early)
        d = feed()
        d["games"][GID].update(gametime="14:00")
        for r in d["gp"][GP[0]]:
            r["start_date"] = (START + timedelta(hours=1)).isoformat()
        cycle(self.s, d, MODEL, FIRST)
        self.assertEqual(self.s["suspended"], [])
        self.assertEqual(len(self.s["primary"]), 1)

    def test_risk_limits(self):
        rows = [
            dict(
                key=str(i),
                gid=str(i // 2),
                week="16",
                market="total",
                price=2,
                pid="",
                line=45.5,
                source="",
                event="",
                market_p=0.5,
                reason="ALTERNATE",
                action="PASS",
                ev=0.1,
            )
            for i in range(14)
        ]
        decide(self.s, rows, {}, FIRST)
        self.assertEqual(account(self.s), (500, 50.5))
        self.assertIn("WEEK_LIMIT", {r["reason"] for r in rows})
        self.assertIn("GAME_LIMIT", {r["reason"] for r in rows})

    def test_evidence_and_official_date(self):
        page = b'<h1>2026 Week 16 Inactives</h1><a href="/players/test-player/">Test Player</a>'
        self.assertFalse(official_names(page, "15"))
        roster = [
            dict(
                team="NO",
                gsis_id="p",
                status="INA",
                full_name="Test Player",
                week="16",
                season="2026",
                game_type="REG",
            )
        ]
        c, alerts = context(
            {GID: GAME},
            {"roster": roster},
            START - timedelta(hours=1),
            lambda url: page,
        )
        self.assertEqual(c[GID]["official"], {"p": "Test Player"})
        self.assertFalse(alerts)
        c, _ = context({GID: GAME}, {"roster": roster}, FIRST, lambda url: page)
        self.assertFalse(c[GID]["official"])

    def test_weather_only_valid_period_and_host(self):
        point = dict(
            forecastHourly="https://api.weather.gov/gridpoints/LIX/1,1/forecast/hourly"
        )
        hourly = dict(
            updateTime=FIRST.isoformat(),
            periods=[
                dict(
                    startTime=START.isoformat(),
                    endTime=(START + timedelta(hours=1)).isoformat(),
                    temperature=40,
                    temperatureUnit="F",
                    windSpeed="10 mph",
                    shortForecast="Clear",
                )
            ],
        )

        def read(url):
            return json.dumps(
                dict(
                    properties=point
                    if "points/" in url and "gridpoints" not in url
                    else hourly
                )
            )

        self.assertEqual(
            forecast(GAME, FIRST, lambda u: read(u).encode())["temperature"], 40
        )
        point.update(forecastHourly="https://invalid.invalid/")
        with self.assertRaises(ValueError):
            forecast(GAME, FIRST, read)

    def test_journal_integrity_and_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            step(root, FIRST)
            s = step(root, FIRST + timedelta(minutes=20))
            self.assertEqual(verify(root, DIGEST), 2)
            d = feed()
            d["alerts"].append("</script><img src=x>")
            render(root, s, d, [], {})
            self.assertNotIn("<img src=x>", (root / "site/index.html").read_text())
            with self.assertRaises(ValueError):
                restore(root, "untrusted")
            s["primary"].clear()
            (root / "checkpoint.json").write_text(json.dumps(s))
            with self.assertRaises(ValueError):
                restore(root, DIGEST)

    def test_git_restore_publish_preserves_all_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            remote = base / "remote.git"
            env = dict(os.environ, PYTHONPATH=str(REPO))
            for key in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
                env.pop(key, None)

            def run(where, *args):
                return subprocess.check_output(args, cwd=where, text=True, env=env)

            run(base, "git", "init", "-q", "--bare", str(remote))
            run(remote, "git", "config", "uploadpack.allowFilter", "true")
            script = str(REPO / "live/persist.sh")
            for n in range(2):
                work = base / str(n)
                run(base, "git", "init", "-q", str(work))
                run(work, "git", "remote", "add", "origin", remote.as_uri())
                run(work, "git", "sparse-checkout", "set", "--no-cone", "/live/")
                run(work, "bash", script, "restore")
                s = step(work / ".astra/live", FIRST + timedelta(minutes=n))
                self.assertEqual(s["sequence"], n + 1)
                run(work, "bash", script, "publish")
            run(
                base,
                "git",
                "clone",
                "-q",
                "--branch",
                "astra-live",
                remote.as_uri(),
                "audit",
            )
            self.assertEqual(verify(base / "audit", DIGEST), 2)
            doc = json.loads((base / "audit/live-status.json").read_text())
            self.assertEqual(doc["sequence"], 2)
            self.assertEqual(doc["positions"], 1)
            self.assertEqual(doc["bank"], 500)
            self.assertNotIn("player", doc)
            self.assertEqual(doc["head"], s["head"])
