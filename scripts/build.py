#!/usr/bin/env python3
"""Build the static site data from content/.

Outputs (all git-ignored, rebuilt in CI too):
  site/data/index.json             list of days + article cards (newest first)
  site/data/<date>/<slug>.json     rendered article, project steps/hints, files
  site/downloads/<date>-<slug>.zip starter + tests + project.md + README

Usage: python3 scripts/build.py
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = Path(os.environ.get("LAB_CONTENT_DIR", ROOT / "content"))
SITE = Path(os.environ.get("LAB_SITE_DIR", ROOT / "site"))
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TEXT_EXT = {".py", ".md", ".txt", ".json", ".toml", ".cfg", ".ini", ".yaml", ".yml", ".js", ".ts",
            ".mjs", ".go", ".rs", ".html", ".css", ".sh", ".sql", ".csv", ".mod", ".lock", ""}
LANG_BY_EXT = {".py": "python", ".js": "javascript", ".mjs": "javascript", ".ts": "typescript",
               ".go": "go", ".rs": "rust", ".json": "json", ".md": "markdown", ".sh": "bash",
               ".html": "html", ".css": "css", ".sql": "sql", ".toml": "toml", ".yaml": "yaml", ".yml": "yaml"}


# ---------------------------------------------------------------- markdown --
def inline(text: str) -> str:
    """Render inline markdown: code, links, bold, italic. Input is raw text."""
    out, pos = [], 0
    # split out inline code first so its contents are not formatted
    for m in re.finditer(r"`([^`]+)`", text):
        out.append(_fmt(text[pos:m.start()]))
        out.append(f"<code>{html.escape(m.group(1))}</code>")
        pos = m.end()
    out.append(_fmt(text[pos:]))
    return "".join(out)


def _fmt(s: str) -> str:
    s = html.escape(s, quote=False)

    def link(m):
        href = m.group(2).replace('"', "%22")
        ext = ' target="_blank" rel="noopener"' if href.startswith("http") else ""
        return f'<a href="{href}"{ext}>{m.group(1)}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
    s = re.sub(r"(?<![\"=>])(https?://[^\s<)]+)", r'<a href="\1" target="_blank" rel="noopener">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])", r"<em>\1</em>", s)
    return s


def md_to_html(md: str) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    para: list[str] = []

    def flush_para():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_para()
            lang = stripped[3:].strip()
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            cls = f' class="language-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code))}</code></pre>")
            i += 1
            continue
        if not stripped:
            flush_para()
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush_para()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", stripped):
            flush_para()
            out.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{md_to_html(chr(10).join(quote))}</blockquote>")
            continue
        lm = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", line)
        if lm:
            flush_para()
            ordered = lm.group(2)[0].isdigit()
            tag = "ol" if ordered else "ul"
            items: list[str] = []
            while i < len(lines):
                lm = re.match(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$", lines[i])
                if lm and (lm.group(2)[0].isdigit()) == ordered:
                    items.append(lm.group(3))
                elif lines[i].startswith(("  ", "\t")) and lines[i].strip() and items:
                    items[-1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(it)}</li>" for it in items) + f"</{tag}>")
            continue
        para.append(stripped)
        i += 1
    flush_para()
    return "\n".join(out)


# ----------------------------------------------------------------- project --
def split_sections(md: str) -> list[tuple[str, str]]:
    """Split markdown into (h2 heading, body) pairs. Text before the first h2 has heading ''."""
    parts, head, buf = [], "", []
    in_code = False
    for line in md.split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^##\s+", line) and not line.startswith("###"):
            parts.append((head, "\n".join(buf)))
            head, buf = re.sub(r"^##\s+", "", line).strip(), []
        else:
            buf.append(line)
    parts.append((head, "\n".join(buf)))
    return parts


def parse_steps(body: str) -> list[dict]:
    """Split a '## Steps' body into steps on '### ' headings; '> Hint:' blockquotes become hints."""
    steps = []
    chunks = re.split(r"^###\s+", body, flags=re.M)
    for chunk in chunks[1:]:
        title, _, rest = chunk.partition("\n")
        hint_lines, body_lines, in_hint = [], [], False
        for line in rest.split("\n"):
            s = line.strip()
            if re.match(r"^>\s*(\*\*)?(💡\s*)?Hint:?(\*\*)?", s):
                in_hint = True
                hint_lines.append(re.sub(r"^>\s*(\*\*)?(💡\s*)?Hint:?(\*\*)?\s*", "", s))
            elif in_hint and s.startswith(">"):
                hint_lines.append(re.sub(r"^>\s?", "", s))
            else:
                in_hint = False
                body_lines.append(line)
        title = re.sub(r"^Step\s*\d+\s*[:.\-–—]\s*", "", title.strip())
        steps.append({
            "title": title,
            "html": md_to_html("\n".join(body_lines).strip()),
            "hint_html": md_to_html("\n".join(hint_lines).strip()) if hint_lines else "",
        })
    return steps


def parse_project(md: str) -> dict:
    intro, after, steps = [], [], []
    seen_steps = False
    for head, body in split_sections(md):
        if head.lower().startswith("steps"):
            steps = parse_steps(body)
            seen_steps = True
            continue
        if head == "":  # h1 title area: drop the h1 itself
            body = re.sub(r"^#\s+.*$", "", body, count=1, flags=re.M)
            if body.strip():
                intro.append(body)
            continue
        (after if seen_steps else intro).append(f"## {head}\n{body}")
    return {"intro_html": md_to_html("\n\n".join(intro)), "steps": steps,
            "after_html": md_to_html("\n\n".join(after))}


def read_files(folder: Path) -> list[dict]:
    files = []
    for f in sorted(folder.rglob("*")):
        if f.is_dir() or "__pycache__" in f.parts or f.suffix == ".pyc":
            continue
        rel = f.relative_to(folder).as_posix()
        if f.suffix.lower() in TEXT_EXT:
            try:
                files.append({"path": rel, "lang": LANG_BY_EXT.get(f.suffix.lower(), ""),
                              "content": f.read_text()})
                continue
            except UnicodeDecodeError:
                pass
        files.append({"path": rel, "lang": "", "content": None, "binary": True})
    return files


def make_zip(pdir: Path, meta: dict, dest: Path) -> None:
    slug = meta["slug"]
    readme = (f"# {meta['project']['title']}\n\nFrom the article: {meta['title']}\n\n"
              f"Instructions: see project.md\n\nCheck your work:\n\n    {meta['project']['run']}\n")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{slug}/README.md", readme)
        z.write(pdir / "project.md", f"{slug}/project.md")
        for sub, prefix in [("starter", ""), ("tests", "tests/")]:
            for f in sorted((pdir / sub).rglob("*")):
                if f.is_file() and "__pycache__" not in f.parts:
                    z.write(f, f"{slug}/{prefix}{f.relative_to(pdir / sub).as_posix()}")


# ------------------------------------------------------------------- build --
def build() -> dict:
    data_dir, dl_dir = SITE / "data", SITE / "downloads"
    for d in (data_dir, dl_dir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    days = []
    for day in sorted((d for d in CONTENT.iterdir() if d.is_dir() and DATE_RE.match(d.name)), reverse=True):
        cards = []
        for pdir in sorted(p for p in day.iterdir() if p.is_dir() and (p / "meta.json").exists()):
            meta = json.loads((pdir / "meta.json").read_text())
            zip_name = f"{day.name}-{meta['slug']}.zip"
            make_zip(pdir, meta, dl_dir / zip_name)
            detail = {
                **meta,
                "date": day.name,
                "article_html": md_to_html((pdir / "article.md").read_text()),
                "project_doc": parse_project((pdir / "project.md").read_text()),
                "files": {k: read_files(pdir / k) for k in ("starter", "tests", "solution")},
                "download": f"downloads/{zip_name}",
            }
            out = data_dir / day.name / f"{meta['slug']}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(detail, ensure_ascii=False))
            p = meta["project"]
            cards.append({
                "slug": meta["slug"], "title": meta["title"], "summary": meta["summary"],
                "tags": meta["tags"], "hn_id": meta.get("hn_id"), "source_url": meta["source_url"],
                "project": {k: p[k] for k in ("title", "difficulty", "est_minutes", "language")},
                "steps": len(detail["project_doc"]["steps"]),
            })
        if cards:
            days.append({"date": day.name, "articles": cards})
    index = {"days": days}
    (data_dir / "index.json").write_text(json.dumps(index, indent=1, ensure_ascii=False))
    return index


def main() -> int:
    index = build()
    n = sum(len(d["articles"]) for d in index["days"])
    print(f"Built {n} article(s) across {len(index['days'])} day(s) into site/data and site/downloads")
    return 0


if __name__ == "__main__":
    sys.exit(main())
