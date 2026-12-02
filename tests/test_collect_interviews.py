"""Offline tests for scripts/collect_interviews.py (M1).

The HTML below is invented, but each snippet copies a structure seen on the real site
on 2026-12-02 (see docs/DATA_CONTRACT.md §3). No network access is needed.
Run from the repository root:  python -m pytest tests/test_collect_interviews.py -v
"""
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_interviews as c  # noqa: E402


def p(html: str):
    return BeautifulSoup(f'<p class="wp-block-paragraph">{html}</p>', "html.parser").p


def page(body: str) -> str:
    return f"""<html><head><link rel="canonical" href="https://elonmuskinterviews.wordpress.com/2021/02/16/demo-english/"></head>
<body><main><article class="post category-english">
<h1 class="entry-title">Demo&nbsp;Interview</h1>
<time class="entry-date published" datetime="2021-02-16T17:09:45+01:00">2021-02-16</time>
<div class="entry-content">{body}
<div id="atatags-1"><script>ads()</script></div><span id="wordads-inline-marker"></span>
<div class="sharedaddy">Share this: Twitter</div></div></article></main></body></html>"""


# ---------------- identifiers ----------------
def test_id_from_url_both_domains():
    a = c.interview_id_from_url("https://elonmuskinterviews.wordpress.com/2021/02/16/1-on-1-with-sandy-munro-english/")
    b = c.interview_id_from_url("https://elon-musk-interviews.com/2021/02/16/1-on-1-with-sandy-munro-english")
    assert a == b == "emi_20210216_1-on-1-with-sandy-munro-english"


def test_id_roundtrip():
    iid = "emi_20220118_lex-fridman-ai-podcast-iii-part-1"
    assert c.interview_id_from_url(c.url_from_interview_id(iid)) == iid


@pytest.mark.parametrize("url", [
    "https://elonmuskinterviews.wordpress.com/category/english/",
    "https://elonmuskinterviews.wordpress.com/category/english/page/2/",
    "https://elonmuskinterviews.wordpress.com/index/",
    "https://example.com/2021/02/16/x/",
])
def test_non_post_urls_rejected(url):
    assert c.normalize_post_url(url) is None


def test_groups_and_superseded_consistent():
    for part, full in c.SUPERSEDED.items():
        assert c.GROUPS[part][0] == c.GROUPS[full][0]      # same group
        assert c.GROUPS[full][1] is None                    # the all-in-one has no part number
    for gid, part in c.GROUPS.values():
        assert gid.startswith("grp_")


def test_single_post_is_its_own_group():
    assert c.group_of("emi_20210216_1-on-1-with-sandy-munro-english") == ("emi_20210216_1-on-1-with-sandy-munro-english", None)


# ---------------- speaker labels (real variants) ----------------
@pytest.mark.parametrize("html,label,text", [
    ("<strong>Elon Musk:</strong> Yes.", "Elon Musk", "Yes."),
    ("<strong>Elon Musk: </strong>Yes.", "Elon Musk", "Yes."),
    ("<strong>Elon Musk:&nbsp;</strong>Yes.", "Elon Musk", "Yes."),
    ("<strong>Joe</strong>&nbsp;<strong>Rogan</strong><strong>:&nbsp;</strong>When you think", "Joe Rogan", "When you think"),
    ("<strong>Peter</strong>: A question.", "Peter", "A question."),
    ("<strong>Paul :</strong> Hi.", "Paul", "Hi."),
    ("<b>Moderator:</b> Next.", "Moderator", "Next."),
    ("<strong><em>Elon Musk</em>:</strong> Sure.", "Elon Musk", "Sure."),
    ("<strong>Elon Musk:</strong> (00:05) Hey (laughs) …", "Elon Musk", "(00:05) Hey (laughs) …"),
])
def test_label_variants(html, label, text):
    assert c.split_label(p(html)) == (label, text)


@pytest.mark.parametrize("html", [
    "Just a continuation paragraph.",
    "It was <strong>huge</strong>: really big.",                  # bold not at the start
    "<strong>This is a very long bold sentence that is not a name at all</strong>: x",
    "<strong>Note.</strong> Not a label",
    "<strong>Important</strong> without colon",
])
def test_not_a_label(html):
    assert c.split_label(p(html))[0] is None


def test_br_becomes_newline_and_whitespace_normalized():
    label, text = c.split_label(p("<strong>Elon Musk:</strong>  one   two<br>three\n four five"))
    assert text == "one two\nthree four five"


def test_html_comment_ignored():
    assert c.split_label(p("<!-- x --><strong>Elon Musk:</strong> ok")) == ("Elon Musk", "ok")


