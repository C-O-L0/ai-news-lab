# Harness engineering: why the system around a coding agent matters more than the prompt

Code is cheap, but human review time and model context windows are not. That observation is the starting point of **harness engineering**: instead of endlessly tweaking prompts, teams getting consistent results from coding agents focus on the system wrapped around the model — repository docs, just-in-time context, fast validation commands, bounded feedback loops, and automated guardrails.

## What happened

In a playbook published by deepsense.ai (drawing on their work building HyperCode, a repository intelligence layer that won an OpenAI Codex hackathon), the authors lay out nine concrete patterns for making AI-assisted development predictable. The Hacker News discussion around it highlighted a related failure mode: when you ask coding agents to self-report problems they encounter while working, they often record nothing at all — unless the harness itself captures friction automatically at checkpoints.

## How it works

A **harness** is everything around the LLM that lets it work safely on a codebase:

1. **Repo as knowledge base (`AGENTS.md`).** An agent can read your code, but it cannot infer *why* an abstraction exists or which module is a legacy landmine. A short `AGENTS.md` at the repo root plus linked docs gives the model the same architectural context you'd give a new senior engineer.
2. **Just-in-time context loading.** Rather than dumping the whole repo into the prompt, the harness assembles only the files, tests, and past decisions relevant to the current task.
3. **Discoverable validation and closed feedback loops.** Provide a fast, shared command menu (tests, lint, typecheck) used by humans, agents, and CI alike. When the agent edits code, the harness runs validation, feeds the failure back, and lets the agent fix it — **with explicit retry limits** so it doesn't spin forever.
4. **Turn mistakes into guardrails.** Don't rely on the agent remembering to log its own struggles. Capture failures and repeated errors in the harness at checkpoints, then promote recurring issues into linters, tests, or `AGENTS.md` rules.

In code, the core validation loop looks like a small state machine:

```python
for attempt in range(1, max_retries + 1):
    patch = agent.propose(task, last_error)
    if patch in seen_patches:
        return Result(status="stuck", ...)   # break identical-retry loops early
    ok, error = validator(patch)
    if ok:
        return Result(status="passed", patch=patch, attempts=attempt)
    last_error = error
return Result(status="exhausted", ...)
```

## Why it matters

- **Model-agnostic leverage.** Models change every few months, but a clean validation contract (`AGENTS.md`, fast tests, retry budgets, structured error capture) keeps paying off across every model upgrade.
- **Bounded failure beats silent thrashing.** Without a retry budget and duplicate-patch detection, a stuck agent burns tokens repeating the same broken edit. Stopping early and surfacing the exact error trace saves both compute and reviewer patience.
- **Observability over self-reporting.** Capturing friction automatically in the harness gives you real data on what trips agents up (missing env vars, flaky tests, unclear APIs) so you can fix the repo once instead of re-explaining it every session.

In the mini project below, you'll build a tiny coding-agent harness in Python with context assembly, a bounded validation loop, stuck-loop detection, and automatic friction logging that recommends new guardrails when the same error repeats.

## Sources

- deepsense.ai, *Harness Engineering for Coding Agents: 9 Patterns for More Reliable AI-Assisted Development*: https://deepsense.ai/blog/harness-engineering-for-coding-agents-9-patterns-for-more-reliable-ai-assisted-development/
- Hacker News discussion: https://news.ycombinator.com/item?id=50805448
