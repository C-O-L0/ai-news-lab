# Copilot Fusion: cache-aware multi-model routing for coding agents

An hour-long coding agent session can easily trigger hundreds of model calls—most of them routine file reads, test runs, or small import fixes, punctuated by a few pivotal design or debugging turns. GitHub has made **Copilot Fusion** generally available across Copilot plans, introducing a turn-by-turn orchestrator that selects the workflow pattern, models, and reasoning effort per turn while defending prompt caches from mid-session invalidation.

## What happened

Previously previewed as Project HydraFusion, Copilot Fusion replaces single-model selection with three effort presets: **Standard** for quick edits and questions, **High** for day-to-day feature work and debugging, and **Max** for long, multi-step refactors and terminal tasks.

In GitHub's published evaluation on the independent Artificial Analysis Coding Agent Index v2.1 (which averages Terminal-Bench 4.1, FrontierCode-AA 2.0, and SWE-Atlas-QnA-AA), Copilot Fusion Max ranked first of 17 agents with an index score of 60 at **$4.13 per task** (7.7M tokens, 30 minutes). That is roughly one-third the cost of Claude Code running Opus 5.5 max ($12.61, score 58) and 88% cheaper than Fable 5.2 ($15.47, score 58). On Terminal-Bench 4.1 alone, GitHub reports a 71.2% resolution rate for Fusion Max.

## How it works

Rather than routing every turn to one model, Copilot Fusion picks a **plan**—a workflow shape plus a model and reasoning effort for each role:

- **Single:** One model handles the turn directly. Most conversational and routine turns stay here.
- **Cascade:** An efficient model drafts the change, and a read-only judge scores the output from 1 to 5. A score of 3 or higher accepts the draft; anything lower escalates to a stronger model to repair it.
- **Critique:** One model drafts, up to three critics from a different model family review the draft, and the original model revises.

Each effort preset ships as a versioned, ordered decision table validated at startup against known capability dimensions, thresholds, and models. Standard permits a small set of fast plans, whereas Max unlocks more than 150 plans across top models and reasoning tiers.

The subtle engineering problem in multi-model routing is **prompt-cache invalidation**. Inference providers cache processed conversation prefixes and bill cached input reads at roughly a tenth of the fresh input price. Switching a 100k-token session to a different model forces the new model to re-process and re-bill the entire conversation prefix. GitHub's early telemetry found that naive switching dropped full cache hits to about 1 in 10 turns, compared to nearly 9 in 10 for a solo model.

Copilot Fusion addresses this with three constraints:

1. **One root model owns the conversation.** Judges in a Cascade and critics in a Critique run as read-only sidecars that return feedback without taking over the main context prefix.
2. **Keep by default.** On follow-up turns, the router prefers the closest plan that preserves the active root model and workflow shape—an online change that reduced root-model switches from 52% to 37% of turns.
3. **Switch only when it pays.** Switching penalty scales with history length and cache warmth, so the router stays put unless recent messages signal a genuine shift (such as moving from a quick fix to a cross-cutting refactor). Together, these rules yielded a 95% cache hit rate on the Artificial Analysis benchmark.

Before executing any plan, Copilot Fusion also runs **health-aware checks** against user entitlements, endpoint availability, and live error rates. If any model in a multi-model plan is degraded, it logs the skip and falls back to a healthy single model chosen by a ranker balancing task requirements and cost.

```python
# Conceptual cache-aware routing guard on a follow-up turn
cache_penalty = history_tokens * (candidate.fresh_rate - current.cached_rate)
if current_healthy and not task_shifted_hard(turn) and expected_gain <= cache_penalty:
    keep_root(current)
```

## Why it matters

- **Workflows pay off only when outputs are verifiable.** GitHub found that on long, testable terminal tasks every Pareto-optimal configuration used a multi-model workflow, whereas on open-ended multi-turn chat no workflow beat a strong single model.
- **Cache economics dominate agent bills.** With agentic turns re-reading tens of thousands of context tokens every step, preserving KV-cache prefix locality often saves more money than picking a slightly cheaper per-token model.
- **Real skepticism remains.** Hacker News commenters noted that opaque routing can feel inconsistent when a smaller model stalls, that tool-calling and context-window differences across model families are hard to abstract, and that flat-rate subscriptions change how individuals weigh token savings.

In the project below, you will implement the core mechanics of Copilot Fusion: cached vs. uncached turn billing, a 1-to-5 Cascade judge loop, health-aware decision-table fallbacks, and root-model switch hysteresis.

## Sources

- GitHub Engineering blog, *Copilot Fusion: #1 among coding agents, at one-third the cost*: https://blog.github.com/ai-and-ml/copilot-fusion-1-among-coding-agents-at-one-third-the-cost/
- Hacker News discussion: https://news.ycombinator.com/item?id=50811663