@pytest.mark.parametrize("label,expected", [
    ("Elon Musk", ("Elon Musk", "elon")),
    ("Elon", ("Elon Musk", "elon")),
    ("Eon Musk", ("Elon Musk", "elon")),                          # real typo on the site
    ("Elon Musk (voice-over)", ("Elon Musk", "elon")),
    ("Jaime", ("Jaime", "other")),
    ("Jamie", ("Jamie", "other")),                                # variants are NOT merged
    ("A speaker from the audience", ("A speaker from the audience", "other")),
    ("Elon Musk & Drew Baglino", ("Elon Musk & Drew Baglino", "unknown")),
    ("Unknown", ("Unknown", "unknown")),
])
def test_classify_speaker(label, expected):
    assert c.classify_speaker(label) == expected


# ---------------- whole page ----------------
BODY = """
<p class="wp-block-paragraph"><em>Intro by the site author with a <a href="#">video link</a>.</em></p>
<figure class="wp-block-image"><img src="x.jpg"><figcaption>A caption</figcaption></figure>
<p class="wp-block-paragraph"><strong>Sandy Munro:</strong> (00:05) First question?</p>
<p class="wp-block-paragraph">Still Sandy talking.</p>
<p class="wp-block-paragraph"><strong>Elon Musk:</strong> First answer.</p>
<p class="wp-block-paragraph">Second answer paragraph.</p>
<p class="wp-block-paragraph">&nbsp;</p>
<blockquote class="wp-block-quote"><p>First answer.</p><cite>Elon Musk</cite></blockquote>
<p class="wp-block-paragraph"><strong>Elon Musk:</strong> Same speaker, new turn.</p>
"""


def test_parse_post_structure():
    r = c.parse_post(page(BODY))
    assert r["title"] == "Demo Interview"
    assert r["published_time"].startswith("2021-02-16")
    assert r["preamble"] == ["Intro by the site author with a video link."]
    assert [(t["turn"], t["speaker"], t["role"]) for t in r["transcript"]] == [
        (0, "Sandy Munro", "other"), (1, "Elon Musk", "elon"), (2, "Elon Musk", "elon")]
    assert r["transcript"][0]["text"] == "(00:05) First question?\n\nStill Sandy talking."
    assert r["transcript"][1]["text"] == "First answer.\n\nSecond answer paragraph."
    assert r["n_paragraphs"] == 5
    assert r["n_blockquotes_excluded"] == 1
    all_text = " ".join(t["text"] for t in r["transcript"])
    assert "caption" not in all_text and "Share this" not in all_text and "ads()" not in all_text


def test_no_transcript_page():
    r = c.parse_post(page('<p class="wp-block-paragraph">Only prose here.</p>'))
    assert r["transcript"] == [] and r["preamble"] == ["Only prose here."]


def test_missing_content_div():
    assert c.parse_post("<html><body><p>404</p></body></html>")["has_content"] is False


def test_content_hash_stable_and_sensitive():
    t = c.parse_post(page(BODY))["transcript"]
    h1, h2 = c.content_hash(t), c.content_hash(c.parse_post(page(BODY))["transcript"])
    assert h1 == h2 and h1.startswith("sha256:")
    t[1]["text"] += "!"
    assert c.content_hash(t) != h1


def test_paragraph_overlap():
    full = {"transcript": [{"text": "a" * 50 + "\n\n" + "b" * 50}]}
    part = {"transcript": [{"text": "a" * 50}]}
    assert c.paragraph_overlap(part, full) == 1.0


# ---------------- review fixes (2026-12-02) ----------------
@pytest.mark.parametrize("label", ["Elon+Drew", "Elon + Drew", "Elon&Drew", "Elon AND Drew", "Elon/Drew", "Elon, Drew"])
def test_multi_speaker_labels_are_unknown(label):
    assert c.classify_speaker(label)[1] == "unknown"


@pytest.mark.parametrize("label", ["Andrew", "Brandon", "Sandy Munro"])
def test_names_containing_and_are_not_multi(label):
    assert c.classify_speaker(label)[1] == "other"


NESTED = """
<div class="wp-block-group"><div class="wp-block-group__inner-container">
<p><strong>Host:</strong> Nested question?</p>
<p><strong>Elon Musk:</strong> Nested answer.</p>
</div></div>
<div class="wp-block-columns"><blockquote class="wp-block-quote"><p>Nested answer.</p><cite>x</cite></blockquote></div>
<figure><p>Inside a figure, not speech</p></figure>
<p><strong>Host:</strong> Top-level question?</p>
<div class="sharedaddy"><p>Share this:</p></div>
"""


def test_nested_paragraphs_and_blockquotes_found():
    r = c.parse_post(page(NESTED))
    assert [(t["speaker"], t["text"]) for t in r["transcript"]] == [
        ("Host", "Nested question?"), ("Elon Musk", "Nested answer."), ("Host", "Top-level question?")]
    assert r["n_blockquotes_excluded"] == 1


