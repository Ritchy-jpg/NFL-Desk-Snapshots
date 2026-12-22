"""Game summaries and an optional, bounded companion to live-status.json."""

from collections import Counter
from datetime import timedelta

from .catalog import SOURCES
from .news import grouped, identifier, utc

LEVELS = ("confirmed", "probable", "opinion")
LABELS = {
    "injury": "disponibilité",
    "roster": "effectif",
    "role": "rôle",
    "tactics": "tactique",
    "quote": "déclaration",
}
PRIORITY = {"injury": 0, "roster": 1, "quote": 2, "tactics": 3, "role": 4}


def signals(gid, ctx, stamp):
    """Report observed differences, never infer an absence or the next starter."""
    emitted = []

    def add(pid, title, tag, source, kind):
        emitted.append(
            dict(
                id=identifier(gid, pid, title),
                pid=pid,
                gid=gid,
                teams=[],
                title=title,
                source="NFL.com + nflverse"
                if source == "official"
                else "nflverse · " + source,
                url=SOURCES[source],
                tags=[tag],
                kind=kind,
                level="confirmed",
                published=None,
                seen=stamp,
            )
        )

    roles = ctx.get("roles", {})
    for pid, status in ctx.get("injuries", {}).items():
        name = roles.get(pid, {}).get("name") or ctx.get("ina", {}).get(pid) or pid
        add(pid, f"{name} · statut déclaré « {status} »", "injury", "injury", "injury")
    for pid, name in ctx.get("ina", {}).items():
        if pid in ctx.get("official", {}):
            add(pid, f"{name} · inactif corroboré", "roster", "official", "inactive")
        else:
            add(
                pid,
                f"{name} · statut INA relayé, non corroboré",
                "roster",
                "roster",
                "inactive",
            )
    for pid, r in roles.items():
        changes = []
        for key, label, cut in [
            ("snap_pp", "pts de présence offensive", 20),
            ("targets", "cibles", 4),
            ("carries", "courses", 5),
            ("attempts", "passes tentées", 8),
        ]:
            if key in r and abs(r[key]) >= cut:
                changes.append(f"{r[key]:+g} {label}")
        if changes:
            text = (
                f"{r['name']} · S{r['through']} · "
                + ", ".join(changes)
                + " vs moyenne des trois apparitions précédentes"
            )
            add(
                pid,
                text,
                "role",
                "snaps" if abs(r.get("snap_pp", 0)) >= 20 else "stats",
                "usage",
            )
            if len(changes) > 1 and abs(r.get("snap_pp", 0)) >= 20:
                emitted[-1]["references"] = [SOURCES["stats"]]
    return emitted


def schedule(state, at):
    out = {}
    for gid, start in sorted(state["starts"].items(), key=lambda x: x[1]):
        if not at < utc(start) <= at + timedelta(days=7) or gid in state["suspended"]:
            continue
        for team in gid.split("_")[2:]:
            out.setdefault(team, gid)
    return out


def matchup(gid, start, stories, ctx):
    # Current structured status only. Old versions remain archived.
    items = grouped(stories)
    items.sort(
        key=lambda i: (
            PRIORITY[i["tags"][0]],
            i["kind"] == "usage",
            -utc(i["published"] or i["seen"]).timestamp(),
        )
    )
    counts = Counter(r["level"] for r in items)
    topics = Counter(tag for r in items for tag in r["tags"])
    named = [r for r in items if r["kind"] in ("injury", "inactive", "depth", "usage")]
    highlights = [r["title"] for r in named[:2]]
    if any(r["kind"] == "editorial" for r in items):
        highlights.append(
            "Thèmes des publications · "
            + ", ".join(
                LABELS[k]
                for k in LABELS
                if any(k in r["tags"] and r["kind"] == "editorial" for r in items)
            )
        )
    warnings = []
    if len(ctx.get("teams", [])) < 2:
        warnings.append("Effectifs de la semaine incomplets")
    if not ctx.get("official"):
        warnings.append("Aucun inactif corroboré à ce relevé")
    if not any(r["kind"] == "editorial" for r in items):
        warnings.append("Aucun titre éditorial daté retenu")
    return dict(
        gid=gid,
        start=start,
        items=items,
        highlights=highlights,
        counts={k: counts[k] for k in LEVELS},
        topics=dict(topics),
        warnings=warnings,
    )


def positions(state, contexts, prior, event):
    """Preserve the price and the selected side. Never attach later news to a decision."""
    saved = dict(prior)
    for row in state["primary"].values():
        if row["action"] != "PAPER":
            continue
        uid = identifier(row["key"], row["at"])
        if uid in saved:
            continue
        risks = ["price", "model"]
        pid = row["pid"]
        g = row["gid"]
        if row["at"] == event["at"] and g in contexts:
            c = contexts[g]
            if pid:
                if pid in c.get("injuries", {}):
                    risks.append("injury")
                if not c.get("official"):
                    risks.append("availability")
                if any(
                    r["pid"] == pid and r["kind"] == "usage"
                    for r in signals(g, c, row["at"])
                ):
                    risks.append("usage")
            if c.get("roof") != "dome" and not c.get("weather"):
                risks.append("weather")
            if not event["sources"].get("pinnacle", {}).get("fresh"):
                risks.append("benchmark")
        else:
            risks.append("unknown")
        keys = (
            "gid",
            "market",
            "line",
            "positive",
            "player",
            "price",
            "p",
            "source",
            "at",
            "start",
        )
        pos = {k: row[k] for k in keys}
        saved[uid] = dict(
            **pos,
            id=uid,
            risks=risks,
            proof=state["head"] if row["at"] == event["at"] else None,
        )
    return saved


def build(state, event, contexts, cache, records, checks, at):
    schedule_by_team = schedule(state, at)
    active = list(dict.fromkeys(schedule_by_team.values()))
    assignments = dict(cache.get("assignments", {}))
    by_game = {gid: [] for gid in active}
    for r in records:
        ids = assignments.setdefault(
            r["id"],
            list(
                dict.fromkeys(
                    schedule_by_team[c] for c in r["teams"] if c in schedule_by_team
                )
            ),
        )
        for gid in ids:
            if gid in by_game and utc(r["seen"]) < utc(state["starts"][gid]):
                by_game[gid].append(r)
    first = cache.get("first", {})
    next_first = {}
    games = []
    for gid, items in by_game.items():
        ctx = contexts.get(gid, {})
        for row in signals(gid, ctx, event["at"]):
            row["seen"] = first.get(row["id"], row["seen"])
            next_first[row["id"]] = row["seen"]
            items.append(row)
        games.append(matchup(gid, state["starts"][gid], items, ctx))
    pos = positions(state, contexts, cache.get("positions", {}), event)
    archive = dict(
        records=records,
        checks=checks,
        assignments={r["id"]: assignments[r["id"]] for r in records},
        positions=pos,
        first=next_first,
    )
    meta = dict(
        schema=1, head=state["head"], at=at.isoformat(), sequence=state["sequence"]
    )
    report = dict(**meta, games=games, checks=checks)
    brief = dict(
        **meta,
        positions=sorted(pos.values(), key=lambda p: (p["at"], p["id"])),
        games=[{k: g[k] for k in ("gid", "start", "counts", "topics")} for g in games],
    )
    return archive, report, brief
