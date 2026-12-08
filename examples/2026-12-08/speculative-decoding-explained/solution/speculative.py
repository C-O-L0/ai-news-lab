"""Greedy speculative decoding over toy models."""
from dataclasses import dataclass


@dataclass
class Stats:
    target_passes: int = 0   # number of verify() calls (one big-model forward pass each)
    drafted: int = 0         # total tokens proposed by the draft model
    accepted: int = 0        # drafted tokens the target agreed with

    @property
    def acceptance_rate(self):
        return self.accepted / self.drafted if self.drafted else 0.0


def greedy_generate(target, prompt, n):
    """Baseline: plain greedy decoding, one target pass per token."""
    ctx = list(prompt)
    for _ in range(n):
        ctx.append(greedy_next(target, ctx))
    return ctx[len(prompt):]


def greedy_next(model, context):
    """Most likely next token; ties broken alphabetically."""
    probs = model(tuple(context))
    return max(sorted(probs), key=probs.get)


def draft_tokens(draft, context, k):
    """Greedily propose k tokens with the draft model."""
    ctx = list(context)
    out = []
    for _ in range(k):
        tok = greedy_next(draft, ctx)
        out.append(tok)
        ctx.append(tok)
    return out


def verify(target, context, drafted):
    """Return (accepted_prefix, next_token) as chosen by the target model."""
    ctx = list(context)
    accepted = []
    for tok in drafted:
        want = greedy_next(target, ctx)
        if want != tok:
            return accepted, want
        accepted.append(tok)
        ctx.append(tok)
    return accepted, greedy_next(target, ctx)


def speculative_generate(target, draft, prompt, n, k=4):
    """Generate n tokens; output must equal greedy_generate(target, prompt, n)."""
    out = list(prompt)
    stats = Stats()
    while len(out) - len(prompt) < n:
        drafted = draft_tokens(draft, out, k)
        accepted, nxt = verify(target, out, drafted)
        stats.target_passes += 1
        stats.drafted += len(drafted)
        stats.accepted += len(accepted)
        out += accepted + [nxt]
    return out[len(prompt):len(prompt) + n], stats


def estimated_cost(stats, draft_cost):
    """Cost in units of one target pass."""
    return stats.target_passes + draft_cost * stats.drafted


def best_k(target, draft, prompt, n, draft_cost, ks=range(1, 9)):
    """Draft length with the lowest estimated cost (ties -> smaller k)."""
    return min((estimated_cost(speculative_generate(target, draft, prompt, n, k)[1], draft_cost), k)
               for k in ks)[1]
