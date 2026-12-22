"""Strict, headline-only NFL news ingestion. No social feed or unrestricted URL input."""

import hashlib
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from .catalog import CLUBS, FEEDS, site

TOPICS = {
    "injury": r"injur\w*|hamstring|concussion|ankle|knee|questionable|doubtful|ruled out|inactive\w*|practice report|surgery|injured reserve|ACL|limited practice|miss(?:es|ed)? practice",
    "roster": r"sign(?:s|ed|ing)?|waiv\w+|release[ds]?|roster|trade[sd]?|activated?|activates|elevat\w+|practice squad|reserve list|transactions?|suspend\w*",
    "role": r"start(?:er|ers|ing|s)?|reps|role|snaps?|depth chart|workload|targets?|touches|carries|rotation|play caller|benched|QB1|RB1|WR1",
    "tactics": r"film|blitz\w*|coverage|formation\w*|pressure|scheme\w*|protection|matchups?|game plan|play action|play calling|pass rush|zone defense|man defense|route\w*|run game|offensive line",
    "quote": r"press conference|presser|media availability|told reporters|says?|said|speaks?|quotes?|transcript|addresses the media|locker room|interview",
}
OPINION = r"\b(opinion|analysis|film study|predictions?|picks?|what if|keys to|preview|should|grades?|takeaways?|mailbag|rankings?|why|breakdown|scouting report)\b|\?"
TENTATIVE = r"\b(report(?:edly|s)?|sources?|could|may|might|likely|expected|probable|unlikely|rumou?rs?|hopes?|plans?|set to|potential|appears?|projected|possibly|suggests?)\b"
OFFICIAL = r"\b(ruled out|inactives|injury report|transactions?|signs?|signed|waived?|waives|released?|releases|activates?|activated|placed|elevates?|announce[sd]?|roster moves|press conference|transcript|media availability)\b"
EXCLUDE = r"\b(big screen|movie|documentary|biopic|box office|feature film|fantasy|mock draft|NCAA|college football|MLS|NBA|NHL|MLB|WNBA|betting|sportsbook|casino|odds|ticket sale|giveaway|sweepstakes|promo code|sponsored)\b"


