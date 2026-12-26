import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from astra.pipeline import GP
from operations.cycle import due, published_gp
from operations.markets import LIMITS, gp_rows, poly_rows, status
from operations.read import query
from operations.verify import finalize, wallet
from polymarket_scanner import LEAGUES, discover, non_quoted, public_json

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def t(seconds):
    return (NOW + timedelta(seconds=seconds)).isoformat()


def offer(**updates):
    return dict(
        dict(
            event_id="8",
            odd_id="9",
            start_date=t(6000),
            market_type_id="223",
            market_type="spread",
            market_name="Handicap prolongations",
            market_id="10",
            source_observed_at=t(-300),
            match="A vs. B",
            price="2",
            odd_status="0",
            selection="2 (+2.5)",
            line="-2.5",
        ),
        **updates,
    )


def book(**updates):
    return dict(
        dict(
            league="nfl",
            event="nfl-test",
            match="A vs B",
            observed_at_utc=t(-50),
            book_at_utc=t(-120),
            kickoff_utc=t(3456),
            status="OK",
            reference_status="OK",
            asset_id="11",
            market_id="42",
            market_type="receptions",
            question="Sample: Receptions O/U 2.5",
            outcome="Over",
            provider_line="2.5",
            ask=".5",
            bid=".48",
            ask_shares="50",
            bid_shares="40",
            fee_rate=".03",
        ),
        **updates,
    )


