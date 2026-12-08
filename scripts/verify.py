#!/usr/bin/env python3
"""Verify generated content before publishing.

For each project in content/<date>/<slug>/:
  * meta.json schema, article/project structure
  * tests PASS against solution/  (project is completable)
  * tests FAIL against starter/   (there is real work to do)

Usage: python3 scripts/verify.py [DATE ...] [--all] [--skip-run]
Exit code 0 = everything OK.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = Path(os.environ.get("LAB_CONTENT_DIR", ROOT / "content"))
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ARTICLE_SECTIONS = ["## What happened", "## How it works", "## Why it matters", "## Sources"]
PROJECT_SECTIONS = ["## Goal", "## Steps"]
DIFFICULTIES = {"beginner", "intermediate", "advanced"}
RUN_TIMEOUT = 180


def word_count(md: str) -> int:
    md = re.sub(r"```.*?```", " ", md, flags=re.S)  # code doesn't count
    return len(re.findall(r"[A-Za-z0-9']+", md))


def check_meta(meta: dict, slug: str) -> list[str]:
    errs = []
    for key in ["slug", "title", "summary", "source_url", "hn_url", "hn_id", "tags", "project"]:
        if key not in meta:
            errs.append(f"meta.json missing '{key}'")
    if meta.get("slug") != slug:
        errs.append(f"meta.slug '{meta.get('slug')}' != folder name '{slug}'")
    if not isinstance(meta.get("tags"), list) or not meta.get("tags"):
        errs.append("meta.tags must be a non-empty list")
    for key in ["source_url", "hn_url"]:
        if key in meta and not str(meta[key]).startswith("http"):
            errs.append(f"meta.{key} must be an http(s) URL")
    p = meta.get("project") or {}
    for key in ["title", "difficulty", "est_minutes", "language", "prerequisites", "run"]:
        if key not in p:
            errs.append(f"meta.project missing '{key}'")
    if p.get("difficulty") not in DIFFICULTIES:
        errs.append(f"meta.project.difficulty must be one of {sorted(DIFFICULTIES)}")
    if not isinstance(p.get("est_minutes"), int) or not 15 <= p.get("est_minutes", 0) <= 120:
        errs.append("meta.project.est_minutes must be an int in 15..120")
    return errs


def check_markdown(path: Path, sections: list[str], min_words=0, max_words=10**9) -> list[str]:
    if not path.exists():
        return [f"{path.name} missing"]
    md = path.read_text()
    errs = [f"{path.name} missing section '{s}'" for s in sections if not re.search(rf"^{re.escape(s)}\b", md, re.M)]
    wc = word_count(md)
    if not min_words <= wc <= max_words:
        errs.append(f"{path.name} has {wc} words (expected {min_words}-{max_words})")
    return errs


def run_tests(code_dir: Path, tests_dir: Path, cmd: str) -> tuple[bool, str]:
    """Copy code + tests into a temp dir, run cmd, return (passed, output tail)."""
    with tempfile.TemporaryDirectory(prefix="verify-") as tmp:
        tmp = Path(tmp)
        shutil.copytree(code_dir, tmp, dirs_exist_ok=True)
        shutil.copytree(tests_dir, tmp / "tests", dirs_exist_ok=True)
        try:
            r = subprocess.run(shlex.split(cmd), cwd=tmp, capture_output=True, text=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            return False, f"timed out after {RUN_TIMEOUT}s"
        except FileNotFoundError as e:
            return False, f"command not found: {e}"
        out = (r.stdout + r.stderr).strip().splitlines()
        return r.returncode == 0, "\n".join(out[-15:])


def verify_project(pdir: Path, skip_run=False) -> list[str]:
    slug = pdir.name
    errs: list[str] = []
    if not SLUG_RE.match(slug):
        errs.append(f"bad slug '{slug}' (use kebab-case)")
    try:
        meta = json.loads((pdir / "meta.json").read_text())
    except FileNotFoundError:
        return ["meta.json missing"]
    except json.JSONDecodeError as e:
        return [f"meta.json invalid JSON: {e}"]
    errs += check_meta(meta, slug)
    errs += check_markdown(pdir / "article.md", ARTICLE_SECTIONS, 500, 1300)
    errs += check_markdown(pdir / "project.md", PROJECT_SECTIONS)
    if (pdir / "project.md").exists():
        steps = re.findall(r"^### Step", (pdir / "project.md").read_text(), re.M)
        if not 3 <= len(steps) <= 8:
            errs.append(f"project.md has {len(steps)} '### Step' headings (expected 3-8)")
    for d in ["starter", "solution", "tests"]:
        if not (pdir / d).is_dir() or not any((pdir / d).rglob("*")):
            errs.append(f"{d}/ missing or empty")
    if errs or skip_run:
        return errs
    cmd = meta["project"]["run"]
    ok, out = run_tests(pdir / "solution", pdir / "tests", cmd)
    if not ok:
        errs.append(f"tests FAIL on solution/ (must pass):\n{out}")
    ok, out = run_tests(pdir / "starter", pdir / "tests", cmd)
    if ok:
        errs.append("tests PASS on starter/ (must fail - nothing for the learner to do)")
    return errs


def verify_day(day: Path, skip_run=False) -> int:
    projects = sorted(p for p in day.iterdir() if p.is_dir())
    failures = 0
    if not projects:
        print(f"✗ {day.name}: no projects")
        return 1
    if len(projects) != 3:
        print(f"! {day.name}: {len(projects)} projects (3 expected) - warning only")
    for p in projects:
        errs = verify_project(p, skip_run)
        if errs:
            failures += 1
            print(f"✗ {day.name}/{p.name}")
            for e in errs:
                print("    - " + e.replace("\n", "\n      "))
        else:
            print(f"✓ {day.name}/{p.name}")
    return failures


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dates", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--skip-run", action="store_true", help="structure checks only")
    args = ap.parse_args(argv)
    if args.all:
        days = sorted(d for d in CONTENT.iterdir() if d.is_dir() and DATE_RE.match(d.name))
    else:
        days = [CONTENT / d for d in (args.dates or [dt.date.today().isoformat()])]
    failures = 0
    for d in days:
        if not d.is_dir():
            print(f"✗ {d.name}: no such day in content/")
            failures += 1
            continue
        failures += verify_day(d, args.skip_run)
    print("\nOK" if not failures else f"\n{failures} problem(s) found")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
