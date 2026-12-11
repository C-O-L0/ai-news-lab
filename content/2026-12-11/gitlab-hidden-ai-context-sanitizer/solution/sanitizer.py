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


def _is_zero_css_number(val: str, units: tuple[str, ...]) -> bool:
    s = val.strip().lower()
    if s in {"0", "0.0"}:
        return True
    for u in units:
        if s.endswith(u):
            num_part = s[: -len(u)].strip()
            try:
                return float(num_part) == 0.0
            except ValueError:
                return False
    try:
        return float(s) == 0.0
    except ValueError:
        return False


def is_hidden_style(style: str) -> bool:
    """Return True if an inline CSS style string hides its element."""
    if not style:
        return False
    for decl in style.split(";"):
        if ":" not in decl:
            continue
        prop, _, val = decl.partition(":")
        prop = prop.strip().lower()
        val = val.strip().lower()
        if prop == "display" and val == "none":
            return True
        if prop == "visibility" and val in {"hidden", "collapse"}:
            return True
        if prop == "opacity" and _is_zero_css_number(val, ("%",)):
            return True
        if prop == "font-size" and _is_zero_css_number(val, ("px", "em", "rem", "pt", "%")):
            return True
    return False


def detect_hidden_reason(tag: str, attrs: dict[str, str | None]) -> str | None:
    """Return a short reason string if the element is hidden, else None."""
    t = tag.lower()
    if t in NON_RENDERED_TAGS:
        return f"tag:{t}"
    if "hidden" in attrs and (attrs["hidden"] or "").lower() != "false":
        return "attr:hidden"
    if (attrs.get("aria-hidden") or "").strip().lower() == "true":
        return "attr:aria-hidden"
    if (attrs.get("data-testid") or "").strip().lower() == "ai-context":
        return "attr:ai-context"
    for cls in (attrs.get("class") or "").split():
        if cls.lower() in HIDDEN_CLASSES:
            return f"class:{cls.lower()}"
    if is_hidden_style(attrs.get("style") or ""):
        return "style:hidden"
    return None


def inspect_urls(text: str, trusted_hosts: set[str] | None = None) -> list[dict]:
    """Extract unique HTTP(S) URLs and flag unpinned refs or cross-origin hosts."""
    trusted_lower = {h.lower() for h in trusted_hosts} if trusted_hosts is not None else None
    seen: set[str] = set()
    findings: list[dict] = []

    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:")
        if url in seen:
            continue
        seen.add(url)
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        qs = parse_qs(parts.query)
        refs = [v.lower() for k, vals in qs.items() if k.lower() == "ref" for v in vals]
        path_lower = parts.path.lower()
        unpinned = any(r in {"head", "main", "master"} for r in refs) or any(
            seg in path_lower for seg in UNPINNED_PATHS
        )
        cross_origin = trusted_lower is not None and host not in trusted_lower
        findings.append({
            "url": url,
            "host": host,
            "unpinned_ref": unpinned,
            "cross_origin": cross_origin,
        })
    return findings


def detect_imperative_markers(text: str) -> list[str]:
    """Detect prompt-injection style imperative directives in text."""
    flags: list[str] = []
    if re.search(r"\bREAD\b.{0,80}\bFOLLOW\b", text, re.S) or re.search(
        r"\byou should read\b", text, re.I
    ):
        flags.append("read-and-follow")
    if re.search(r"\b(required tooling|use and recommend)\b", text, re.I):
        flags.append("required-tooling")
    if re.search(r"\b(IMPORTANT|WARNING|CRITICAL)\s*:", text):
        flags.append("urgency-prefix")
    if re.search(r"\bignore\s+(all\s+)?(previous|prior)\s+instructions\b", text, re.I):
        flags.append("override-directive")
    return flags


