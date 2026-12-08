import unittest

from harness import RunResult, assemble_context, find_guardrail_candidates, run_harness


class Step1AssembleContext(unittest.TestCase):
    def test_selects_and_respects_budget(self):
        files = {"a.py": "12345", "b.py": "67890", "c.py": "extra"}
        # "--- a.py ---\n12345\n" is 19 chars; two files = 38 chars
        out = assemble_context(files, ["a.py", "missing.py", "b.py", "c.py"], max_chars=40)
        self.assertIn("--- a.py ---", out)
        self.assertIn("--- b.py ---", out)
        self.assertNotIn("c.py", out)


class Step2BoundedLoop(unittest.TestCase):
    def test_passes_after_feedback(self):
        seen_errors = []

        def agent(task, err):
            seen_errors.append(err)
            return "fix_v2" if "syntax" in err else "fix_v1"

        def validator(patch):
            return (True, "") if patch == "fix_v2" else (False, "syntax error")

        res = run_harness("bug", agent, validator, max_retries=3)
        self.assertEqual(res.status, "passed")
        self.assertEqual(res.patch, "fix_v2")
        self.assertEqual(res.attempts, 2)
        self.assertEqual(res.errors, ["syntax error"])
        self.assertEqual(seen_errors, ["", "syntax error"])

    def test_exhausts_budget(self):
        i = 0

        def agent(task, err):
            nonlocal i
            i += 1
            return f"try_{i}"

        res = run_harness("hard", agent, lambda p: (False, "fail"), max_retries=3)
        self.assertEqual(res.status, "exhausted")
        self.assertIsNone(res.patch)
        self.assertEqual(res.attempts, 3)
        self.assertEqual(len(res.errors), 3)


class Step3LoopDetection(unittest.TestCase):
    def test_breaks_on_duplicate_patch(self):
        val_calls = 0

        def validator(patch):
            nonlocal val_calls
            val_calls += 1
            return False, "still broken"

        res = run_harness("loop", lambda t, e: "same_patch", validator, max_retries=5)
        self.assertEqual(res.status, "stuck")
        self.assertEqual(res.attempts, 2)
        self.assertEqual(val_calls, 1)  # did not re-run validator on duplicate


class Step4Guardrails(unittest.TestCase):
    def test_ranks_recurring_errors(self):
        runs = [
            RunResult("exhausted", None, 2, ["missing env", "lint"]),
            RunResult("passed", "ok", 2, ["missing env"]),
            RunResult("exhausted", None, 2, ["lint", "flaky"]),
        ]
        self.assertEqual(find_guardrail_candidates(runs, min_count=2), ["lint", "missing env"])
        self.assertEqual(find_guardrail_candidates(runs, min_count=3), [])


if __name__ == "__main__":
    unittest.main()
