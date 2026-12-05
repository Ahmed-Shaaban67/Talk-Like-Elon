#!/usr/bin/env python3
"""Collect Elon Musk interview transcripts (M1 — Talk Like Elon).

Source: English category of https://elon-musk-interviews.com
        (redirects to https://elonmuskinterviews.wordpress.com).

Outputs (format: docs/DATA_CONTRACT.md):
    data/raw/<interview_id>.json   one structured transcript per post (git-ignored)
    data/sources.json              manifest of every post found (committed, no transcript text)
    data/raw/_html/                cached page HTML, so re-parsing never re-downloads (git-ignored)
    data/raw/collect.log           run log (git-ignored)

Usage (from the repository root):
    python scripts/collect_interviews.py              # full collection
    python scripts/collect_interviews.py --sample     # the 3-interview early sample for M2
    python scripts/collect_interviews.py --only emi_20210216_1-on-1-with-sandy-munro-english
    python scripts/collect_interviews.py --offline    # re-parse cached HTML only, no network

Exit codes: 0 ok · 1 some posts failed or the category listing was incomplete ·
            2 stopped (robots.txt unreadable or category not listable).

The script never edits the spoken text: it only splits it into speaker turns and
normalizes whitespace (see DATA_CONTRACT.md §3).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
SITE = "https://elonmuskinterviews.wordpress.com"
SOURCE_WEBSITE = "elonmuskinterviews.wordpress.com"
CATEGORY_URL = f"{SITE}/category/english/"
USER_AGENT = (
    "TalkLikeElon-M1-collector/1.0 (university course project, Alexandria University; "
    "+https://github.com/Ahmed-Shaaban67/Talk-Like-Elon)"
)
REQUEST_DELAY_S = 2.0          # pause before every request (robots.txt sets no crawl-delay; we choose to be polite)
TIMEOUT_S = 30
RETRY_WAITS_S = (5, 15, 45)    # waits before retry 1, 2, 3 for temporary errors (429, 5xx, network)
MAX_CATEGORY_PAGES = 50        # safety stop for pagination
SUPERSEDED_MIN_OVERLAP = 0.90  # warn if a "part" is less contained than this in its all-in-one post

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
HTML_CACHE_DIR = RAW_DIR / "_html"
MANIFEST_PATH = ROOT / "data" / "sources.json"
LOG_PATH = RAW_DIR / "collect.log"

# A post URL looks like https://<site>/YYYY/MM/DD/<slug>/  — everything else (pages, categories) is ignored.
POST_URL_RE = re.compile(r"^/(\d{4})/(\d{2})/(\d{2})/([^/]+)/?$")
ID_RE = re.compile(r"^emi_(\d{4})(\d{2})(\d{2})_(.+)$")

# Every label variant for Elon seen on the 57 English posts (2026-12-02 scan of all 100 distinct labels).
# "eon musk" is a typo on the site (1 turn); "(voice-over)" = Elon narrating (Starship 2019, 3 turns).
ELON_ALIASES = {"elon musk", "elon", "eon musk", "elon musk (voice-over)"}
UNKNOWN_LABELS = {"unknown", "unknown speaker", "unidentified", "unidentified speaker", "?"}
# Several people in one label: "&", "+", "/", "," anywhere, or the word "and" (any case).
MULTI_SPEAKER_RE = re.compile(r"[&+/,]|\band\b", re.IGNORECASE)
MAX_LABEL_WORDS = 8

# The 3-interview early sample for M2: two-person interview, long multi-speaker
# podcast (all-in-one post), and one part of a multi-part conversation.
SAMPLE_IDS = [
    "emi_20210216_1-on-1-with-sandy-munro-english",
    "emi_20210421_the-joe-rogan-experience-1169-elon-musk-the-full-interview",
    "emi_20220118_lex-fridman-ai-podcast-iii-part-1",
]

# Multi-part conversations, reviewed by hand on 2026-12-02 from the 57 English posts.
# interview_id -> (group_id, part). Posts not listed form their own group.
_G = {
    "grp_rogan-1169": [
        "emi_20210125_the-joe-rogan-experience-1169-elon-musk-i-english",
        "emi_20210128_the-joe-rogan-experience-1169-elon-musk-ii-english",
        "emi_20210203_the-joe-rogan-experience-1169-elon-musk-iii-english",
        "emi_20210209_the-joe-rogan-experience-1169-elon-musk-iv-english",
        "emi_20210224_the-joe-rogan-experience-1169-elon-musk-v-english",
        "emi_20210421_the-joe-rogan-experience-1169-elon-musk-the-full-interview",
    ],
    "grp_rogan-1470": [
        "emi_20210302_the-joe-rogan-experience-1470-elon-musk-i-english",
        "emi_20210317_the-joe-rogan-experience-1470-elon-musk-ii-english",
        "emi_20210330_the-joe-rogan-experience-1470-elon-musk-iii-english",
        "emi_20210401_the-joe-rogan-experience-1470-elon-musk-iv-english",
        "emi_20210410_the-joe-rogan-experience-1470-elon-musk-the-full-interview",
    ],
    "grp_battery-day-2020": [
        "emi_20210404_2020-annual-shareholder-meeting-and-battery-day-i-shareholder-presentation-english",
        "emi_20210408_2020-annual-shareholder-meeting-and-battery-day-ii-battery-day-presentation-1-2-english",
        "emi_20210413_2020-annual-shareholder-meeting-and-battery-day-iii-battery-day-presentation-2-2",
        "emi_20210419_2020-annual-shareholder-meeting-and-battery-day-iv-questions-and-answers",
        "emi_20210424_2020-annual-shareholder-meeting-and-battery-day-all-in-one-version-english",
    ],
    "grp_khan-academy-2013": [
        "emi_20210423_entrepreneurship-on-khan-academy-interview-by-sal-khan-with-elon-musk",
        "emi_20210428_khan-academys-entrepreneurship-interview-with-elon-musk-part-2-2013-english",
        "emi_20210429_khan-academys-interview-with-elon-musk-in-2013-all-in-one-version-english",
    ],
    "grp_lex-fridman-iii": [
        "emi_20220118_lex-fridman-ai-podcast-iii-part-1",
        "emi_20220123_lex-fridman-podcast-iii-part-2",
        "emi_20220129_lex-fridman-ai-podcast-iii-part-3",
        "emi_20220216_lex-fridmans-ai-podcast-iii-part-4",
        "emi_20220419_lex-fridman-podcast-iii-part-5",
    ],
    "grp_third-row-tesla": [
        "emi_20210607_third-row-tesla-podcast-elon-musks-story-part-i-english",
        "emi_20210629_third-row-tesla-podcast-elon-musks-story-part-ii-english",
        "emi_20210814_third-row-tesla-podcast-elon-musks-story-part-3",
    ],
    "grp_tesla-ai-day-2021": [
        "emi_20210831_tesla-ai-day-the-presentation-i",
        "emi_20210929_tesla-ai-day-the-presentation-ii",
        "emi_20211119_tesla-ai-day-the-tesla-bot",
    ],
    "grp_ted-2022": [
        "emi_20220623_ted-interview-2022-at-giga-texas-part-1",
        "emi_20221001_ted-interview-2022-part-2",
    ],
    "grp_ron-baron-2022": [
        "emi_20230113_ron-baron",
        "emi_20230119_ron-baron-ii",
    ],
    "grp_codecon-2021": [
        "emi_20211007_codecon-2021-english",
        "emi_20211104_codecon-2021-ii-english",
    ],
    "grp_neuralink-2020": [
        "emi_20210507_neuralink-demo-event-2020-i-the-presentation",
        "emi_20210527_neuralink-demo-event-2020-ii-questions-and-answers",
    ],
    "grp_axel-springer-2020": [
        "emi_20201211_axel-springer-award-2020",
        "emi_20210308_axel-springer-award-2020-pioneers-talk-english",
    ],
}
# All-in-one posts: their parts get part=None for the all-in-one itself.
_ALL_IN_ONE = {
    "grp_rogan-1169": "emi_20210421_the-joe-rogan-experience-1169-elon-musk-the-full-interview",
    "grp_rogan-1470": "emi_20210410_the-joe-rogan-experience-1470-elon-musk-the-full-interview",
    "grp_battery-day-2020": "emi_20210424_2020-annual-shareholder-meeting-and-battery-day-all-in-one-version-english",
    "grp_khan-academy-2013": "emi_20210429_khan-academys-interview-with-elon-musk-in-2013-all-in-one-version-english",
}
GROUPS: dict[str, tuple[str, int | None]] = {}
SUPERSEDED: dict[str, str] = {}
for _gid, _members in _G.items():
    _full = _ALL_IN_ONE.get(_gid)
    _n = 0
    for _iid in _members:
        if _iid == _full:
            GROUPS[_iid] = (_gid, None)
        else:
            _n += 1
            GROUPS[_iid] = (_gid, _n)
            if _full:
                SUPERSEDED[_iid] = _full

log = logging.getLogger("collect")


# --------------------------------------------------------------------------- #
# Identifiers
# --------------------------------------------------------------------------- #
def normalize_post_url(url: str) -> str | None:
    """Return the canonical post URL (WordPress domain, https, trailing slash) or None if not a post."""
    p = urlparse(url.strip())
    if p.netloc not in (SOURCE_WEBSITE, "elon-musk-interviews.com", "www.elon-musk-interviews.com"):
        return None
    m = POST_URL_RE.match(p.path)
    if not m:
        return None
    y, mo, d, slug = m.groups()
    return f"{SITE}/{y}/{mo}/{d}/{slug.lower()}/"


def interview_id_from_url(url: str) -> str:
    """emi_<YYYYMMDD>_<slug> — derived from the URL only, so it is identical on every run."""
    norm = normalize_post_url(url)
    if norm is None:
        raise ValueError(f"not a post URL: {url}")
    y, mo, d, slug = POST_URL_RE.match(urlparse(norm).path).groups()
    return f"emi_{y}{mo}{d}_{slug}"


def url_from_interview_id(interview_id: str) -> str:
    """Inverse of interview_id_from_url (used by --only)."""
    m = ID_RE.match(interview_id)
    if not m:
        raise ValueError(f"bad interview_id: {interview_id}")
    y, mo, d, slug = m.groups()
    return f"{SITE}/{y}/{mo}/{d}/{slug}/"


def group_of(interview_id: str) -> tuple[str, int | None]:
    return GROUPS.get(interview_id, (interview_id, None))


# --------------------------------------------------------------------------- #
# Text extraction (DATA_CONTRACT.md §3, rules 1–3)
# --------------------------------------------------------------------------- #
def node_text(node) -> str:
    """Text of a node like the browser's textContent, except <br> -> '\\n' and source newlines -> ' '."""
    if isinstance(node, Comment):
        return ""
    if isinstance(node, NavigableString):
        return str(node).replace("\r", " ").replace("\n", " ")
    if isinstance(node, Tag):
        if node.name == "br":
            return "\n"
        if node.name in ("script", "style"):
            return ""
        return "".join(node_text(c) for c in node.children)
    return ""


