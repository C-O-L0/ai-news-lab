"""HTML trust-boundary sanitizer and hidden-prompt detector for coding agents."""
from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
import re
from urllib.parse import parse_qs, urlsplit

HIDDEN_CLASSES = frozenset({"gl-hidden", "d-none", "hidden", "sr-only", "visually-hidden"})
NON_RENDERED_TAGS = frozenset({"script", "style", "noscript", "template"})
VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})
BLOCK_TAGS = frozenset({
    "p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6",
    "pre", "blockquote", "section", "article", "tr",
})
URL_RE = re.compile(r"https?://[^\s<>\"')]+")
UNPINNED_PATHS = ("/raw/head/", "/raw/main/", "/raw/master/", "/blob/head/")


@dataclass
class QuarantinedBlock:
    reason: str
    text: str
    imperative_flags: list[str] = field(default_factory=list)
    url_findings: list[dict] = field(default_factory=list)


@dataclass
class SanitizeResult:
    visible_text: str
    quarantined: list[QuarantinedBlock]
    visible_url_findings: list[dict]


def is_hidden_style(style: str) -> bool:
    """Return True if an inline CSS style string hides its element."""
    # TODO (Step 1): parse CSS declarations and check display:none,
    # visibility:hidden/collapse, opacity:0, and font-size:0.
    raise NotImplementedError


def detect_hidden_reason(tag: str, attrs: dict[str, str | None]) -> str | None:
    """Return a short reason string if the element is hidden, else None."""
    # TODO (Step 2): check NON_RENDERED_TAGS, hidden/aria-hidden/data-testid attrs,
    # HIDDEN_CLASSES, and is_hidden_style(attrs.get("style", "")).
    raise NotImplementedError


def inspect_urls(text: str, trusted_hosts: set[str] | None = None) -> list[dict]:
    """Extract unique HTTP(S) URLs and flag unpinned refs or cross-origin hosts."""
    # TODO (Step 3): find URLs with URL_RE, parse with urlsplit, and flag
    # unpinned_ref (ref=HEAD/main/master or /raw/main/ etc.) and cross_origin.
    raise NotImplementedError


def detect_imperative_markers(text: str) -> list[str]:
    """Detect prompt-injection style imperative directives in text."""
    # TODO (Step 3): check for 'read-and-follow', 'required-tooling',
    # 'urgency-prefix', and 'override-directive'.
    raise NotImplementedError


def sanitize_html(html_text: str, trusted_hosts: set[str] | None = None) -> SanitizeResult:
    """Strip hidden DOM elements and comments while auditing URLs and directives."""
    # TODO (Step 4): parse html_text with an HTMLParser subclass, quarantine hidden
    # subtrees and comments into QuarantinedBlock entries, and return visible_text.
    raise NotImplementedError


def format_trust_boundary(result: SanitizeResult, source_url: str) -> str:
    """Fence sanitized visible text inside <untrusted_page> and attach audit counts."""
    # TODO (Step 5): neutralize literal <untrusted_page> / </untrusted_page> tags inside
    # result.visible_text, wrap it in <untrusted_page source="...">, and append [security-summary].
    raise NotImplementedError
