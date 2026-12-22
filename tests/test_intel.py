"""Synthetic articles and snapshots never leave the temporary test directory."""

import gzip
import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from test_live import FIRST, GID, START, step

from intel.__main__ import enrich
from intel.brief import build, positions, signals
from intel.catalog import CLUBS, FEEDS, site
from intel.collect import depth_changes, gather, permissions, read
from intel.news import Metadata, canonical, classify, feed, grouped, item, merge

URL = FEEDS["ESPN NFL"]
T = FIRST.isoformat()
TITLE = "Cardinals announce roster moves"
XML = f"""<rss><channel><item><title>{TITLE}</title><link>https://www.espn.com/nfl/story/1?track=a</link><pubDate>{T}</pubDate></item></channel></rss>""".encode()


class IntelTests(unittest.TestCase):
    def test_metadata(self):
        self.assertEqual(len(CLUBS), 32)
        [row] = feed(XML, URL, FIRST)
        self.assertEqual(row["level"], "probable")
        self.assertEqual(row["teams"], ["ARI"])
        self.assertNotIn("?", row["url"])
        video = Metadata()
        video.feed(
            f'<script type="application/ld+json">{{"@type":"VideoObject","name":"Press conference with the head coach","uploadDate":"{T}"}}</script>'
        )
        [v] = video.stories(site("ARI"), "/video/press-conference", FIRST, "ARI")
        self.assertEqual((v["level"], v["tags"]), ("confirmed", ["quote"]))
        atom = f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>{TITLE}</title><published>{T}</published><link href="/news/transaction"/></entry></feed>'
        self.assertEqual(
            feed(atom.encode(), site("ARI"), FIRST, "ARI")[0]["level"], "confirmed"
        )

    def test_no_guess(self):
        for date in (
            None,
            "",
            "2026-12-20",
            START.isoformat(),
            (FIRST - timedelta(days=8)).isoformat(),
        ):
            self.assertIsNone(item(URL, TITLE, "/nfl/1", date, FIRST))
        for title in (
            "NBA Kings sign veteran",
            "Cardinals fantasy injury",
            "Players injured",
        ):
            self.assertIsNone(item(URL, title, "/nfl/1", T, FIRST))
        self.assertEqual(
            classify("Analysis of the pass rush", True), ("opinion", ["tactics"])
        )
        self.assertEqual(classify("QB likely to miss practice", True)[0], "probable")
        self.assertEqual(classify("Cardinals injury report", True)[0], "confirmed")
        self.assertIsNone(item(URL, TITLE, "", T, FIRST))

    def test_untrusted_routes(self):
        for path in (
            "//other.example/x",
            "https://www.espn.com@bad.example/nfl/1",
            "javascript:alert(1)",
            "/nfl/%252e",
            "/nfl/\\x",
        ):
            with self.assertRaises(ValueError):
                canonical(URL, path)
        with self.assertRaises(ValueError):
            read("https://x.com/NFL")
        with self.assertRaises(ValueError):
            feed(b"<!DOCTYPE rss><rss/>", URL, FIRST)
        get = permissions(site("ARI"), lambda url: b"User-agent: *\nDisallow: /news")
        with self.assertRaises(PermissionError):
            get(site("ARI") + "/news/")

    def test_dedup_and_revisions(self):
        [row] = feed(XML, URL, FIRST)
        later = FIRST + timedelta(minutes=3)
        [r] = merge([row], feed(XML, URL, later), later)
        self.assertEqual(r["seen"], T)
        copy = item(FEEDS["CBS Sports NFL"], TITLE, "/nfl/story/2", T, later)
        [r] = grouped([r, copy])
        self.assertEqual(len(r["also"]), 1)
        self.assertEqual(r["level"], "probable")
        rev = item(URL, TITLE + " and injury", "/nfl/story/1", T, later)
        self.assertEqual(grouped([row, rev])[0]["id"], rev["id"])
        self.assertFalse(merge([row], [], FIRST + timedelta(days=8)))

    def test_partial_outage_and_cache(self):
        def load(url):
            if "espn.com" not in url:
                raise TimeoutError
            return b"" if url.endswith("/robots.txt") else XML

        rows, checks = gather([], {}, load, lambda: FIRST)
        self.assertEqual(len(rows), 1)
        self.assertEqual(checks["CBS Sports NFL"]["status"], "offline")
        self.assertFalse(gather([], {"checks": checks}, load, lambda: FIRST)[0])

    def test_role_changes(self):
        raw = "team,dt,pos_abb,gsis_id,pos_rank,player_name\n" + "".join(
            f"ARI,{(FIRST + timedelta(hours=h)).isoformat()},QB,x,{n},Test\n"
            for h, n in [(-1, 3), (0, 1), (1, 2)]
        )
        [role] = depth_changes(gzip.compress(raw.encode()), FIRST)
        self.assertIn("3 → 1", role["title"])
        self.assertEqual(role["published"], T)
        records = signals(
            GID,
            dict(
                roles={"x": dict(name="Test", through=15, targets=-4)},
                injuries={"x": "Questionable"},
            ),
            T,
        )
        self.assertEqual({r["kind"] for r in records}, {"usage", "injury"})
        self.assertTrue(all(r["published"] is None for r in records))

    def test_sidecar_isolation_and_no_reassignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = step(root, FIRST)
            snapshot = (root / "checkpoint.json").read_bytes()
            report = enrich(
                root, True, lambda *_: (feed(XML, URL, FIRST), {}), lambda: FIRST
            )
            self.assertEqual(report["games"][0]["counts"]["probable"], 1)
            self.assertEqual((root / "checkpoint.json").read_bytes(), snapshot)
            self.assertIn(TITLE, (root / "site/index.html").read_text())
            brief = json.loads((root / "intel-brief.json").read_bytes())
            self.assertEqual(brief["positions"][0]["proof"], state["head"])
            late = positions(
                state, {GID: dict(roof="open")}, {}, {"at": START.isoformat()}
            )
            [p] = late.values()
            self.assertIn("unknown", p["risks"])
            self.assertNotIn("weather", p["risks"])
            cache = json.loads((root / "intel-cache.json").read_bytes())
            state["starts"]["2026_17_ARI_LA"] = (START + timedelta(days=6)).isoformat()
            _, r, _ = build(state, {"at": T}, {}, cache, cache["records"], {}, START)
            self.assertFalse(r["games"][0]["items"])

    def test_entertainment_excluded_even_if_previously_cached(self):
        title = "Giants story hits the big screen in new film"
        self.assertIsNone(classify(title, False))
        [record] = feed(XML, URL, FIRST)
        self.assertFalse(merge([dict(record, title=title)], [], FIRST))
        self.assertEqual(
            classify("Giants film study on pass protection", False)[0], "opinion"
        )

    @patch("intel.collect.build_opener")
    def test_empty_robots_and_empty_feed_are_distinct(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.status = 204
        self.assertEqual(read(site("ARI") + "/robots.txt"), b"")
        with self.assertRaises(HTTPError):
            read(URL)
        response.status = 403
        with self.assertRaises(HTTPError):
            read(site("ARI") + "/robots.txt")