# ---- collector runs in a temporary folder (offline / fake HTTP) ----
A = "emi_20210101_alpha"
B = "emi_20210102_beta"
QA = '<p><strong>Host:</strong> A question long enough?</p><p><strong>Elon Musk:</strong> An answer.</p>'


@pytest.fixture
def tmp_repo(tmp_path, monkeypatch):
    raw = tmp_path / "data" / "raw"
    monkeypatch.setattr(c, "ROOT", tmp_path)
    monkeypatch.setattr(c, "RAW_DIR", raw)
    monkeypatch.setattr(c, "HTML_CACHE_DIR", raw / "_html")
    monkeypatch.setattr(c, "MANIFEST_PATH", tmp_path / "data" / "sources.json")
    monkeypatch.setattr(c, "LOG_PATH", raw / "collect.log")
    (raw / "_html").mkdir(parents=True)
    return tmp_path


def cache(repo, iid, body):
    (repo / "data" / "raw" / "_html" / f"{iid}.html").write_text(page(body), encoding="utf-8")


def manifest(repo):
    import json
    return {e["interview_id"]: e for e in json.loads((repo / "data" / "sources.json").read_text(encoding="utf-8"))}


def test_subset_duplicate_against_existing_manifest(tmp_repo):
    cache(tmp_repo, A, QA); cache(tmp_repo, B, QA)          # same content
    c.main(["--offline", "--only", B])
    c.main(["--offline", "--only", A])                       # A sorts first -> A ok, B duplicate
    m = manifest(tmp_repo)
    assert m[A]["status"] == "ok"
    assert m[B]["status"] == "duplicate" and m[B]["duplicate_of"] == A and m[B]["raw_path"] is None
    assert not (tmp_repo / "data" / "raw" / f"{B}.json").exists()


def test_stale_raw_removed_when_status_changes(tmp_repo):
    cache(tmp_repo, A, QA)
    c.main(["--offline", "--only", A])
    assert (tmp_repo / "data" / "raw" / f"{A}.json").exists()
    cache(tmp_repo, A, "<p>Post now has only prose.</p>")
    c.main(["--offline", "--only", A])
    assert manifest(tmp_repo)[A]["status"] == "no_transcript"
    assert not (tmp_repo / "data" / "raw" / f"{A}.json").exists()
    cache(tmp_repo, A, QA); c.main(["--offline", "--only", A])
    (tmp_repo / "data" / "raw" / "_html" / f"{A}.html").unlink()   # page now unavailable
    assert c.main(["--offline", "--only", A]) == 1
    assert manifest(tmp_repo)[A]["status"] == "failed"
    assert not (tmp_repo / "data" / "raw" / f"{A}.json").exists()


class FakeResp:
    def __init__(self, status, text=""):
        self.status_code, self.text, self.ok, self.headers, self.encoding = status, text, status == 200, {}, "utf-8"


@pytest.mark.parametrize("behaviour", ["404", "403", "500", "network"])
def test_robots_failure_stops_collection(tmp_repo, monkeypatch, behaviour):
    calls = []

    def fake_get(self, url):
        calls.append(url)
        if behaviour == "network":
            raise RuntimeError("ConnectionError: unreachable")
        return FakeResp(int(behaviour))
    monkeypatch.setattr(c.Fetcher, "_get", fake_get)
    assert c.main(["--only", A]) == 2
    assert calls == [f"{c.SITE}/robots.txt"]                 # nothing else was requested
    assert not (tmp_repo / "data" / "sources.json").exists()


def test_robots_disallow_is_respected(tmp_repo, monkeypatch):
    calls = []

    def fake_get(self, url):
        calls.append(url)
        return FakeResp(200, "User-agent: *\nDisallow: /2021/")
    monkeypatch.setattr(c.Fetcher, "_get", fake_get)
    c.main(["--only", A])
    assert calls == [f"{c.SITE}/robots.txt"]
    assert manifest(tmp_repo)[A]["error"] == "disallowed by robots.txt"


def test_page_cap_warns(monkeypatch, caplog):
    class F:
        n = 0
        def fetch_html(self, url, cache_name=None):
            F.n += 1
            return f'<article><h2 class="entry-title"><a href="{c.SITE}/2021/01/{F.n:02d}/p{F.n}/">x</a></h2></article>' \
                   f'<div class="nav-previous"><a href="{c.CATEGORY_URL}page/{F.n + 1}/">older</a></div>'
    monkeypatch.setattr(c, "MAX_CATEGORY_PAGES", 3)
    with caplog.at_level("WARNING"):
        urls, complete = c.enumerate_posts(F())
    assert len(urls) == 3 and complete is False
    assert "MAX_CATEGORY_PAGES" in caplog.text