class Operations(unittest.TestCase):
    def test_gp_price_clock_and_spread(self):
        row = next(gp_rows([offer()], NOW))
        self.assertEqual(
            (row["side"], row["line"], row["status_at_capture"]), ("away", 2.5, "OPEN")
        )
        self.assertEqual(status(row, NOW + timedelta(microseconds=1)), "STALE")
        for r, state in [
            (offer(selection="2 (-2.5)"), "UNMAPPED"),
            (offer(source_observed_at=t(1)), "INVALID"),
            (offer(odd_status="4"), "UNAVAILABLE"),
        ]:
            self.assertEqual(next(gp_rows([r], NOW))["status_at_capture"], state)
        self.assertEqual(
            next(gp_rows([offer(), offer()], NOW))["status_at_capture"], "INVALID"
        )

    def test_poly_requires_both_clocks_and_keeps_costs(self):
        row = next(poly_rows([book()], NOW))
        self.assertEqual(row["status_at_capture"], "OPEN")
        self.assertEqual(
            (row["player"], row["decimal"], row["bid_shares"], row["fee_rate"]),
            ("Sample", 2, 40, 0.03),
        )
        self.assertEqual(status(row, NOW + timedelta(seconds=0.01)), "STALE")
        for r, state in [
            (book(observed_at_utc=t(-121)), "STALE"),
            (book(status="CLOSED"), "CLOSED"),
            (book(book_at_utc=None), "NOT_COLLECTED"),
            (book(reference_status="THIN_BOOK"), "FILTERED"),
        ]:
            self.assertEqual(next(poly_rows([r], NOW))["status_at_capture"], state)
        self.assertEqual(list(poly_rows([book(league="other")], NOW)), [])

    def test_index_no_false_absence_or_mixed_cycles(self):
        name = "markets/gp-8-0.json"
        body = json.dumps(dict(head="abc", rows=list(gp_rows([offer()], NOW)))).encode()
        page = dict(path=name, sha256=hashlib.sha256(body).hexdigest())
        meta = dict(
            matches={"8": dict(match="A vs B", pages=[page])},
            coverage="COMPLETE",
            checked_at=t(-300),
        )
        index = dict(
            head="abc",
            schema=1,
            league="NFL",
            limits=LIMITS,
            sequence=2,
            as_of=t(0),
            source={"gp": meta},
        )

        def get(kind, at=NOW):
            data = {"market-index.json": json.dumps(index).encode(), name: body}
            return query(data.__getitem__, "gp", "8", kind, lambda: at)["rows"][0][
                "status"
            ]

        self.assertEqual(get("spread"), "OPEN")
        self.assertEqual(get("total"), "ABSENT")
        self.assertEqual(get("total", NOW + timedelta(seconds=1)), "STALE")
        meta["coverage"] = "PARTIAL"
        self.assertEqual(get("total"), "NOT_COLLECTED")
        index["head"] = "xyz"
        with self.assertRaises(ValueError):
            get("spread")
        page["path"] = "../other"
        with self.assertRaises(ValueError):
            get("spread")

    def test_digest_clock_and_coverage(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            raw = ("source_observed_at\n" + t(-301) + "\n").encode()
            for f in GP:
                (root / f).write_bytes(raw)
            cov = json.dumps(
                dict(
                    complete=True,
                    expected_events=1,
                    successful_events=1,
                    props=1,
                    main_contracts=1,
                )
            ).encode()
            (root / "nfl_gp_coverage.json").write_bytes(cov)
            (root / "gp_nfl_manifest.json").write_text(
                json.dumps(
                    dict(
                        files={f: hashlib.sha256(raw).hexdigest() for f in GP},
                        coverage_sha256=hashlib.sha256(cov).hexdigest(),
                    )
                )
            )
            meta = published_gp(root, NOW)
            self.assertTrue(meta["complete"])
            self.assertEqual(meta["oldest"], t(-301))
            (root / "nfl_gp_coverage.json").write_text("{}")
            self.assertFalse(published_gp(root, NOW).get("complete"))
            (root / GP[0]).write_text("different")
            self.assertEqual(published_gp(root, NOW)["status"], "invalid")

    def test_delayed_fallback_does_not_skip_gp(self):
        with patch("operations.cycle.restore", return_value=dict(last=t(-1199))):
            self.assertFalse(due(None, "schedule", NOW))
            self.assertTrue(due(None, "push", NOW))
            self.assertTrue(due(None, "schedule", NOW + timedelta(seconds=1)))

    def test_wallet_separation_and_retroactive_guard(self):
        row = dict(action="PAPER", at=t(0), source=t(-300), start=t(1))
        early = dict(primary={"a": row}, settled={})
        self.assertEqual(wallet(early)["reserved"], 10.1)
        self.assertEqual(wallet(dict(primary={}, settled={}))["reserved"], 0)
        row["start"] = t(0)
        with self.assertRaises(ValueError):
            wallet(early)

    def test_only_settled_paper_positions_enter_both_wallet_counts(self):
        row = dict(action="PAPER", at=t(0), source=t(-10), start=t(600))
        passed = dict(row, action="PASS")
        outcomes = {"pass": dict(profit=0, y=1)}
        confirmed = dict(
            head="tip",
            primary={"pass": passed, "loss": row, "open": row, "push": row},
            settled=dict(
                outcomes, loss=dict(profit=-10.1, y=0), push=dict(profit=0, y=None)
            ),
        )
        early = dict(live="tip", primary={"pass": passed}, settled=outcomes)
        status = dict(head="tip", bank=489.9, reserved=10.1, positions=3, settled=2)
        with (
            TemporaryDirectory() as tmp,
            patch("operations.verify.check", return_value={"head": "tip"}),
            patch("operations.verify.restore", return_value=confirmed),
            patch("operations.verify.restore_early", return_value=early),
        ):
            root = Path(tmp)
            (root / "early-state.json").touch()
            path = root / "live-status.json"
            path.write_text(json.dumps(status))
            finalize(root)
            accounts = json.loads((root / "market-index.json").read_bytes())["paper"]
            self.assertEqual(accounts["confirmed"]["settled"], 2)
            self.assertEqual(accounts["early"]["settled"], 0)
            self.assertEqual(accounts["early"]["bank"], 500)
            for changed in (dict(settled=3), dict(bank=500), dict(head="other")):
                path.write_text(json.dumps(dict(status, **changed)))
                with self.assertRaisesRegex(ValueError, "confirmed wallet mismatch"):
                    finalize(root)

    def test_reject_orphan_and_paid_pass(self):
        for primary in ({}, {"x": dict(action="PASS")}):
            with self.assertRaises(ValueError):
                wallet(dict(primary=primary, settled={"x": dict(profit=1)}))

    def test_provider_closure_requires_explicit_evidence(self):
        event = dict(
            slug="nfl-test",
            title="Test",
            startTime=t(3000),
            markets=[
                dict(id="1", closed=True),
                dict(id="2", acceptingOrders=False),
                dict(id="3"),
                dict(id="4"),
            ],
        )
        observed = list(
            non_quoted([event], [(event, event["markets"][3], [], [])], t(-10))
        )
        self.assertEqual(
            [r["status_at_capture"] for r in poly_rows(observed, NOW)],
            ["CLOSED", "UNAVAILABLE", "NOT_COLLECTED"],
        )
        self.assertTrue(all(not r["decimal"] for r in poly_rows(observed, NOW)))

    def test_retry_respects_provider_refusal(self):
        from urllib.error import HTTPError

        for code, delay in [(403, "1"), (429, "75"), (429, "invalid")]:
            error = HTTPError(
                "https://example.invalid", code, "refused", {"Retry-After": delay}, None
            )
            with patch(
                "polymarket_scanner.urllib.request.urlopen", side_effect=error
            ) as get:
                with self.assertRaises(HTTPError):
                    public_json(None, 1)
                self.assertEqual(get.call_count, 1)

    def test_no_other_league_or_scheduler(self):
        self.assertEqual(LEAGUES, {"nfl": "nfl"})
        with self.assertRaises(ValueError):
            discover("ncaa", "0", NOW, 7)
        w = Path(__file__).resolve().parents[1] / ".github/workflows"
        if w.exists():
            self.assertEqual(
                [p.name for p in w.glob("*.yml") if "cron:" in p.read_text()],
                ["astra.yml"],
            )


class ArchivedCapture(unittest.TestCase):
    def test_gp_archive_at_its_own_manifest_time_never_enters_a_ledger(self):
        from live.sources import csv_rows, stamp

        folder = Path(__file__).resolve().parents[1] / "output"
        file = folder / "gp_nfl_manifest.json"
        if not file.exists():
            self.skipTest("Source-only checkout")
        # Preview only, no call into inference, settlement or persistence.
        at = stamp(json.loads(file.read_bytes())["generated_at"])
        meta = published_gp(folder, at)
        self.assertEqual(meta["status"], "ok")
        rows = [r for name in GP for r in csv_rows((folder / name).read_bytes())]
        observed = list(gp_rows(rows, at))
        active = [r for r in observed if r["status_at_capture"] == "OPEN"]
        self.assertGreater(len(active), 0)
        self.assertTrue(
            all(status(r, at + timedelta(seconds=301)) != "OPEN" for r in active)
        )
        self.assertTrue(
            all(
                0 <= (at - stamp(r["observed_at"])).total_seconds() <= 300
                for r in active
            )
        )
        print(
            f"::notice::GP historical parser only {len(active)} open at {at.isoformat()}, zero after 301 s"
        )
