"""Tiny coding-agent harness: JIT context, bounded retries, loop detection, friction log."""
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class RunResult:
    status: str  # "passed" | "stuck" | "exhausted"
    patch: str | None
    attempts: int
    errors: list[str] = field(default_factory=list)


def assemble_context(files, relevant_paths, max_chars):
    """Assemble only relevant files into a prompt block within max_chars."""
    parts = []
    total = 0
    for path in relevant_paths:
        if path not in files:
            continue
        block = f"--- {path} ---\n{files[path]}\n"
        if total + len(block) > max_chars:
            break
        parts.append(block)
        total += len(block)
    return "".join(parts)


def run_harness(task, agent_fn, validator_fn, max_retries=3):
    """Run agent -> validate loop with retry budget and duplicate-patch loop detection."""
    seen = set()
    errors = []
    last_error = ""
    for attempt in range(1, max_retries + 1):
        patch = agent_fn(task, last_error)
        if patch in seen:
            return RunResult(status="stuck", patch=None, attempts=attempt, errors=errors)
        seen.add(patch)
        ok, err = validator_fn(patch)
        if ok:
            return RunResult(status="passed", patch=patch, attempts=attempt, errors=errors)
        errors.append(err)
        last_error = err
    return RunResult(status="exhausted", patch=None, attempts=max_retries, errors=errors)


def find_guardrail_candidates(runs, min_count=2):
    """Return error strings appearing >= min_count times across runs, most frequent first."""
    counts = Counter(err for r in runs for err in r.errors if err)
    candidates = [err for err, n in counts.items() if n >= min_count]
    candidates.sort(key=lambda err: (-counts[err], err))
    return candidates