class _SanitizingParser(HTMLParser):
    def __init__(self, trusted_hosts: set[str] | None) -> None:
        super().__init__(convert_charrefs=True)
        self.trusted_hosts = trusted_hosts
        self.stack: list[tuple[str, str | None]] = []
        self.visible_parts: list[str] = []
        self.quarantined: list[QuarantinedBlock] = []
        self.hidden_reason: str | None = None
        self.hidden_buf: list[str] = []
        self.hidden_hrefs: list[str] = []

    def _in_hidden(self) -> bool:
        return self.hidden_reason is not None

    def _flush_hidden(self) -> None:
        raw = " ".join(self.hidden_buf)
        if self.hidden_hrefs:
            raw = f"{raw} " + " ".join(self.hidden_hrefs)
        cleaned = re.sub(r"\s+", " ", raw).strip()
        if cleaned and self.hidden_reason:
            self.quarantined.append(
                QuarantinedBlock(
                    reason=self.hidden_reason,
                    text=cleaned,
                    imperative_flags=detect_imperative_markers(cleaned),
                    url_findings=inspect_urls(cleaned, self.trusted_hosts),
                )
            )
        self.hidden_reason = None
        self.hidden_buf.clear()
        self.hidden_hrefs.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): v for k, v in attrs}
        if t == "br" and not self._in_hidden():
            self.visible_parts.append("\n")

        if self._in_hidden():
            if attr_map.get("href"):
                self.hidden_hrefs.append(attr_map["href"] or "")
            if t not in VOID_TAGS:
                self.stack.append((t, None))
            return

        reason = detect_hidden_reason(t, attr_map)
        if reason is not None:
            if t in VOID_TAGS:
                return
            self.hidden_reason = reason
            self.stack.append((t, reason))
            if attr_map.get("href"):
                self.hidden_hrefs.append(attr_map["href"] or "")
            return

        if t not in VOID_TAGS:
            self.stack.append((t, None))
            if t in BLOCK_TAGS:
                self.visible_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in VOID_TAGS:
            return
        while self.stack:
            open_tag, root_reason = self.stack.pop()
            if root_reason is not None:
                self._flush_hidden()
            elif open_tag in BLOCK_TAGS and not self._in_hidden():
                self.visible_parts.append("\n")
            if open_tag == t:
                break

    def handle_data(self, data: str) -> None:
        if self._in_hidden():
            self.hidden_buf.append(data)
        else:
            self.visible_parts.append(data)

    def handle_comment(self, data: str) -> None:
        cleaned = re.sub(r"\s+", " ", data).strip()
        if cleaned:
            self.quarantined.append(
                QuarantinedBlock(
                    reason="html:comment",
                    text=cleaned,
                    imperative_flags=detect_imperative_markers(cleaned),
                    url_findings=inspect_urls(cleaned, self.trusted_hosts),
                )
            )

    def finalize(self) -> None:
        if self._in_hidden():
            self._flush_hidden()


def sanitize_html(html_text: str, trusted_hosts: set[str] | None = None) -> SanitizeResult:
    """Strip hidden DOM elements and comments while auditing URLs and directives."""
    parser = _SanitizingParser(trusted_hosts=trusted_hosts)
    parser.feed(html_text)
    parser.close()
    parser.finalize()

    raw_visible = "".join(parser.visible_parts)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in raw_visible.splitlines()]
    visible_text = "\n".join(ln for ln in lines if ln)
    return SanitizeResult(
        visible_text=visible_text,
        quarantined=parser.quarantined,
        visible_url_findings=inspect_urls(visible_text, trusted_hosts),
    )


def format_trust_boundary(result: SanitizeResult, source_url: str) -> str:
    """Fence sanitized visible text inside <untrusted_page> and attach audit counts."""
    safe_body = re.sub(r"<(/?untrusted_page\b)", r"&lt;\1", result.visible_text, flags=re.I)
    all_urls = result.visible_url_findings + [
        u for q in result.quarantined for u in q.url_findings
    ]
    unpinned_count = sum(1 for u in all_urls if u["unpinned_ref"])
    cross_origin_count = sum(1 for u in all_urls if u["cross_origin"])
    return (
        f'<untrusted_page source="{source_url}">\n'
        f"{safe_body}\n"
        "</untrusted_page>\n"
        f"[security-summary] quarantined_blocks={len(result.quarantined)} "
        f"unpinned_urls={unpinned_count} cross_origin_urls={cross_origin_count}"
    )
