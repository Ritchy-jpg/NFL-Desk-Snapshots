"""Portable, escaped, network-free dashboard."""

import json
from pathlib import Path


def render(report, offers, books):
    payload = dict(
        report,
        offers=offers,
        depth=[
            {
                k: b[k]
                for k in (
                    "event",
                    "outcome",
                    "net_at_10_pusd",
                    "shares_at_10_pusd",
                    "ask_shares",
                    "observed_at_utc",
                )
            }
            for b in books
        ],
    )
    return (
        Path(__file__)
        .with_name("dashboard.html")
        .read_text()
        .replace(
            "__DATA__", json.dumps(payload, allow_nan=False).replace("<", "\\u003c")
        )
    )