def utc(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timezone required")
    return dt.astimezone(UTC)


def iso_date(value):
    try:
        return utc(value)
    except ValueError:
        dt = parsedate_to_datetime(value)
        if not dt.tzinfo:
            raise ValueError("undated")
        return dt.astimezone(UTC)


def clean(value):
    value = re.sub(r"<[^>]{0,800}>", " ", html.unescape(value))
    return " ".join("".join(c for c in value if c.isprintable() or c.isspace()).split())


def identifier(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[
        :32
    ]


def canonical(origin, href):
    if (
        not isinstance(href, str)
        or not href
        or len(href) > 800
        or re.search(r"[\s\\<>\x00-\x1f]", href)
    ):
        raise ValueError("URL")
    u = urlsplit(urljoin(origin, href))
    if (
        u.scheme != "https"
        or u.netloc != urlsplit(origin).netloc
        or not u.path.startswith("/")
        or u.path.startswith("//")
    ):
        raise ValueError("foreign URL")
    if re.search(r"(?i)%(?:25|2e|2f|5c|0a|0d)|(?:^|/)\.\.(?:/|$)", u.path):
        raise ValueError("path")
    return "https://" + u.netloc + u.path.rstrip("/")


def classify(title, official):
    if re.search(EXCLUDE, title, re.I):
        return None
    tags = [
        k for k, p in TOPICS.items() if re.search(r"\b(?:" + p + r")\b", title, re.I)
    ]
    if not tags:
        return None
    if re.search(OPINION, title, re.I):
        level = "opinion"
    elif re.search(
        TENTATIVE, re.sub(r"\binjury report\b", "", title, flags=re.I), re.I
    ):
        level = "probable"
    elif official and re.search(OFFICIAL, title, re.I):
        level = "confirmed"
    elif "tactics" in tags and not set(tags) & {"quote", "roster", "injury"}:
        level = "opinion"
    else:
        level = "probable"
    return level, tags


def item(origin, title, link, published, seen, club=None, author=""):
    """Only indexed, dated metadata. A press appearance does not validate its claims."""
    try:
        title = clean(title)
        if not title or len(title) > 350:
            return
        when = iso_date(published.strip())
        if not timedelta(0) <= seen - when <= timedelta(days=7):
            return
        url = canonical(origin, link)
        if club:
            if origin != site(club) or not re.match(
                r"^/(news|video)/[^/]", urlsplit(url).path
            ):
                return
            teams = [club]
            source = CLUBS[club][0]
        else:
            source = next(k for k, v in FEEDS.items() if v == origin)
            if not urlsplit(url).path.startswith("/nfl/"):
                return
            teams = [
                k
                for k, (nick, *_) in CLUBS.items()
                if re.search(r"\b" + nick + r"\b", title, re.I)
            ]
            if not 1 <= len(teams) <= 2:
                return
        result = classify(title, bool(club))
        if not result:
            return
        level, tags = result
        return dict(
            id=identifier(url, title),
            title=title,
            source=source,
            author=clean(author)[:85],
            url=url,
            teams=teams,
            level=level,
            tags=tags,
            published=when.isoformat(),
            seen=seen.isoformat(),
            kind="editorial",
        )
    except (
        ValueError,
        TypeError,
        AttributeError,
        OverflowError,
        StopIteration,
        IndexError,
    ):
        return


def feed(raw, origin, seen, club=None):
    if (
        len(raw) > 1500000
        or b"\x00" in raw
        or re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I)
    ):
        raise ValueError("unsafe XML")
    root = ET.fromstring(raw)
    if root.tag.split("}")[-1] not in ("rss", "feed", "RDF"):
        raise ValueError("not a feed")
    result = []
    for row in root.iter():
        if row.tag.split("}")[-1] not in ("entry", "item"):
            continue
        fields = {e.tag.split("}")[-1]: e for e in row}

        def field(*keys):
            return next(
                ("".join(fields[k].itertext()) for k in keys if k in fields), ""
            )

        url = next(
            (
                x.get("href")
                for x in row
                if x.tag.split("}")[-1] == "link"
                and x.get("rel", "alternate") == "alternate"
                and x.get("href")
            ),
            field("link").strip(),
        )
        story = item(
            origin,
            field("title"),
            url,
            field("pubDate", "published", "date"),
            seen,
            club,
            field("creator", "author"),
        )
        if story:
            result.append(story)
        if len(result) >= 80:
            break
    return result


class Metadata(HTMLParser):
    """Read publisher metadata and article links, never page bodies."""

    def __init__(self):
        super().__init__()
        self.tags = {}
        self.links = []
        self.feeds = []
        self.ld = None
        self.entries = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.tags[a.get("property") or a.get("name")] = a.get("content") or ""
        if (
            tag == "link"
            and a.get("rel") == "alternate"
            and a.get("type") in ("application/rss+xml", "application/atom+xml")
            and a.get("href")
        ):
            self.feeds.append(a["href"])
        if tag == "a" and a.get("href"):
            self.links.append(a["href"])
        if tag == "script" and a.get("type") == "application/ld+json":
            self.ld = []

    def handle_data(self, data):
        if self.ld is not None:
            self.ld.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.ld is not None:
            try:
                self.scan(json.loads("".join(self.ld)))
            except (ValueError, TypeError, RecursionError):
                pass
            self.ld = None

    def scan(self, obj):
        if isinstance(obj, list):
            for value in obj:
                self.scan(value)
        elif isinstance(obj, dict):
            if obj.get("@type") in (
                "NewsArticle",
                "Article",
                "ReportageNewsArticle",
                "VideoObject",
                "SportsNewsArticle",
                "BlogPosting",
            ):
                self.entries.append(obj)
            for k in ("@graph", "itemListElement", "item", "mainEntity"):
                if k in obj:
                    self.scan(obj[k])

    def stories(self, origin, path, seen, club):
        rows = []
        for data in self.entries:
            author = data.get("author", {})
            author = author.get("name", "") if isinstance(author, dict) else ""
            rows.append(
                item(
                    origin,
                    data.get("headline") or data.get("name"),
                    data.get("url") or path,
                    data.get("datePublished") or data.get("uploadDate"),
                    seen,
                    club,
                    author,
                )
            )
        rows.append(
            item(
                origin,
                self.tags.get("og:title"),
                self.tags.get("og:url") or path,
                self.tags.get("article:published_time"),
                seen,
                club,
            )
        )
        return [r for r in rows if r]


def merge(previous, new, now):
    """Keep first detection per revision. Only show the latest revision of a URL."""
    history = {
        r["id"]: r
        for r in previous
        if timedelta(0) <= now - utc(r["published"] or r["seen"]) <= timedelta(days=7)
        and not (r["kind"] == "editorial" and re.search(EXCLUDE, r["title"], re.I))
    }
    for r in new:
        if r and utc(r["seen"]) <= now:
            history.setdefault(r["id"], r)
    return sorted(history.values(), key=lambda x: (x["seen"], x["id"]), reverse=True)[
        :1600
    ]


def grouped(records):
    # Syndication is not independent confirmation. Keep links to all distinct publishers.
    seen = set()
    groups = {}
    for r in sorted(
        records, key=lambda x: (x["seen"], x["published"] or ""), reverse=True
    ):
        if r["kind"] == "editorial":
            if r["url"] in seen:
                continue
            seen.add(r["url"])
        title = re.sub(
            r"[^a-z0-9]+", " ", unicodedata.normalize("NFKD", r["title"]).lower()
        ).strip()
        key = (tuple(r["teams"]), title) if len(title) > 22 else r["id"]
        if key in groups:
            groups[key]["also"].append(
                dict(
                    source=r["source"],
                    url=r["url"],
                    published=r["published"],
                    seen=r["seen"],
                )
            )
        else:
            groups[key] = dict(r, also=[])
    return list(groups.values())
