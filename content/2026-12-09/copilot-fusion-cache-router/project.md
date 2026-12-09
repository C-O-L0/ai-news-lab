# Build a cache-aware coding-agent model router

## Goal

You will build a multi-model coding-agent router modeled on GitHub Copilot Fusion. You'll calculate cached vs. fresh token bills, implement the Cascade draft-judge-repair loop, enforce health-aware fallbacks over an ordered decision table, and guard prompt caches with root-model switch hysteresis across multi-turn sessions.

Work in `router.py` (pre-built models, pricing, decision tables, and sample sessions are in `sim_data.py`). Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Price cached and uncached turns
Implement `turn_cost(history_tokens, new_tokens, output_tokens, cache_warm, model)` in `router.py`:
- When `cache_warm` is `True`, `history_tokens` are billed at `model.cached_per_m` per million tokens; otherwise they are billed at `model.input_per_m` per million tokens.
- `new_tokens` are always billed at `model.input_per_m`, and `output_tokens` at `model.output_per_m`.
- Return the total cost in dollars as a `float`.

> Hint: Divide each token count by `1_000_000` before multiplying by its per-million rate.

### Step 2: Implement the Cascade workflow
Implement `run_cascade(turn, history_tokens, cache_warm, draft_model, judge_model, strong_model, workers)`:
- Call `workers.draft(draft_model, turn)` to get `(draft_answer, draft_tokens)` and charge it using `turn_cost(history_tokens, turn.new_tokens, draft_tokens, cache_warm, draft_model)`.
- Call `workers.judge(judge_model, turn, draft_answer)` to get `(score, judge_tokens)` (score is `1..5`). The read-only judge reads the turn plus draft uncached (`history_tokens=0, new_tokens=turn.new_tokens + draft_tokens, cache_warm=False`).
- If `score >= 3`, accept `draft_answer` and return `(draft_answer, total_cost, False)`.
- Otherwise escalate: call `workers.repair(strong_model, turn, draft_answer)` to get `(repaired_answer, repair_tokens)` and add `turn_cost(history_tokens, turn.new_tokens + draft_tokens, repair_tokens, False, strong_model)` to `total_cost`. Return `(repaired_answer, total_cost, True)`.

> Hint: Notice the judge is read-only and does not inherit the root model's conversation prefix, so its `history_tokens` is `0`.

### Step 3: Pick plans from the decision table with health-aware fallback
Implement `select_plan(turn, effort, tables, models, health)`:
- Walk `tables[effort]` in order and pick the first `DecisionRule` whose `min_complexity <= turn.complexity` and (`not rule.require_verifiable or turn.verifiable`).
- Check `health.get(m, True)` for every model name in the matched plan (`root`, `judge`, `strong`).
- If all models in the plan are healthy, return `(matched_plan, False)`.
- Otherwise fall back to a `Plan(pattern="single", root=best_healthy)` chosen from healthy models in `models.values()` that minimize `models_rank_cost` = `cost_weight * m.input_per_m - m.capability * 2.0` (where `cost_weight` is `3.0` for `"standard"`, `1.5` for `"high"`, and `0.5` for `"max"`), breaking ties by model name alphabetically. Raise `RuntimeError` if no model is healthy. Return `(fallback_plan, True)`.

> Hint: Compute `(cost_weight * m.input_per_m - m.capability * 2.0, m.name)` and take `min(...)` over healthy models.

### Step 4: Guard the prompt cache with switch hysteresis
Implement `should_switch_root(current_root, candidate_root, history_tokens, cache_warm, task_delta, expected_gain, health, models)`:
- If `candidate_root == current_root`, return `False`.
- If `not health.get(current_root, True)`, return `True` (must leave an unhealthy root).
- Compute the one-time cache-invalidation penalty of abandoning a warm prefix:
  - If `not cache_warm` or `history_tokens == 0`, `penalty = 0.0`.
  - Otherwise, `penalty = history_tokens * (models[candidate_root].input_per_m - models[current_root].cached_per_m) / 1_000_000`.
- Switch only if `task_delta >= 0.4` AND `expected_gain > penalty`.

> Hint: When `cache_warm` is `True`, keeping `current_root` lets the next turn read `history_tokens` at `cached_per_m` instead of paying `candidate_root.input_per_m`.

### Step 5: Simulate a multi-turn coding session
Implement `simulate_session(turns, effort, tables, models, health, workers)`:
- Track `current_root = None`, `cache_warm = False`, `history_tokens = 0`, and a `SessionStats` object.
- For each turn:
  1. Select `(plan, used_fallback)` via `select_plan`.
  2. If `current_root is None`, set `current_root = plan.root` and `turn_warm = False`. Otherwise call `should_switch_root` using `turn.task_delta` and `turn.expected_gain`; if `True`, switch `current_root = plan.root`, increment `stats.root_switches`, and set `turn_warm = False`; if `False`, keep `current_root` (if `plan.pattern == "single"`, adapt `plan` to use `current_root`) and set `turn_warm = cache_warm`.
  3. Execute `single` (call `workers.draft(current_root, turn)` and `turn_cost`) or `cascade` (`run_cascade` using `models[current_root]`, `models[plan.judge]`, `models[plan.strong]`), updating `stats.total_cost`, `stats.total_input_tokens`, `stats.cached_input_tokens`, `stats.cascades`, `stats.escalations`, and `stats.fallbacks`.
  4. Advance `history_tokens += turn.new_tokens + turn.context_growth` and set `cache_warm = True`.
- Return `(answers, stats)`.

> Hint: Only the root model's `history_tokens` count toward `stats.cached_input_tokens` (when `turn_warm` is `True`). Always add `history_tokens + turn.new_tokens` to `stats.total_input_tokens` for each root/draft call.

## Stretch goals
- Add the `"critique"` workflow pattern: one draft, three read-only critics from different families, and one revision pass on the root model.
- Sweep `task_delta` thresholds on long 30-turn sessions and plot total cost vs. cache hit rate.
- Add a token-budget cap that automatically downgrades effort from `"max"` to `"standard"` once spend passes 80% of the budget.