def normalize_ws(text: str) -> str:
    """Only whitespace changes: NBSP -> space, collapse spaces/tabs, strip each line and the whole text."""
    text = text.replace(" ", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip(" ") for line in text.split("\n")]
    return "\n".join(lines).strip(" \n")


def _is_blank_string(node) -> bool:
    return isinstance(node, NavigableString) and not isinstance(node, Comment) and not normalize_ws(str(node))


def split_label(p: Tag) -> tuple[str | None, str]:
    """Return (speaker label or None, paragraph text without the label).

    Handles: <strong>Name:</strong> text | <strong>Name</strong>: text |
             <strong>Jo</strong>&nbsp;<strong>Rogan</strong><strong>:&nbsp;</strong> text
    """
    nodes = [n for n in p.children if not isinstance(n, Comment)]
    i = 0
    while i < len(nodes) and _is_blank_string(nodes[i]):   # skip leading whitespace
        i += 1
    lead, j, saw_bold = [], i, False
    while j < len(nodes):                                  # collect the run of leading bold tags
        n = nodes[j]
        if isinstance(n, Tag) and n.name in ("strong", "b"):
            lead.append(node_text(n)); saw_bold = True; j += 1
        elif _is_blank_string(n):
            lead.append(" "); j += 1
        else:
            break
    full_text = normalize_ws(node_text(p))
    if not saw_bold:
        return None, full_text
    lead_text = "".join(lead)
    if ":" in lead_text:                                   # colon inside the bold run
        label, prefix = lead_text.split(":", 1)
        rest = nodes[j:]
    elif j < len(nodes) and isinstance(nodes[j], NavigableString) and str(nodes[j]).lstrip("  \t").startswith(":"):
        label = lead_text                                  # colon right after the bold run
        s = str(nodes[j])
        prefix = s[s.index(":") + 1:]
        rest = nodes[j + 1:]
    else:
        return None, full_text
    label = normalize_ws(label)
    if not label or len(label.split()) > MAX_LABEL_WORDS or re.search(r"[.?!]", label):
        return None, full_text                             # bold sentence, not a speaker label
    text = normalize_ws(prefix.replace("\n", " ") + "".join(node_text(n) for n in rest))
    return label, text


