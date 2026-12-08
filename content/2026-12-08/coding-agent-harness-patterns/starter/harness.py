"""Tiny coding-agent harness: JIT context, bounded retries, loop detection, friction log."""
from dataclasses import dataclass, field


@dataclass
class RunResult:
    status: str  # "passed" | "stuck" | "exhausted"
    patch: str | None
    attempts: int
    errors: list[str] = field(default_factory=list)


def assemble_context(files, relevant_paths, max_chars):
    """Assemble only relevant files into a prompt block within max_chars."""
    # TODO (Step 1): format each present relevant path as "--- {path} ---\n{content}\n"
    # and stop before exceeding max_chars.
    raise NotImplementedError


def run_harness(task, agent_fn, validator_fn, max_retries=3):
    """Run agent -> validate loop with retry budget and duplicate-patch loop detection."""
    # TODO (Steps 2 & 3): loop up to max_retries, detect duplicate patches ("stuck"),
    # call validator_fn(patch), and return RunResult("passed" | "stuck" | "exhausted").
    raise NotImplementedError


def find_guardrail_candidates(runs, min_count=2):
    """Return error strings appearing >= min_count times across runs, most frequent first."""
    # TODO (Step 4): count non-empty errors across runs and return those >= min_count,
    # sorted by (-count, error_string).
    raise NotImplementedError
