#!/usr/bin/env python3
"""Fetch top Hacker News stories, pre-filter to AI/SWE topics, extract article text.

Usage: python3 scripts/fetch_hn.py [--date YYYY-MM-DD] [--top 60] [--keep 15]
Writes data/raw/<date>.json. Stdlib only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
HN_API = "https://hacker-news.firebaseio.com/v0"
UA = "Mozilla/5.0 (compatible; ai-news-lab/1.0)"
MAX_TEXT = 8000

KEYWORDS = [
    # AI / ML
    "ai", "llm", "llms", "gpt", "openai", "anthropic", "claude", "gemini", "deepmind", "llama",
    "mistral", "model", "models", "agent", "agents", "agentic", "transformer", "diffusion",
    "neural", "inference", "training", "fine-tune", "fine-tuning", "rag", "embedding",
    "embeddings", "token", "tokens", "machine learning", "deep learning", "ml", "nvidia", "gpu",
    "cuda", "benchmark", "reasoning", "prompt", "vector", "copilot", "chatbot",
    # Software engineering
    "programming", "programmer", "software", "code", "coding", "compiler", "rust", "python",
    "javascript", "typescript", "golang", "go", "zig", "c++", "java", "kotlin", "swift", "wasm",
    "webassembly", "linux", "kernel", "database", "postgres", "postgresql", "sqlite", "sql",
    "redis", "kubernetes", "docker", "container", "git", "github", "open source", "open-source",
    "api", "framework", "library", "react", "browser", "security", "vulnerability", "cve",
    "exploit", "cryptography", "distributed", "performance", "latency", "algorithm", "bug",
    "debugging", "testing", "devops", "cloud", "serverless", "http", "protocol", "terminal",
    "cli", "editor", "vim", "emacs", "language", "runtime", "memory", "concurrency", "async",
]
DOMAIN_HINTS = [
    "github.com", "arxiv.org", "huggingface.co", "openai.com", "anthropic.com", "deepmind",
    "blog.google", "lwn.net", "rust-lang.org", "python.org", "go.dev", "llvm.org",
]
SKIP_TAGS = {"script", "style", "nav", "footer", "header", "aside", "form", "noscript", "svg"}
BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4", "li", "pre", "blockquote", "br", "div", "tr"}


def keyword_score(title: str, url: str | None) -> int:
    """Count AI/SWE keyword hits in the title (+2 for a known technical domain)."""
    text = title.lower()
    words = set(re.findall(r"[a-z0-9+#.\-]+", text))
    score = 0
    for kw in KEYWORDS:
        if " " in kw or "-" in kw or "+" in kw:
            score += kw in text
        else:
            score += kw in words
    domain = urlparse(url).netloc.lower() if url else ""
    if any(h in domain for h in DOMAIN_HINTS):
        score += 2
    return score


class TextExtractor(HTMLParser):
    """Very small readability-ish extractor: keeps text from content tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip_depth = 0
        self.parts: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        if tag == "title":
            self._in_title = True
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip_depth:
            self.skip_depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if not self.skip_depth:
            self.parts.append(data)

    def text(self) -> str:
        raw = "".join(self.parts)
        lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw.splitlines()]
        # keep lines that look like prose or code (drop tiny menu fragments)
        kept = [ln for ln in lines if len(ln) > 30 or (ln and ln[-1] in ".:;)")]
        return "\n".join(kept)


def extract_text(page_html: str, limit: int = MAX_TEXT) -> str:
    p = TextExtractor()
    try:
        p.feed(page_html)
    except Exception:  # malformed HTML: use what we have
        pass
    return p.text()[:limit]


def strip_html(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def get(url: str, timeout: int = 15) -> bytes:
    req = Request(url, headers={"User-Agent": UA})
    with urlopen(req, timeout=timeout) as r:
        ctype = r.headers.get("Content-Type", "")
        if url.startswith(HN_API) or "html" in ctype or "text" in ctype or "json" in ctype:
            return r.read(2_000_000)
        return b""


def get_json(url: str):
    return json.loads(get(url).decode("utf-8"))


def item(i: int) -> dict | None:
    try:
        return get_json(f"{HN_API}/item/{i}.json")
    except Exception:
        return None


def covered_ids(content_dir: Path) -> set[int]:
    """HN ids already turned into articles (read from content/*/*/meta.json)."""
    ids = set()
    for meta in content_dir.glob("*/*/meta.json"):
        try:
            hid = json.loads(meta.read_text()).get("hn_id")
        except (json.JSONDecodeError, OSError):
            continue
        if hid:
            ids.add(int(hid))
    return ids


def enrich(story: dict) -> dict:
    url = story.get("url")
    text, err = "", None
    if url:
        try:
            text = extract_text(get(url).decode("utf-8", errors="replace"))
        except Exception as e:  # network/paywall/etc
            err = str(e)[:200]
    elif story.get("text"):
        text = strip_html(story["text"])[:MAX_TEXT]
    comments = []
    for cid in (story.get("kids") or [])[:5]:
        c = item(cid)
        if c and c.get("text") and not c.get("deleted"):
            comments.append(strip_html(c["text"])[:1200])
    return {
        "hn_id": story["id"],
        "title": story.get("title", ""),
        "url": url,
        "hn_url": f"https://news.ycombinator.com/item?id={story['id']}",
        "score": story.get("score", 0),
        "num_comments": story.get("descendants", 0),
        "keyword_score": story["_kw"],
        "article_text": text,
        "fetch_error": err,
        "top_comments": comments,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--keep", type=int, default=15)
    args = ap.parse_args(argv)

    seen = covered_ids(ROOT / "content")
    ids = get_json(f"{HN_API}/topstories.json")[: args.top]
    with ThreadPoolExecutor(16) as ex:
        stories = [s for s in ex.map(item, ids) if s and s.get("type") == "story"]
    for s in stories:
        s["_kw"] = keyword_score(s.get("title", ""), s.get("url"))
    candidates = [s for s in stories if s["_kw"] > 0 and s["id"] not in seen]
    candidates.sort(key=lambda s: (s["_kw"] >= 2, s.get("score", 0)), reverse=True)
    candidates = candidates[: args.keep]
    with ThreadPoolExecutor(8) as ex:
        enriched = list(ex.map(enrich, candidates))

    out = ROOT / "data" / "raw" / f"{args.date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"date": args.date, "fetched_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                               "candidates": enriched}, indent=2, ensure_ascii=False))
    print(f"Wrote {len(enriched)} candidates to {out.relative_to(ROOT)}")
    for c in enriched:
        print(f"  [{c['score']:>4}] {c['title']}  ({'text ok' if c['article_text'] else 'no text'})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