def classify_speaker(label: str) -> tuple[str, str]:
    """speaker_raw -> (speaker, role)."""
    low = label.lower()
    if low in ELON_ALIASES:
        return "Elon Musk", "elon"
    if low in UNKNOWN_LABELS or MULTI_SPEAKER_RE.search(label):
        return label, "unknown"
    return label, "other"


def content_hash(transcript: list[dict]) -> str:
    payload = json.dumps([[t["speaker_raw"], t["text"]] for t in transcript], ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


# Containers inside div.entry-content whose paragraphs are not speech.
EXCLUDED_TAGS = {"figure", "figcaption", "blockquote", "nav", "aside", "form", "script", "style", "noscript"}
EXCLUDED_CLASSES = {"sharedaddy", "jp-relatedposts", "wp-block-embed"}


def _excluded_ancestor(el: Tag, content: Tag) -> bool:
    """True if el sits inside a non-speech container (figure, pull quote, share buttons, ads...)."""
    for anc in el.parents:
        if anc is content:
            return False
        if anc.name in EXCLUDED_TAGS or EXCLUDED_CLASSES & set(anc.get("class") or []):
            return True
        if (anc.get("id") or "").startswith(("atatags", "jp-")):
            return True
    return False


def parse_post(html: str) -> dict:
    """Parse one post page. Returns title, published time, canonical, preamble, transcript, counts."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one("div.entry-content")
    title_el = soup.select_one("h1.entry-title")
    time_el = soup.select_one("time.entry-date.published")
    canon_el = soup.select_one('link[rel="canonical"]')
    result = {
        "title": normalize_ws(title_el.get_text()) if title_el else None,
        "published_time": time_el.get("datetime") if time_el else None,
        "canonical": canon_el.get("href") if canon_el else None,
        "has_content": content is not None,
        "preamble": [], "transcript": [], "n_paragraphs": 0, "n_blockquotes_excluded": 0,
    }
    if content is None:
        return result
    result["n_blockquotes_excluded"] = sum(
        1 for q in content.find_all("blockquote") if not _excluded_ancestor(q, content))
    paragraphs = [p for p in content.find_all("p") if not _excluded_ancestor(p, content)]
    # Only accept unformatted labels that also occur as a bold label on this page.
    # Arbitrary colon-prefixed prose must not become a new speaker.
    known_labels = {label for p in paragraphs for label, _ in [split_label(p)] if label}
    current = None
    for p in paragraphs:                                    # any depth, document order
        label, text = split_label(p)
        if label is None and ":" in text:
            candidate, remainder = text.split(":", 1)
            candidate = normalize_ws(candidate)
            if candidate in known_labels:
                label, text = candidate, normalize_ws(remainder)
        if label is None and not text:
            continue                                       # empty paragraph
        if label is not None:
            speaker, role = classify_speaker(label)
            current = {"turn": len(result["transcript"]), "speaker_raw": label,
                       "speaker": speaker, "role": role, "paragraphs": [text] if text else []}
            result["transcript"].append(current)
            result["n_paragraphs"] += 1
        elif current is None:
            result["preamble"].append(text)                 # before the first speaker label
        else:
            current["paragraphs"].append(text)              # continuation of the same turn
            result["n_paragraphs"] += 1
    for t in result["transcript"]:
        t["text"] = "\n\n".join(t.pop("paragraphs"))
    return result


# --------------------------------------------------------------------------- #
# Polite HTTP
# --------------------------------------------------------------------------- #
class Fetcher:
    def __init__(self, delay: float, offline: bool):
        self.delay, self.offline = delay, offline
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.robots = None
        self._last = 0.0

    def check_robots(self) -> str | None:
        """Load robots.txt. Returns an error message if it cannot be read.

        Conservative policy: we only collect when robots.txt was read successfully (HTTP 200).
        Any other answer or a network failure stops the run instead of assuming "allowed".
        """
        url = f"{SITE}/robots.txt"
        try:
            resp = self._get(url)
        except RuntimeError as exc:
            return f"robots.txt could not be fetched ({exc})"
        if resp.status_code != 200:
            return f"robots.txt returned HTTP {resp.status_code}"
        rp = robotparser.RobotFileParser()
        rp.set_url(url)
        rp.parse(resp.text.splitlines())
        self.robots = rp
        return None

    def allowed(self, url: str) -> bool:
        return self.robots is None or self.robots.can_fetch(USER_AGENT, url)

    def _get(self, url: str):
        for attempt in range(len(RETRY_WAITS_S) + 1):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                resp = self.session.get(url, timeout=TIMEOUT_S)
            except requests.RequestException as exc:
                err = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code < 500 and resp.status_code != 429:
                    return resp
                err = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After", "")
                if retry_after.isdigit() and attempt < len(RETRY_WAITS_S):
                    time.sleep(min(int(retry_after), 300))
            if attempt < len(RETRY_WAITS_S):
                log.warning("temporary error for %s (%s); retrying in %ss", url, err, RETRY_WAITS_S[attempt])
                time.sleep(RETRY_WAITS_S[attempt])
            else:
                raise RuntimeError(err)
        raise AssertionError("unreachable")

    def fetch_html(self, url: str, cache_name: str | None = None) -> str:
        """Return page HTML, using/refreshing the cache. Raises RuntimeError on failure."""
        cache = HTML_CACHE_DIR / f"{cache_name}.html" if cache_name else None
        if self.offline:
            if cache and cache.exists():
                return cache.read_text(encoding="utf-8")
            raise RuntimeError("offline mode and no cached HTML")
        if not self.allowed(url):
            raise RuntimeError("disallowed by robots.txt")
        resp = self._get(url)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}")
        resp.encoding = resp.encoding or "utf-8"
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(resp.text, encoding="utf-8")
        return resp.text


def enumerate_posts(fetcher: Fetcher) -> tuple[list[str], bool]:
    """Walk the English category pages (following 'older posts').

    Returns (unique post URLs, complete). complete is False if we stopped at
    MAX_CATEGORY_PAGES or hit a page twice while another 'older posts' link existed.
    """
    urls, page_url, pages, visited = [], CATEGORY_URL, 0, set()
    while page_url and pages < MAX_CATEGORY_PAGES and page_url not in visited:
        visited.add(page_url)
        html = fetcher.fetch_html(page_url, cache_name=f"_category_{pages + 1}")
        soup = BeautifulSoup(html, "html.parser")
        found = [normalize_post_url(a.get("href", "")) for a in soup.select("article .entry-title a")]
        found = [u for u in found if u]
        log.info("category page %d: %d posts", pages + 1, len(found))
        urls.extend(u for u in found if u not in urls)
        nxt = soup.select_one(".nav-previous a")
        page_url = nxt.get("href") if nxt else None
        pages += 1
    if page_url:
        log.warning("stopped after %d category pages (MAX_CATEGORY_PAGES=%d or a repeated page) but an "
                    "'older posts' link still exists: %s — the list may be INCOMPLETE",
                    pages, MAX_CATEGORY_PAGES, page_url)
        return urls, False
    return urls, True


# --------------------------------------------------------------------------- #
# Records
# --------------------------------------------------------------------------- #
def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_record(url: str, fetcher: Fetcher) -> tuple[dict, dict | None]:
    """Fetch + parse one post. Returns (manifest_entry, raw_document or None)."""
    iid = interview_id_from_url(url)
    gid, part = group_of(iid)
    y, mo, d = ID_RE.match(iid).groups()[:3]
    entry = {
        "interview_id": iid, "group_id": gid, "part": part,
        "superseded_by": SUPERSEDED.get(iid), "superseded_overlap": None,
        "title": None, "published_date": f"{y}-{mo}-{d}",
        "source_url": url, "source_website": SOURCE_WEBSITE, "language": "en",
        "speakers": [], "n_turns": 0, "n_elon_turns": 0, "n_paragraphs": 0, "n_blockquotes_excluded": 0,
        "content_hash": None, "status": "failed", "error": None, "duplicate_of": None,
        "retrieved_at": now_utc(), "raw_path": None,
    }
    try:
        html = fetcher.fetch_html(url, cache_name=iid)
    except RuntimeError as exc:
        entry["error"] = str(exc)
        log.error("FAILED %s: %s", iid, exc)
        return entry, None
    parsed = parse_post(html)
    entry["title"] = parsed["title"]
    if parsed["canonical"] and normalize_post_url(parsed["canonical"]) != url:
        log.warning("%s: canonical URL differs: %s", iid, parsed["canonical"])
    if parsed["published_time"] and parsed["published_time"][:10] != entry["published_date"]:
        log.warning("%s: page date %s differs from URL date", iid, parsed["published_time"])
    if not parsed["has_content"]:
        entry["error"] = "no div.entry-content on page"
        log.error("FAILED %s: %s", iid, entry["error"])
        return entry, None
    transcript = parsed["transcript"]
    entry["n_blockquotes_excluded"] = parsed["n_blockquotes_excluded"]
    if not transcript:
        entry.update(status="no_transcript", error="no speaker-labelled paragraphs found")
        log.warning("NO TRANSCRIPT %s", iid)
        return entry, None
    speakers: dict[str, dict] = {}
    for t in transcript:
        s = speakers.setdefault(t["speaker"], {"speaker": t["speaker"], "role": t["role"], "raw_labels": []})
        if t["speaker_raw"] not in s["raw_labels"]:
            s["raw_labels"].append(t["speaker_raw"])
        if t["role"] != s["role"]:
            s["role"] = "unknown"
    entry.update(
        status="ok", speakers=sorted(speakers), n_turns=len(transcript),
        n_elon_turns=sum(t["role"] == "elon" for t in transcript),
        n_paragraphs=parsed["n_paragraphs"], content_hash=content_hash(transcript),
        raw_path=f"data/raw/{iid}.json",
    )
    raw = {
        "interview_id": iid, "group_id": gid, "part": part, "title": parsed["title"],
        "published_date": entry["published_date"], "source_url": url,
        "source_website": SOURCE_WEBSITE, "language": "en", "retrieved_at": entry["retrieved_at"],
        "content_hash": entry["content_hash"],
        "speakers": [speakers[k] for k in sorted(speakers)],
        "preamble": parsed["preamble"], "transcript": transcript,
    }
    log.info("ok %s: %d turns (%d Elon), %d paragraphs", iid, entry["n_turns"], entry["n_elon_turns"], entry["n_paragraphs"])
    return entry, raw


def paragraph_overlap(part: dict, full: dict) -> float:
    """Share of the part's longer paragraphs that appear verbatim in the full post."""
    def paras(doc):
        return [p for t in doc["transcript"] for p in t["text"].split("\n\n") if len(p) > 40]
    a, b = paras(part), set(paras(full))
    return round(sum(p in b for p in a) / len(a), 3) if a else 0.0


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)                                       # atomic: never leaves a half-written file


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sel = ap.add_mutually_exclusive_group()
    sel.add_argument("--sample", action="store_true", help="collect only the 3-interview early sample")
    sel.add_argument("--only", nargs="+", metavar="INTERVIEW_ID", help="collect only these interview IDs")
    ap.add_argument("--offline", action="store_true", help="use cached HTML only; no network requests")
    ap.add_argument("--delay", type=float, default=REQUEST_DELAY_S, help="seconds between requests (min 1.0)")
    args = ap.parse_args(argv)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_PATH, encoding="utf-8")])
    fetcher = Fetcher(delay=max(args.delay, 1.0), offline=args.offline)

    subset = SAMPLE_IDS if args.sample else args.only
    if not args.offline:
        robots_error = fetcher.check_robots()
        if robots_error:
            log.error("%s — stopping without collecting anything (conservative robots policy)", robots_error)
            return 2
    complete = True
    if subset:
        urls = [url_from_interview_id(i) for i in subset]
    else:
        try:
            urls, complete = enumerate_posts(fetcher)
        except RuntimeError as exc:
            log.error("could not list the English category: %s", exc)
            return 2
        log.info("found %d English posts", len(urls))
        for iid in sorted(set(GROUPS) - {interview_id_from_url(u) for u in urls}):
            log.warning("GROUPS lists %s but it was not found in the category", iid)

    entries, raws = {}, {}
    for url in sorted(urls, key=interview_id_from_url):
        entry, raw = build_record(url, fetcher)
        entries[entry["interview_id"]] = entry
        if raw:
            raws[entry["interview_id"]] = raw

    # Manifest: a complete full run replaces it; a subset run (or an incomplete listing)
    # keeps the existing entries and only replaces the ones collected now.
    merged: dict[str, dict] = {}
    if (subset or not complete) and MANIFEST_PATH.exists():
        merged = {e["interview_id"]: e for e in json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))}
    merged.update(entries)

    # Exact duplicates over the WHOLE manifest (not only this run): same content hash ->
    # the first interview_id stays ok, later ones become "duplicate" (their raw file is removed below).
    seen: dict[str, str] = {}
    for iid in sorted(merged):
        e = merged[iid]
        if e["status"] != "ok":
            continue
        if e["content_hash"] in seen:
            e.update(status="duplicate", duplicate_of=seen[e["content_hash"]], raw_path=None)
            raws.pop(iid, None)
            log.warning("DUPLICATE %s == %s", iid, seen[e["content_hash"]])
        else:
            seen[e["content_hash"]] = iid

    # Superseded parts collected now: verify they really are contained in their all-in-one post
    # (the other post may come from this run or from an earlier run's raw file).
    def load_raw(iid: str) -> dict | None:
        if iid in raws:
            return raws[iid]
        e = merged.get(iid)
        path = RAW_DIR / f"{iid}.json"
        if e and e["status"] == "ok" and path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        return None

    for iid in sorted(entries):
        full = SUPERSEDED.get(iid)
        part_doc, full_doc = (load_raw(iid), load_raw(full)) if full else (None, None)
        if part_doc and full_doc:
            ov = paragraph_overlap(part_doc, full_doc)
            merged[iid]["superseded_overlap"] = ov
            (log.warning if ov < SUPERSEDED_MIN_OVERLAP else log.info)("superseded %s -> %s overlap %.3f", iid, full, ov)

    for iid, raw in raws.items():
        write_json(RAW_DIR / f"{iid}.json", raw)
    write_json(MANIFEST_PATH, [merged[k] for k in sorted(merged)])

    # Stale raw files: a raw file may only exist for an entry whose status is "ok" now.
    for path in sorted(RAW_DIR.glob("emi_*.json")):
        e = merged.get(path.stem)
        if e is None or e["status"] != "ok":
            path.unlink()
            log.warning("removed stale raw file %s (status now: %s)", path.name, e["status"] if e else "not in manifest")

    counts: dict[str, int] = {}
    for iid in entries:
        st = merged[iid]["status"]
        counts[st] = counts.get(st, 0) + 1
    log.info("done: %s | manifest entries: %d | raw files written: %d", counts, len(merged), len(raws))
    if not complete:
        log.warning("the category listing was INCOMPLETE — see the MAX_CATEGORY_PAGES warning above")
    return 0 if counts.get("failed", 0) == 0 and complete else 1


if __name__ == "__main__":
    sys.exit(main())

