"""Toy models, pricing, effort decision tables, and coding-session fixtures."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    name: str
    input_per_m: float
    cached_per_m: float
    output_per_m: float
    capability: float  # 0.0 .. 10.0


@dataclass(frozen=True)
class Plan:
    pattern: str  # "single" or "cascade"
    root: str
    judge: str | None = None
    strong: str | None = None


@dataclass(frozen=True)
class DecisionRule:
    min_complexity: int
    require_verifiable: bool
    plan: Plan


@dataclass(frozen=True)
class TurnSpec:
    turn_id: int
    complexity: int       # 1..10
    verifiable: bool      # True if tests/typecheck can judge the output
    new_tokens: int
    task_delta: float     # 0.0..1.0 measure of how much the task shifted
    expected_gain: float  # estimated dollar savings/value of switching root
    context_growth: int = 800
    draft_quality: int = 4  # 1..5 score a judge would assign to a fast draft


@dataclass
class SessionStats:
    total_cost: float = 0.0
    total_input_tokens: int = 0
    cached_input_tokens: int = 0
    root_switches: int = 0
    cascades: int = 0
    escalations: int = 0
    fallbacks: int = 0

    @property
    def cache_hit_rate(self) -> float:
        return self.cached_input_tokens / self.total_input_tokens if self.total_input_tokens else 0.0


DEFAULT_MODELS: dict[str, ModelSpec] = {
    "mini": ModelSpec("mini", input_per_m=0.40, cached_per_m=0.04, output_per_m=1.60, capability=5.5),
    "mid": ModelSpec("mid", input_per_m=1.50, cached_per_m=0.15, output_per_m=6.00, capability=7.8),
    "judge": ModelSpec("judge", input_per_m=0.50, cached_per_m=0.05, output_per_m=2.00, capability=6.5),
    "frontier": ModelSpec("frontier", input_per_m=10.00, cached_per_m=1.00, output_per_m=30.00, capability=9.8),
}

EFFORT_TABLES: dict[str, list[DecisionRule]] = {
    "standard": [
        DecisionRule(7, True, Plan("cascade", root="mini", judge="judge", strong="mid")),
        DecisionRule(1, False, Plan("single", root="mini")),
    ],
    "high": [
        DecisionRule(7, True, Plan("cascade", root="mid", judge="judge", strong="frontier")),
        DecisionRule(8, False, Plan("single", root="frontier")),
        DecisionRule(1, False, Plan("single", root="mid")),
    ],
    "max": [
        DecisionRule(5, True, Plan("cascade", root="mid", judge="judge", strong="frontier")),
        DecisionRule(7, False, Plan("single", root="frontier")),
        DecisionRule(1, False, Plan("single", root="mid")),
    ],
}


class ToyWorkers:
    """Deterministic worker backend for offline testing."""

    def draft(self, model: ModelSpec, turn: TurnSpec) -> tuple[str, int]:
        return f"draft:{model.name}:t{turn.turn_id}", 600

    def judge(self, model: ModelSpec, turn: TurnSpec, draft_answer: str) -> tuple[int, int]:
        # Higher-capability drafts get a +1 bump, capped at 5
        bump = 1 if turn.draft_quality < 5 and "mid" in draft_answer else 0
        return min(5, turn.draft_quality + bump), 120

    def repair(self, model: ModelSpec, turn: TurnSpec, draft_answer: str) -> tuple[str, int]:
        return f"repaired:{model.name}:t{turn.turn_id}", 900
