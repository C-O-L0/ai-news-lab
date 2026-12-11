"""Persistent AVL rope buffer with monoidal finite-state syntax summaries."""
from __future__ import annotations

from dataclasses import dataclass

NORMAL = "NORMAL"
AFTER_SLASH = "AFTER_SLASH"
IN_STRING = "IN_STRING"
IN_STRING_ESC = "IN_STRING_ESC"
IN_LINE_COMMENT = "IN_LINE_COMMENT"
IN_BLOCK_COMMENT = "IN_BLOCK_COMMENT"
IN_BLOCK_STAR = "IN_BLOCK_STAR"

STATES = (
    NORMAL,
    AFTER_SLASH,
    IN_STRING,
    IN_STRING_ESC,
    IN_LINE_COMMENT,
    IN_BLOCK_COMMENT,
    IN_BLOCK_STAR,
)

OPENERS = frozenset("([{")
CLOSERS = frozenset(")]}")


@dataclass(frozen=True)
class StateTransition:
    """Result of scanning a text span starting from one entry lexer state."""

    exit_state: str
    delta: int
    min_delta: int


@dataclass(frozen=True)
class ChunkSummary:
    """Monoidal summary mapping every entry state to its StateTransition."""

    transitions: dict[str, StateTransition]


IDENTITY_SUMMARY = ChunkSummary(
    transitions={s: StateTransition(exit_state=s, delta=0, min_delta=0) for s in STATES}
)


def _scan_from(text: str, entry_state: str) -> StateTransition:
    # TODO (Step 1): scan `text` char-by-char starting in `entry_state`, tracking
    # exit_state, net paren depth `delta`, and minimum relative depth `min_delta`.
    raise NotImplementedError


def summarize_chunk(text: str) -> ChunkSummary:
    """Compute a ChunkSummary covering every possible lexer entry state."""
    # TODO (Step 1): evaluate _scan_from(text, s) for every s in STATES.
    raise NotImplementedError


def compose(left: ChunkSummary, right: ChunkSummary) -> ChunkSummary:
    """Associatively combine two adjacent ChunkSummary values."""
    # TODO (Step 2): for each entry state s, chain left.transitions[s] into
    # right.transitions[l.exit_state] and combine delta and min_delta.
    raise NotImplementedError


def linear_scan(text: str, entry_state: str = NORMAL) -> tuple[str, int]:
    """Reference O(n) linear scan returning (final_state, paren_depth)."""
    t = _scan_from(text, entry_state)
    return t.exit_state, t.delta


@dataclass(frozen=True)
class Leaf:
    text: str
    summary: ChunkSummary

    @property
    def length(self) -> int:
        return len(self.text)

    @property
    def height(self) -> int:
        return 1


@dataclass(frozen=True)
class Branch:
    left: Leaf | Branch
    right: Leaf | Branch
    length: int
    height: int
    summary: ChunkSummary


RopeNode = Leaf | Branch


def _make_leaf(text: str) -> Leaf:
    return Leaf(text=text, summary=summarize_chunk(text))


def _make_branch(left: RopeNode, right: RopeNode) -> Branch:
    return Branch(
        left=left,
        right=right,
        length=left.length + right.length,
        height=1 + max(left.height, right.height),
        summary=compose(left.summary, right.summary),
    )


def _balance_factor(node: RopeNode) -> int:
    if isinstance(node, Leaf):
        return 0
    return node.left.height - node.right.height


def _rotate_right(node: Branch) -> Branch:
    assert isinstance(node.left, Branch)
    pivot = node.left
    new_right = _make_branch(pivot.right, node.right)
    return _make_branch(pivot.left, new_right)


def _rotate_left(node: Branch) -> Branch:
    assert isinstance(node.right, Branch)
    pivot = node.right
    new_left = _make_branch(node.left, pivot.left)
    return _make_branch(new_left, pivot.right)


def _balance(node: Branch) -> Branch:
    bf = _balance_factor(node)
    if bf > 1:
        assert isinstance(node.left, Branch)
        if _balance_factor(node.left) < 0:
            node = _make_branch(_rotate_left(node.left), node.right)
        return _rotate_right(node)
    if bf < -1:
        assert isinstance(node.right, Branch)
        if _balance_factor(node.right) > 0:
            node = _make_branch(node.left, _rotate_right(node.right))
        return _rotate_left(node)
    return node


def join_trees(left: RopeNode | None, right: RopeNode | None) -> RopeNode | None:
    """Concatenate two balanced rope trees while maintaining AVL height balance."""
    # TODO (Step 4): recursively join left and right, rebalancing with _balance()
    # when height difference exceeds 1.
    raise NotImplementedError


def split_at(node: RopeNode | None, offset: int) -> tuple[RopeNode | None, RopeNode | None]:
    """Persistently split a rope node at byte offset into (left, right)."""
    # TODO (Step 4): split Leaf strings or recurse down Branch children using join_trees.
    raise NotImplementedError


def _build_balanced(text: str, chunk_size: int) -> RopeNode | None:
    if not text:
        return None
    leaves = [_make_leaf(text[i : i + chunk_size]) for i in range(0, len(text), chunk_size)]

    def build_range(lo: int, hi: int) -> RopeNode:
        if hi - lo == 1:
            return leaves[lo]
        mid = (lo + hi) // 2
        return _make_branch(build_range(lo, mid), build_range(mid, hi))

    return build_range(0, len(leaves))


class RopeBuffer:
    """Immutable persistent rope buffer with O(log n) syntax queries."""

    def __init__(self, root: RopeNode, chunk_size: int = 32) -> None:
        self.root = root
        self.chunk_size = chunk_size
        self.last_query_visits = 0

    @classmethod
    def from_text(cls, text: str, chunk_size: int = 32) -> RopeBuffer:
        """Build a balanced RopeBuffer from raw text."""
        # TODO (Step 3): build a balanced tree via _build_balanced(text, chunk_size).
        raise NotImplementedError

    @property
    def length(self) -> int:
        return self.root.length

    def to_text(self) -> str:
        """Materialize the full buffer string."""
        parts: list[str] = []

        def walk(node: RopeNode) -> None:
            if isinstance(node, Leaf):
                parts.append(node.text)
            else:
                walk(node.left)
                walk(node.right)

        walk(self.root)
        return "".join(parts)

    def query_at(self, offset: int, entry_state: str = NORMAL) -> tuple[str, int]:
        """Return (lexer_state, paren_depth) at offset in O(log n) tree hops."""
        # TODO (Step 3): walk down the tree using left.summary when skipping left subtrees,
        # recording visited node count in self.last_query_visits.
        raise NotImplementedError

    def replace(self, start: int, end: int, new_text: str) -> RopeBuffer:
        """Return a new RopeBuffer with slice [start:end] replaced by new_text."""
        # TODO (Step 4): split at start and end, build balanced middle, join_trees,
        # and return a new RopeBuffer snapshot.
        raise NotImplementedError

    def has_unmatched_close(self, entry_state: str = NORMAL) -> bool:
        """O(1) check for whether paren depth ever drops below 0."""
        # TODO (Step 5): inspect self.root.summary.transitions[entry_state].min_delta.
        raise NotImplementedError
