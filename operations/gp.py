"""Bounded public Golden Palace NFL reads, emitting the two existing GP contracts."""

import csv
import hashlib
import json
import time
from datetime import datetime
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from astra.pipeline import GP
from live.engine import MAIN
from live.sources import now, stamp
from live.store import encode

BASE = "https://sb2frontend-altenar2.biahosted.com/api/widget/"
COMMON = "event_id source_observed_at match"
END = "price odd_status is_main_bet"
SCHEMAS = [
    (
        COMMON
        + " start_date market_type market_name market_type_id sport_market_id market_id market_sv odd_id selection line "
        + END
    ).split(),
    (
        COMMON
        + " player short_name market market_type_id sport_market_id child_market_id market_sv odd_id selection line raw_sv "
        + END
    ).split(),
]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def load(endpoint, params, sleep=time.sleep):
    if endpoint not in {"GetEvents", "GetEventDetails"}:
        raise ValueError("unapproved endpoint")
    offset = datetime.now(ZoneInfo("Europe/Brussels")).utcoffset()
    query = dict(
        integration="goldenpalace",
        deviceType=1,
        numFormat="en-GB",
        countryCode="BE",
        culture="fr-FR",
        timezoneOffset=-int(offset.total_seconds() / 60),
        **params,
    )
    req = Request(
        BASE + endpoint + "?" + urlencode(query), headers={"Accept": "application/json"}
    )
    for attempt in range(2):
        try:
            with build_opener(NoRedirect()).open(req, timeout=8) as response:
                if response.status != 200:
                    raise ValueError("invalid response")
                raw = response.read(12_000_001)
                if len(raw) > 12_000_000:
                    raise ValueError("size")
                return json.loads(raw)
        except HTTPError as exc:
            if attempt or exc.code not in (429, 500, 502, 503, 504):
                raise
            delay = (exc.headers or {}).get("Retry-After", "2")
            if not delay.isdigit() or int(delay) > 8:
                raise
            sleep(max(1, int(delay)))
        except (TimeoutError, ConnectionError, URLError, HTTPException):
            if attempt:
                raise
            sleep(2)


def selections(event, seen):
    odds = {}
    for odd in event["odds"]:
        key = str(odd["id"])
        if not key.isdigit() or key in odds:
            raise ValueError("ambiguous selection")
        odds[key] = odd
    base = dict(
        event_id=event["id"],
        match=event["name"].strip(),
        source_observed_at=seen.isoformat(),
    )
    if not base["match"] or not event.get("startDate"):
        raise ValueError("event")
    stamp(event["startDate"])
    for idx, group in enumerate(("markets", "childMarkets")):
        for contract in event[group]:
            kind = str(contract["typeId"])
            if idx and not contract.get("childName") or not idx and kind not in MAIN:
                continue
            if not str(contract["id"]).isdigit():
                raise ValueError("contract")
            fields = dict(
                base,
                market_type_id=kind,
                sport_market_id=contract.get("sportMarketId"),
                market_sv=contract.get("sv"),
            )
            ids = {str(i) for col in contract["desktopOddIds"] for i in col}
            for oid in sorted(ids):
                odd = odds[oid]
                entry = dict(
                    fields,
                    odd_id=oid,
                    selection=odd.get("name"),
                    price=odd.get("price"),
                    odd_status=odd.get("oddStatus"),
                    is_main_bet=odd.get("isMB"),
                )
                if idx:
                    entry.update(
                        player=contract["childName"],
                        short_name=contract.get("shortName"),
                        market=contract.get("name"),
                        child_market_id=contract["id"],
                        line=odd.get("name"),
                        raw_sv=odd.get("sv"),
                    )
                else:
                    entry.update(
                        start_date=event["startDate"],
                        market_type=MAIN[kind],
                        market_name=contract.get("name"),
                        market_id=contract["id"],
                        line=odd.get("sv"),
                    )
                yield idx, entry


def collect(folder, get=load, clock=now):
    board = get("GetEvents", dict(champIds="3281", sportId=0, eventCount=0))
    ids = sorted({str(k) for day in board["dates"] for k in day["eventIds"]})
    if len(ids) > 80 or any(not i.isdigit() for i in ids):
        raise ValueError("board")
    accepted, failed, rows = [], [], [[], []]
    for event_id in ids:
        try:
            event = get("GetEventDetails", dict(eventId=event_id, showNonBoosts="true"))
            seen = clock()
            if str(event["id"]) != event_id:
                raise ValueError("event identity")
            entries = list(selections(event, seen))
        except HTTPError as exc:
            if 400 <= exc.code < 500:
                raise
            failed.append(event_id)
            continue
        except (
            OSError,
            HTTPException,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            failed.append(event_id)
            continue
        accepted.append(event_id)
        for group, row in entries:
            rows[group].append(row)
    report = dict(
        mode="direct",
        observed=clock().isoformat(),
        events=accepted,
        failed=failed,
        complete=not failed,
        counts=list(map(len, rows)),
    )
    hashes = {}
    for name, fields, data in zip(GP, SCHEMAS, rows, strict=True):
        target = folder / name
        with target.open("w", encoding="utf-8", newline="") as stream:
            out = csv.DictWriter(stream, fieldnames=fields)
            out.writeheader()
            out.writerows(data)
        hashes[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    (folder / "gp_nfl_manifest.json").write_bytes(
        encode(dict(files=hashes, coverage=report))
    )
    return report


if __name__ == "__main__":
    import sys
    from pathlib import Path

    root = Path(sys.argv[1])
    try:
        meta = collect(root)
    except HTTPError as exc:
        print(f"::warning::GP unavailable HTTP {exc.code}")
        raise SystemExit(1) from None
    except Exception as exc:
        print("::warning::GP unavailable " + type(exc).__name__)
        raise SystemExit(1) from None
    print(
        "::notice::GP",
        len(meta["events"]),
        "events",
        len(meta["failed"]),
        "unavailable",
        meta["counts"],
    )
