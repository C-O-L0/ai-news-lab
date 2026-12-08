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
    # TODO (Step 1): call model(tuple(context)) and return the most likely token.
    raise NotImplementedError


def draft_tokens(draft, context, k):
    """Greedily propose k tokens with the draft model."""
    # TODO (Step 2): call greedy_next on the draft model k times, extending a copy of context.
    raise NotImplementedError


def verify(target, context, drafted):
    """Return (accepted_prefix, next_token) as chosen by the target model."""
    # TODO (Step 3): accept drafted tokens while the target agrees; return the target's
    # token at the first mismatch, or the bonus token if everything was accepted.
    raise NotImplementedError


def speculative_generate(target, draft, prompt, n, k=4):
    """Generate n tokens; output must equal greedy_generate(target, prompt, n)."""
    # TODO (Step 4): loop draft -> verify -> extend output, updating a Stats object.
    # Return (exactly n new tokens, stats).
    raise NotImplementedError


def estimated_cost(stats, draft_cost):
    """Cost in units of one target pass."""
    # TODO (Step 5): target_passes + draft_cost * drafted
    raise NotImplementedError


def best_k(target, draft, prompt, n, draft_cost, ks=range(1, 9)):
    """Draft length with the lowest estimated cost (ties -> smaller k)."""
    # TODO (Step 5): try every k in ks and return the cheapest.
    raise NotImplementedError
