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
    state = entry_state
    delta = 0
    min_delta = 0

    for ch in text:
        if state == AFTER_SLASH:
            if ch == "/":
                state = IN_LINE_COMMENT
                continue
            if ch == "*":
                state = IN_BLOCK_COMMENT
                continue
            state = NORMAL

        if state == NORMAL:
            if ch in OPENERS:
                delta += 1
            elif ch in CLOSERS:
                delta -= 1
                if delta < min_delta:
                    min_delta = delta
            elif ch == '"':
                state = IN_STRING
            elif ch == "/":
                state = AFTER_SLASH
        elif state == IN_STRING:
            if ch == "\\":
                state = IN_STRING_ESC
            elif ch == '"':
                state = NORMAL
        elif state == IN_STRING_ESC:
            state = IN_STRING
        elif state == IN_LINE_COMMENT:
            if ch == "\n":
                state = NORMAL
        elif state == IN_BLOCK_COMMENT:
            if ch == "*":
                state = IN_BLOCK_STAR
        elif state == IN_BLOCK_STAR:
            if ch == "/":
                state = NORMAL
            elif ch != "*":
                state = IN_BLOCK_COMMENT

    return StateTransition(exit_state=state, delta=delta, min_delta=min_delta)


def summarize_chunk(text: str) -> ChunkSummary:
    """Compute a ChunkSummary covering every possible lexer entry state."""
    return ChunkSummary(transitions={s: _scan_from(text, s) for s in STATES})


def compose(left: ChunkSummary, right: ChunkSummary) -> ChunkSummary:
    """Associatively combine two adjacent ChunkSummary values."""
    merged: dict[str, StateTransition] = {}
    for s in STATES:
        l = left.transitions[s]
        r = right.transitions[l.exit_state]
        merged[s] = StateTransition(
            exit_state=r.exit_state,
            delta=l.delta + r.delta,
            min_delta=min(l.min_delta, l.delta + r.min_delta),
        )
    return ChunkSummary(transitions=merged)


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
    if left is None:
        return right
    if right is None:
        return left
    if left.height > right.height + 1:
        assert isinstance(left, Branch)
        return _balance(_make_branch(left.left, join_trees(left.right, right)))  # type: ignore[arg-type]
    if right.height > left.height + 1:
        assert isinstance(right, Branch)
        return _balance(_make_branch(join_trees(left, right.left), right.right))  # type: ignore[arg-type]
    return _make_branch(left, right)


def split_at(node: RopeNode | None, offset: int) -> tuple[RopeNode | None, RopeNode | None]:
    """Persistently split a rope node at byte offset into (left, right)."""
    if node is None:
        return None, None
    if offset <= 0:
        return None, node
    if offset >= node.length:
        return node, None
    if isinstance(node, Leaf):
        return _make_leaf(node.text[:offset]), _make_leaf(node.text[offset:])
    if offset <= node.left.length:
        ll, lr = split_at(node.left, offset)
        return ll, join_trees(lr, node.right)
    rl, rr = split_at(node.right, offset - node.left.length)
    return join_trees(node.left, rl), rr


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
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        root = _build_balanced(text, chunk_size) or _make_leaf("")
        return cls(root=root, chunk_size=chunk_size)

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
        offset = max(0, min(offset, self.length))
        state = entry_state
        depth = 0
        visits = 0
        node: RopeNode = self.root
        rem = offset

        while isinstance(node, Branch):
            visits += 1
            if rem == 0:
                self.last_query_visits = visits
                return state, depth
            if rem < node.left.length:
                node = node.left
            elif rem == node.left.length:
                t = node.left.summary.transitions[state]
                self.last_query_visits = visits
                return t.exit_state, depth + t.delta
            else:
                t = node.left.summary.transitions[state]
                state = t.exit_state
                depth += t.delta
                rem -= node.left.length
                node = node.right

        visits += 1
        self.last_query_visits = visits
        t = _scan_from(node.text[:rem], state)
        return t.exit_state, depth + t.delta

    def replace(self, start: int, end: int, new_text: str) -> RopeBuffer:
        """Return a new RopeBuffer with slice [start:end] replaced by new_text."""
        start = max(0, min(start, self.length))
        end = max(start, min(end, self.length))
        left, rest = split_at(self.root, start)
        _, right = split_at(rest, end - start)
        mid = _build_balanced(new_text, self.chunk_size)
        new_root = join_trees(join_trees(left, mid), right) or _make_leaf("")
        return RopeBuffer(root=new_root, chunk_size=self.chunk_size)

    def has_unmatched_close(self, entry_state: str = NORMAL) -> bool:
        """O(1) check for whether paren depth ever drops below 0."""
        return self.root.summary.transitions[entry_state].min_delta < 0
