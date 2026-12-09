"""Cache-aware multi-model router modeled on Copilot Fusion."""
from __future__ import annotations

from sim_data import DecisionRule, ModelSpec, Plan, SessionStats, TurnSpec

EFFORT_COST_WEIGHT = {"standard": 3.0, "high": 1.5, "max": 0.5}


def turn_cost(
    history_tokens: int,
    new_tokens: int,
    output_tokens: int,
    cache_warm: bool,
    model: ModelSpec,
) -> float:
    """Compute dollar cost of a single model call with cached vs fresh history."""
    # TODO (Step 1): bill history_tokens at cached_per_m when cache_warm is True else input_per_m,
    # plus new_tokens at input_per_m and output_tokens at output_per_m.
    raise NotImplementedError


def run_cascade(
    turn: TurnSpec,
    history_tokens: int,
    cache_warm: bool,
    draft_model: ModelSpec,
    judge_model: ModelSpec,
    strong_model: ModelSpec,
    workers,
) -> tuple[str, float, bool]:
    """Run draft -> read-only judge (1..5) -> optional repair escalation."""
    # TODO (Step 2): call workers.draft, score with workers.judge (uncached, history=0),
    # accept if score >= 3, else escalate to workers.repair(strong_model).
    raise NotImplementedError


def select_plan(
    turn: TurnSpec,
    effort: str,
    tables: dict[str, list[DecisionRule]],
    models: dict[str, ModelSpec],
    health: dict[str, bool],
) -> tuple[Plan, bool]:
    """Select the first matching decision-table plan, or fall back if unhealthy."""
    # TODO (Step 3): find first matching rule in tables[effort]; if any model in the plan
    # is unhealthy, fall back to the lowest-rank-cost healthy single model.
    raise NotImplementedError


def should_switch_root(
    current_root: str,
    candidate_root: str,
    history_tokens: int,
    cache_warm: bool,
    task_delta: float,
    expected_gain: float,
    health: dict[str, bool],
    models: dict[str, ModelSpec],
) -> bool:
    """Keep current root by default unless task shift outweighs cache miss penalty."""
    # TODO (Step 4): handle same-root, unhealthy current_root, and cache-miss penalty check.
    raise NotImplementedError


def simulate_session(
    turns: list[TurnSpec],
    effort: str,
    tables: dict[str, list[DecisionRule]],
    models: dict[str, ModelSpec],
    health: dict[str, bool],
    workers,
) -> tuple[list[str], SessionStats]:
    """Simulate a multi-turn coding session with cache-aware root pinning."""
    # TODO (Step 5): loop through turns, manage current_root and cache_warm, run single or
    # cascade plans, and accumulate SessionStats.
    raise NotImplementedError
