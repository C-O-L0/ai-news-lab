# Build a coding-agent harness with retry budgets and loop detection

## Goal

You'll build a lightweight coding-agent harness in `harness.py` that wraps a mock agent and validator. It implements four core harness patterns from the article: just-in-time context assembly, a bounded validate-and-retry loop, duplicate-patch loop detection, and automatic friction aggregation that flags recurring errors for new guardrails.

Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Assemble just-in-time context within a character budget
Implement `assemble_context(files, relevant_paths, max_chars)`.
- `files` is a dict `{path: content}`.
- Include only paths listed in `relevant_paths` (in that order, skipping any missing paths).
- Format each file as `f"--- {path} ---\n{content}\n"`.
- Stop adding files once adding the next file would exceed `max_chars` (don't include a partial file).

> Hint: keep a `parts` list and a running `total` length; check `total + len(block) > max_chars` before appending.

### Step 2: Run the bounded validate-and-retry loop
Implement `run_harness(task, agent_fn, validator_fn, max_retries=3)`.
- `agent_fn(task, last_error)` returns a string `patch`.
- `validator_fn(patch)` returns `(ok: bool, error: str)`.
- Try up to `max_retries` times. If `validator_fn` returns `ok=True`, return a `RunResult(status="passed", patch=patch, attempts=attempt, errors=errors)`.
- If a patch fails, append `error` to `errors`, pass it as `last_error` on the next attempt, and continue.
- If all attempts fail, return `RunResult(status="exhausted", patch=None, attempts=max_retries, errors=errors)`.

> Hint: start with `last_error = ""` and `errors = []`.

### Step 3: Detect stuck loops early
Update `run_harness` so it tracks previously seen patches in a `set`.
- If `agent_fn` returns a `patch` that it has already tried in this run, stop immediately **without** calling `validator_fn` again and return `RunResult(status="stuck", patch=None, attempts=attempt, errors=errors)`.

> Hint: check `if patch in seen:` right after `agent_fn(task, last_error)` and before `validator_fn(patch)`.

### Step 4: Turn repeated friction into guardrail candidates
Implement `find_guardrail_candidates(runs, min_count=2)`.
- `runs` is a list of `RunResult` objects.
- Count how many times each non-empty error string appears across all `run.errors`.
- Return a list of error strings whose count is `>= min_count`, sorted by count descending (ties broken alphabetically).

> Hint: `collections.Counter` makes counting one line; sort with `key=lambda e: (-counts[e], e)`.

## Stretch goals
- Add a wall-clock timeout per validation call so a hanging test suite can't stall the harness.
- Support multiple validators (e.g. linter + unit tests) and stop on the first failing check to keep feedback fast.
