"""Small public read-only indexes, derived solely from verified LIVE evidence."""

import gzip
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import timedelta

from astra.markets import TYPES, normalize
from astra.pipeline import GP, fresh_book
from live.engine import MAIN
from live.inference import frozen
from live.sources import csv_rows, stamp
from live.store import content, encode, restore

BASE = "https://raw.githubusercontent.com/Ritchy-jpg/NFL-Desk-Snapshots/astra-live/"
LIMITS = {"gp": 300, "poly": 120}


def number(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def status(row, at):
    """Time-sensitive view. Never upgrade a rejected quote."""
    state = row["status_at_capture"]
    if state in ("NOT_COLLECTED", "CLOSED", "ABSENT"):
        return state
    if state == "INVALID":
        return state
    if row.get("kickoff") and at >= stamp(row["kickoff"]):
        return "ENDED_PREGAME"
    if not row.get("observed_at") or stamp(row["observed_at"]) > at:
        return "INVALID"
    if row.get("valid_until") and at > stamp(row["valid_until"]):
        return "STALE"
    return state


def gp_rows(entries, at):
    identities = Counter(r.get("odd_id") for r in entries)
    starts = defaultdict(set)
    for r in entries:
        if r.get("start_date"):
            starts[r["event_id"], r["match"], r["source_observed_at"]].add(
                r["start_date"]
            )
    for r in entries:
        player = r.get("player") or None
        kind = (TYPES if player else MAIN).get(r["market_type_id"])
        price = number(r.get("price"))
        ts = r["source_observed_at"]
        games = starts[r["event_id"], r["match"], ts]
        start = next(iter(games)) if len(games) == 1 else None
        side = r.get("selection")
        line = number(r.get("raw_sv", r.get("line")))
        reason = "OPEN"
        try:
            k, value, positive = normalize(r)
            if (
                k != kind
                or "prolong"
                not in (r.get("market_name") or r.get("market") or "").lower()
            ):
                raise ValueError()
            side = (
                ("home" if positive else "away")
                if k in ("moneyline", "spread")
                else ("over" if positive else "under")
            )
            line = (
                None
                if k == "moneyline"
                else -value
                if k == "spread" and not positive
                else value
            )
        except (ValueError, TypeError, KeyError):
            reason = "UNMAPPED"
        if r.get("odd_status") != "0":
            reason = "UNAVAILABLE"
        if (
            not r.get("odd_id")
            or identities[r["odd_id"]] != 1
            or not start
            or price is None
            or price <= 1
        ):
            reason = "INVALID"
        try:
            expires = (stamp(ts) + timedelta(seconds=300)).isoformat()
            if start:
                stamp(start)
        except (ValueError, TypeError):
            continue
        row = dict(
            source="gp",
            match_id=r["event_id"],
            match=r["match"],
            kickoff=start,
            player=player,
            market=kind or r.get("market"),
            provider_market=r.get("market") or r.get("market_name"),
            market_id=r.get("child_market_id") or r.get("market_id"),
            selection_id=r["odd_id"],
            line=line,
            side=side,
            selection=r.get("selection"),
            decimal=price if price and price > 1 else None,
            observed_at=ts,
            valid_until=expires,
            provider_status=r.get("odd_status"),
            status_at_capture=reason,
        )
        row["status_at_capture"] = status(row, at)
        yield row


def poly_rows(entries, at):
    for r in entries:
        if r.get("league") != "nfl" or not r.get("event", "").startswith("nfl-"):
            continue
        label = r.get("question") or ""
        player = None
        match = re.fullmatch(
            r"(.{2,70}): (?:Passing|Rushing|Receiving|Receptions|Longest Reception|Anytime|[0-9]+\+ Touchdowns|Interceptions|Completions).*",
            label,
        )
        if match and " vs. " not in match[1]:
            player = match[1]
        first = re.fullmatch(r"Will (.{2,70}) score the first touchdown\?", label)
        if first:
            player = first[1]
        state = "OPEN" if fresh_book(r, at) else "FILTERED"
        ts = r.get("observed_at_utc") or None
        book = r.get("book_at_utc") or None
        expires = None
        if r.get("status") in ("CLOSED", "UNAVAILABLE"):
            state = r["status"]
        elif not ts or not book:
            state = "NOT_COLLECTED"
        else:
            expires = (min(stamp(ts), stamp(book)) + timedelta(seconds=120)).isoformat()
            if r.get("status") == "STALE_BOOK" or stamp(expires) < at:
                state = "STALE"
            if stamp(book) > at or stamp(ts) > at:
                state = "INVALID"
        ask = number(r.get("ask"))
        yield dict(
            source="poly",
            match_id=r["event"],
            match=r["match"],
            kickoff=r.get("kickoff_utc"),
            player=player,
            market=r.get("market_type"),
            market_id=r.get("market_id"),
            selection_id=r.get("asset_id") or None,
            line=number(r.get("provider_line")),
            line_basis="provider (see selection)"
            if "spread" in (r.get("market_type") or "")
            else "provider",
            side=r.get("outcome") or None,
            selection=label,
            observed_at=ts,
            book_at=book,
            valid_until=expires,
            decimal=1 / ask if ask and 0 < ask < 1 else None,
            decimal_net_10=number(r.get("decimal_at_10_pusd")),
            bid=number(r.get("bid")),
            ask=ask,
            bid_shares=number(r.get("bid_shares")),
            ask_shares=number(r.get("ask_shares")),
            fee_rate=number(r.get("fee_rate")),
            provider_status=r.get("status"),
            reference_status=r.get("reference_status"),
            status_at_capture=state,
        )


def evidence(root, e):
    raw = []
    for name in GP:
        if name not in e["sources"]:
            raw = []
            break
        digest = e["sources"][name]["sha256"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("digest")
        data = gzip.decompress(
            (root / "history" / name / (digest + ".gz")).read_bytes()
        )
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("corrupt GP")
        raw.extend(csv_rows(data))
    books = e["sources"].get("books")
    return raw, content(root, "books.json", books["sha256"]) if books else []


def export(root, folder, timing):
    s = restore(root, frozen()[1])
    event = content(root, "events", s["head"])
    at = stamp(event["at"])
    gp, books = evidence(root, event)
    diag = folder / "diagnostics.json"
    try:
        poly_meta = json.loads(diag.read_bytes())["leagues"]["nfl"]
    except (OSError, ValueError, TypeError, KeyError):
        poly_meta = {}
    records = {"gp": gp_rows(gp, at), "poly": poly_rows(books, at)}
    dest = root / "markets"
    dest.mkdir(exist_ok=True)
    index = dict(
        schema=1,
        league="NFL",
        head=s["head"],
        sequence=s["sequence"],
        as_of=s["last"],
        gap_seconds=(at - stamp(s["timeline"][1]["at"])).total_seconds()
        if len(s["timeline"]) > 1
        else None,
        timing=timing,
        limits=LIMITS,
        reference="poly",
        source={},
    )
    for source, rows in records.items():
        events = defaultdict(list)
        counts = Counter()
        for row in rows:
            key = row["match_id"]
            if not re.fullmatch(r"[a-z0-9-]{1,90}", key):
                raise ValueError("event id")
            events[key].append(row)
            counts[row["status_at_capture"]] += 1
        complete = (
            timing["gp"].get("complete") is True
            if source == "gp"
            else bool(poly_meta and not poly_meta.get("errors"))
        )
        success = timing[source]["status"] == "ok"
        coverage = (
            "COMPLETE"
            if complete and success
            else "PARTIAL"
            if events
            else "NOT_COLLECTED"
        )
        meta = dict(
            coverage=coverage,
            fresh=counts["OPEN"],
            counts=dict(counts),
            matches={},
            checked_at=timing[source].get("oldest" if source == "gp" else "started"),
        )
        for key, values in sorted(events.items()):
            # Split large games so GitHub's contents API can return the JSON inline.
            pages = []
            for n in range(0, len(values), 350):
                data = encode(
                    dict(head=s["head"], as_of=s["last"], rows=values[n : n + 350])
                )
                name = f"{source}-{key}-{n // 350}.json"
                (dest / name).write_bytes(data)
                pages.append(
                    dict(
                        path="markets/" + name,
                        sha256=hashlib.sha256(data).hexdigest(),
                        url=BASE + "markets/" + name,
                    )
                )
            meta["matches"][key] = dict(
                match=values[0]["match"], rows=len(values), pages=pages
            )
        index["source"][source] = meta
    index["published_from"] = timing["run_id"]
    tmp = root / "market-index.tmp"
    tmp.write_bytes(encode(index))
    tmp.replace(root / "market-index.json")
    return index["source"]


def lookup(index, source, event, market, at, read):
    """Do not infer a closure from a missing response or a changed branch tip."""
    meta = index["source"][source]
    rows = []
    for page in meta["matches"].get(event, {}).get("pages", []):
        if not re.fullmatch(r"markets/[a-z0-9-]+\.json", page["path"]):
            raise ValueError("unexpected page")
        raw = read(page["path"])
        if hashlib.sha256(raw).hexdigest() != page["sha256"]:
            raise ValueError("changed page, reload index")
        doc = json.loads(raw)
        if doc["head"] != index["head"] or any(
            r["source"] != source or r["match_id"] != event for r in doc["rows"]
        ):
            raise ValueError("mixed cycles")
        rows.extend(
            dict(r, status=status(r, at))
            for r in doc["rows"]
            if market in (r["market"], r["market_id"], "*")
        )
    if rows:
        return rows
    checked = meta.get("checked_at")
    age = (at - stamp(checked)).total_seconds() if checked else -1
    missing = "NOT_COLLECTED"
    if (
        event in meta["matches"]
        and meta["coverage"] == "COMPLETE"
        and age >= 0
        and at >= stamp(index["as_of"])
    ):
        missing = "ABSENT" if age <= index["limits"][source] else "STALE"
    return [dict(source=source, match_id=event, market=market, status=missing)]
