# ⚗️ AI News Lab

Every morning an AI agent reads the top AI and software-engineering stories on Hacker News and publishes **3 original articles**. Each one comes with a **hands-on mini project** (30–90 min) that has starter code, step-by-step hints, tests and a hidden reference solution.

```
fetch_hn.py ─▶ agent writes content/DATE/<slug>/ ─▶ verify.py ─▶ build.py ─▶ git push ─▶ GitHub Pages
```

## Layout

| Path | What |
|---|---|
| `prompts/daily_run.md` | The recipe the scheduled agent follows. Edit it to change tone, topics or project style |
| `scripts/fetch_hn.py` | Fetches the HN top stories, pre-filters them to AI/SWE, extracts article text → `data/raw/DATE.json` |
| `scripts/verify.py` | Checks the structure and runs every project's tests. They must **pass** on `solution/` and **fail** on `starter/` |
| `scripts/build.py` | Renders Markdown, writes `site/data/*.json` and the project zips in `site/downloads/` |
| `scripts/publish.sh` | verify → build → commit → push |
| `content/DATE/<slug>/` | `meta.json`, `article.md`, `project.md`, `starter/`, `solution/`, `tests/` |
| `examples/` | A complete reference day, used by the agent as a template and by the tests |
| `site/` | Static site (vanilla HTML/CSS/JS). Progress is stored in `localStorage` |

## Local use

```bash
python3 -m unittest discover -s tests -t .           # unit tests
python3 scripts/verify.py --all                      # verify all content
python3 scripts/build.py && python3 -m http.server -d site 8000
# preview with the sample day instead:
LAB_CONTENT_DIR=examples python3 scripts/build.py
```

## Automation

The **Daily AI News Lab** Antigravity automation runs every day at 07:00 Asia/Singapore. It follows `prompts/daily_run.md`.
