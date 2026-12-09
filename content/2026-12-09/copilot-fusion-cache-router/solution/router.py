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
    hist_rate = model.cached_per_m if cache_warm else model.input_per_m
    return (
        (history_tokens / 1_000_000) * hist_rate
        + (new_tokens / 1_000_000) * model.input_per_m
        + (output_tokens / 1_000_000) * model.output_per_m
    )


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
    draft_answer, draft_tokens = workers.draft(draft_model, turn)
    cost = turn_cost(history_tokens, turn.new_tokens, draft_tokens, cache_warm, draft_model)

    score, judge_tokens = workers.judge(judge_model, turn, draft_answer)
    cost += turn_cost(0, turn.new_tokens + draft_tokens, judge_tokens, False, judge_model)

    if score >= 3:
        return draft_answer, cost, False

    repaired_answer, repair_tokens = workers.repair(strong_model, turn, draft_answer)
    cost += turn_cost(history_tokens, turn.new_tokens + draft_tokens, repair_tokens, False, strong_model)
    return repaired_answer, cost, True


def select_plan(
    turn: TurnSpec,
    effort: str,
    tables: dict[str, list[DecisionRule]],
    models: dict[str, ModelSpec],
    health: dict[str, bool],
) -> tuple[Plan, bool]:
    """Select the first matching decision-table plan, or fall back if unhealthy."""
    matched: Plan | None = None
    for rule in tables[effort]:
        if rule.min_complexity <= turn.complexity and (not rule.require_verifiable or turn.verifiable):
            matched = rule.plan
            break
    if matched is None:
        raise ValueError(f"no decision rule matched turn {turn.turn_id} at effort={effort}")

    needed = [m for m in (matched.root, matched.judge, matched.strong) if m is not None]
    if all(health.get(m, True) for m in needed):
        return matched, False

    healthy_models = [m for m in models.values() if health.get(m.name, True)]
    if not healthy_models:
        raise RuntimeError("no healthy models available")
    w = EFFORT_COST_WEIGHT[effort]
    best = min(healthy_models, key=lambda m: (w * m.input_per_m - m.capability * 2.0, m.name))
    return Plan(pattern="single", root=best.name), True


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
    if candidate_root == current_root:
        return False
    if not health.get(current_root, True):
        return True
    if not cache_warm or history_tokens == 0:
        penalty = 0.0
    else:
        penalty = history_tokens * (models[candidate_root].input_per_m - models[current_root].cached_per_m) / 1_000_000
    return task_delta >= 0.4 and expected_gain > penalty


def simulate_session(
    turns: list[TurnSpec],
    effort: str,
    tables: dict[str, list[DecisionRule]],
    models: dict[str, ModelSpec],
    health: dict[str, bool],
    workers,
) -> tuple[list[str], SessionStats]:
    """Simulate a multi-turn coding session with cache-aware root pinning."""
    answers: list[str] = []
    stats = SessionStats()
    current_root: str | None = None
    cache_warm = False
    history_tokens = 0

    for turn in turns:
        plan, used_fallback = select_plan(turn, effort, tables, models, health)
        if used_fallback:
            stats.fallbacks += 1

        if current_root is None:
            current_root = plan.root
            turn_warm = False
        elif should_switch_root(
            current_root, plan.root, history_tokens, cache_warm,
            turn.task_delta, turn.expected_gain, health, models,
        ):
            current_root = plan.root
            stats.root_switches += 1
            turn_warm = False
        else:
            turn_warm = cache_warm

        root_model = models[current_root]
        stats.total_input_tokens += history_tokens + turn.new_tokens
        if turn_warm:
            stats.cached_input_tokens += history_tokens

        if plan.pattern == "cascade" and plan.judge and plan.strong:
            stats.cascades += 1
            ans, cost, escalated = run_cascade(
                turn, history_tokens, turn_warm,
                root_model, models[plan.judge], models[plan.strong], workers,
            )
            if escalated:
                stats.escalations += 1
        else:
            ans, out_toks = workers.draft(root_model, turn)
            cost = turn_cost(history_tokens, turn.new_tokens, out_toks, turn_warm, root_model)

        stats.total_cost += cost
        answers.append(ans)
        history_tokens += turn.new_tokens + turn.context_growth
        cache_warm = True

    return answers, stats
