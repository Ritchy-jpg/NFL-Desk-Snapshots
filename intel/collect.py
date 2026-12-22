"""Public NFL publishers only. No cookie, credentials, proxy service or X request."""

import csv
import gzip
import io
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from .catalog import CLUBS, DEPTH, FEEDS, site
from .news import Metadata, canonical, feed, identifier, utc

AGENT = "AstraNFL/3.1 (+https://github.com/Ritchy-jpg/NFL-Desk-Snapshots)"
HOSTS = {urlsplit(url).netloc for url in [*FEEDS.values(), *(site(t) for t in CLUBS)]}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def now():
    return datetime.now(UTC)


def read(url):
    u = urlsplit(url)
    if u.scheme != "https" or u.netloc not in HOSTS or u.query or u.fragment:
        raise ValueError("unapproved endpoint")
    req = Request(url, headers={"User-Agent": AGENT})
    with build_opener(NoRedirect()).open(req, timeout=4) as res:
        # A successful 204 has no representation. Only an empty robots file
        # can be meaningful without a body. Never treat it as a valid feed.
        if res.status == 204 and u.path == "/robots.txt":
            return b""
        if res.status != 200:
            raise HTTPError(url, res.status, "unavailable", None, None)
        raw = res.read(1500001)
    if len(raw) > 1500000:
        raise ValueError("too large")
    return raw


def permissions(base, load):
    policy = RobotFileParser()
    try:
        body = load(base + "/robots.txt").decode("utf-8-sig")
    except HTTPError as exc:
        if exc.code != 404:
            raise
        body = ""
    if "<html" in body.lower():
        raise ValueError("robots unavailable")
    policy.parse(body.splitlines())
    if policy.crawl_delay("AstraNFL") or policy.request_rate("AstraNFL"):
        raise PermissionError("throttled")

    def permitted(url):
        if not url.startswith(base + "/") or not policy.can_fetch("AstraNFL", url):
            raise PermissionError("restricted")
        return load(url)

    return permitted


def parse_page(raw):
    page = Metadata()
    page.feed(raw.decode("utf-8-sig"))
    page.close()
    return page


def club_section(club, section, get, clock):
    """Use only advertised feeds and directly linked public article metadata."""
    origin = site(club)
    path = origin + "/" + section + "/"
    page = parse_page(get(path))
    items = page.stories(origin, path, clock(), club)
    candidates = []
    for href in page.feeds:
        try:
            url = canonical(origin, href)
        except ValueError:
            continue
        if urlsplit(href).query:
            continue
        if urlsplit(url).path.startswith(("/feed", "/rss", "/atom")):
            candidates.append(url)
    if candidates:
        items += feed(get(candidates[0]), origin, clock(), club)
    if not items:
        for href in page.links:
            try:
                link = canonical(origin, href)
            except ValueError:
                continue
            if not re.fullmatch(
                "/" + section + r"/[A-Za-z0-9_-]{6,}", urlsplit(link).path
            ):
                continue
            if section == "video" and not re.search(
                "press-|conference|media-|speaks|interview|presser|locker-room",
                link,
                re.I,
            ):
                continue
            article = parse_page(get(link))
            items += article.stories(origin, link, clock(), club)
            break
    return items


def depth_changes(raw, seen):
    """Compare two consecutive published snapshots of the same team's depth chart."""
    current = defaultdict(dict)
    if len(raw) > 26000000:
        raise ValueError("size")
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:
        with io.TextIOWrapper(z, encoding="utf-8-sig", newline="") as stream:
            for n, row in enumerate(csv.DictReader(stream)):
                if n > 1400000 or z.tell() > 125_000_000:
                    raise ValueError("depth size")
                if (
                    row["pos_abb"] not in ("QB", "RB", "WR", "TE", "FB")
                    or not row["gsis_id"]
                ):
                    continue
                team = row["team"]
                ts = utc(row["dt"])
                if team not in CLUBS or not timedelta(0) <= seen - ts <= timedelta(
                    days=7
                ):
                    continue
                if not row["pos_rank"].isdigit():
                    continue
                key = (row["gsis_id"], row["pos_abb"])
                current[team, ts][key] = (int(row["pos_rank"]), row["player_name"])
    result = []
    for team in CLUBS:
        dates = sorted(t for c, t in current if c == team)
        if len(dates) < 2:
            continue
        before, latest = dates[-2:]
        for (pid, pos), (rank, name) in current[team, latest].items():
            old = current[team, before].get((pid, pos))
            if not old or old[0] == rank or min(old[0], rank) > 3:
                continue
            result.append(
                dict(
                    id=identifier("depth", team, pid, pos, latest.isoformat(), rank),
                    title=f"{name} · {pos} · rang {old[0]} → {rank} dans le tableau de profondeur",
                    teams=[team],
                    source="nflverse · depth charts",
                    url=DEPTH,
                    level="confirmed",
                    tags=["role"],
                    kind="depth",
                    published=latest.isoformat(),
                    seen=seen.isoformat(),
                    pid=pid,
                    comparison=before.isoformat(),
                )
            )
    return result


def gather(teams, cache, load=read, clock=now, depth_load=None):
    """Throttle per publisher. Missing feeds cannot block other publishers."""
    at = clock()
    states = dict(cache.get("checks", {}))

    def due(key, hours):
        old = states.get(key)
        if not old:
            return True
        wait = hours if old["status"] == "ok" else max(hours, 12)
        return at - utc(old["at"]) >= timedelta(hours=wait)

    def task(key):
        found = []
        # Only the constant nflverse release URL uses GitHub's release redirect.
        try:
            if key == "depth":
                if depth_load is None:
                    from live.sources import fetch

                    raw = fetch(DEPTH)
                else:
                    raw = depth_load(DEPTH)
                found = depth_changes(raw, clock())
            elif key in FEEDS:
                url = FEEDS[key]
                getter = permissions("https://" + urlsplit(url).netloc, load)
                found = feed(getter(url), url, clock())
            else:
                get = permissions(site(key), load)
                for section in ("news", "video"):
                    found.extend(club_section(key, section, get, clock))
            status = "ok"
        except HTTPError as exc:
            status = f"HTTP {exc.code}"
        except PermissionError:
            status = "robots"
        except (OSError, TimeoutError):
            status = "offline"
        except ET.ParseError:
            status = "malformed XML"
        except UnicodeError:
            status = "invalid encoding"
        except ValueError as exc:
            reasons = {
                "too large",
                "unavailable",
                "robots unavailable",
                "not a feed",
                "unsafe XML",
                "unapproved endpoint",
            }
            status = str(exc) if str(exc) in reasons else "invalid data"
        except Exception:
            status = "invalid"
        return key, found, dict(at=clock().isoformat(), status=status, count=len(found))

    work = [key for key in FEEDS if due(key, 0.5)]
    if teams and due("depth", 6):
        work.append("depth")
    # Rotate through the 32 franchises, max four club sites per cycle.
    work.extend(
        sorted(
            [c for c in set(teams) if c in CLUBS and due(c, 4)],
            key=lambda c: (states.get(c, {}).get("at", ""), teams.index(c)),
        )[:4]
    )
    result = []
    with ThreadPoolExecutor(5) as pool:
        for key, found, info in pool.map(task, work):
            result.extend(found)
            states[key] = info
    return result, states
