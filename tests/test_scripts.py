"""Unit tests for scripts/ (offline). Run: python3 -m unittest discover -s tests -t ."""
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build  # noqa: E402
import fetch_hn  # noqa: E402
import verify  # noqa: E402

SAMPLE = ROOT / "examples" / "2026-12-08" / "speculative-decoding-explained"


class FetchTests(unittest.TestCase):
    def test_keyword_score(self):
        self.assertGreater(fetch_hn.keyword_score("New LLM inference engine written in Rust", None), 1)
        self.assertEqual(fetch_hn.keyword_score("My grandmother's apple pie recipe", "https://food.com"), 0)
        self.assertGreaterEqual(fetch_hn.keyword_score("Show HN: a thing", "https://github.com/x/y"), 2)

    def test_keyword_whole_words(self):
        # "go" must not match inside "Google"/"good", "ai" not inside "said"
        self.assertEqual(fetch_hn.keyword_score("Good news, she said", None), 0)

    def test_extract_text_skips_chrome(self):
        page = """<html><head><title>T</title><style>.x{}</style></head><body>
          <nav>Home About Contact Login Signup Pricing Docs</nav>
          <article><h1>Big release</h1><p>This paragraph explains the core technical idea in detail.</p>
          <script>var tracking = 'should not appear in output at all';</script></article>
          <footer>Copyright footer text that is long enough to be kept otherwise</footer></body></html>"""
        text = fetch_hn.extract_text(page)
        self.assertIn("core technical idea", text)
        self.assertNotIn("tracking", text)
        self.assertNotIn("Copyright", text)
        self.assertNotIn("Pricing", text)

    def test_extract_text_limit_and_bad_html(self):
        self.assertLessEqual(len(fetch_hn.extract_text("<p>" + "word " * 5000, limit=100)), 100)
        self.assertIsInstance(fetch_hn.extract_text("<p><<<>>>broken"), str)

    def test_covered_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "2026-01-01" / "x"
            p.mkdir(parents=True)
            (p / "meta.json").write_text(json.dumps({"hn_id": 123}))
            q = Path(tmp) / "2026-01-01" / "y"
            q.mkdir()
            (q / "meta.json").write_text(json.dumps({"hn_id": None}))
            self.assertEqual(fetch_hn.covered_ids(Path(tmp)), {123})


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = self.tmp / SAMPLE.name
        shutil.copytree(SAMPLE, self.p)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_sample_passes(self):
        self.assertEqual(verify.verify_project(self.p), [])

    def test_starter_that_passes_is_rejected(self):
        shutil.rmtree(self.p / "starter")
        shutil.copytree(self.p / "solution", self.p / "starter")
        errs = verify.verify_project(self.p)
        self.assertTrue(any("PASS on starter" in e for e in errs), errs)

    def test_broken_solution_is_rejected(self):
        f = self.p / "solution" / "speculative.py"
        f.write_text(f.read_text().replace("return accepted, want", "return accepted, tok"))
        errs = verify.verify_project(self.p)
        self.assertTrue(any("FAIL on solution" in e for e in errs), errs)

    def test_missing_section(self):
        f = self.p / "article.md"
        f.write_text(f.read_text().replace("## Why it matters", "## Thoughts"))
        errs = verify.verify_project(self.p, skip_run=True)
        self.assertTrue(any("Why it matters" in e for e in errs), errs)

    def test_bad_meta(self):
        meta = json.loads((self.p / "meta.json").read_text())
        meta["project"]["difficulty"] = "impossible"
        meta["slug"] = "other"
        del meta["summary"]
        (self.p / "meta.json").write_text(json.dumps(meta))
        errs = verify.verify_project(self.p, skip_run=True)
        joined = "\n".join(errs)
        for needle in ("difficulty", "folder name", "summary"):
            self.assertIn(needle, joined)

    def test_too_few_steps(self):
        f = self.p / "project.md"
        md = f.read_text()
        head, _, _ = md.partition("### Step 3")
        f.write_text(head + "## Stretch goals\n- x\n")
        errs = verify.verify_project(self.p, skip_run=True)
        self.assertTrue(any("Step' headings" in e for e in errs), errs)


class MarkdownTests(unittest.TestCase):
    def test_basics(self):
        h = build.md_to_html("# T\n\nHello **bold** and *it* with `x<y` and [l](https://a.b).\n\n- a\n- b\n\n1. one\n2. two")
        self.assertIn("<h1>T</h1>", h)
        self.assertIn("<strong>bold</strong>", h)
        self.assertIn("<em>it</em>", h)
        self.assertIn("<code>x&lt;y</code>", h)
        self.assertIn('<a href="https://a.b" target="_blank" rel="noopener">l</a>', h)
        self.assertIn("<ul><li>a</li><li>b</li></ul>", h)
        self.assertIn("<ol><li>one</li><li>two</li></ol>", h)

    def test_code_block_escaped_and_not_formatted(self):
        h = build.md_to_html("```python\nif a < b and **kw:\n    pass\n```")
        self.assertIn('<pre><code class="language-python">if a &lt; b and **kw:\n    pass</code></pre>', h)

    def test_html_is_escaped(self):
        self.assertNotIn("<script>", build.md_to_html("<script>alert(1)</script>"))

    def test_bare_url_and_snake_case(self):
        h = build.md_to_html("See https://x.org/a_b_c and my_var_name.")
        self.assertIn('href="https://x.org/a_b_c"', h)
        self.assertIn("my_var_name", h)
        self.assertNotIn("<em>", h)

    def test_parse_project(self):
        doc = build.parse_project((SAMPLE / "project.md").read_text())
        self.assertEqual(len(doc["steps"]), 5)
        self.assertEqual(doc["steps"][0]["title"], "Pick the most likely token")
        self.assertIn("max()", doc["steps"][0]["hint_html"])
        self.assertNotIn("Hint", doc["steps"][0]["html"])
        self.assertIn("<h2>Goal</h2>", doc["intro_html"])
        self.assertIn("Stretch goals", doc["after_html"])


class BuildTests(unittest.TestCase):
    def test_build_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = build.CONTENT, build.SITE
            build.CONTENT, build.SITE = ROOT / "examples", Path(tmp)
            try:
                index = build.build()
            finally:
                build.CONTENT, build.SITE = old
            self.assertEqual(index["days"][0]["date"], "2026-12-08")
            card = index["days"][0]["articles"][0]
            self.assertEqual(card["steps"], 5)
            detail = json.loads((Path(tmp) / "data" / "2026-12-08" / f"{card['slug']}.json").read_text())
            self.assertIn("speculative.py", [f["path"] for f in detail["files"]["starter"]])
            with zipfile.ZipFile(Path(tmp) / detail["download"]) as z:
                names = z.namelist()
            self.assertIn(f"{card['slug']}/tests/test_speculative.py", names)
            self.assertIn(f"{card['slug']}/project.md", names)
            sol = (SAMPLE / "solution" / "speculative.py").read_text()
            with zipfile.ZipFile(Path(tmp) / detail["download"]) as z:
                self.assertNotEqual(z.read(f"{card['slug']}/speculative.py").decode(), sol)  # starter, not solution


if __name__ == "__main__":
    unittest.main()
