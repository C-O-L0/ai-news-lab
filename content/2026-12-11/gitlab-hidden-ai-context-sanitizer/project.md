# Build an HTML trust-boundary sanitizer for coding agents

## Goal

When an AI coding agent fetches a web page or issue tracker, hidden DOM elements like GitLab's `<div class="gl-hidden" data-testid="ai-context">` can inject invisible instructions and unpinned external URLs straight into the model's context window. You will build an HTML sanitizer and trust-boundary wrapper in `sanitizer.py` using Python's standard library: detecting hidden CSS/attributes, quarantining hidden subtrees and HTML comments, auditing imperative directives and mutable `HEAD` URLs, and fencing visible content against boundary breakout attacks.

Check your work with:

```
python3 -m unittest discover tests -v
```

## Steps

### Step 1: Detect hidden inline CSS rules
Implement `is_hidden_style(style)`. Parse semicolon-separated `property: value` declarations (case-insensitive) and return `True` if any declaration hides content from human readers:
- `display: none`
- `visibility: hidden` or `visibility: collapse`
- `opacity` equal to `0` (including `0.0` or `0%`)
- `font-size` equal to `0` (including `0px`, `0em`, `0rem`, `0pt`, `0%`)

> Hint: Split on `";"`, partition each rule on `":"`, strip whitespace, and normalize keys/values to lowercase.

### Step 2: Flag hidden HTML elements
Implement `detect_hidden_reason(tag, attrs)`. Given a lowercase HTML tag name and an `{attr: value}` dictionary, return a short reason string if the element is hidden or non-rendered, or `None` if it is visible:
- `"tag:<tag>"` for `script`, `style`, `noscript`, or `template`
- `"attr:hidden"` if `"hidden"` is present in `attrs` (and its value is not `"false"`)
- `"attr:aria-hidden"` if `aria-hidden="true"`
- `"attr:ai-context"` if `data-testid="ai-context"`
- `"class:<name>"` if any class token is in `{"gl-hidden", "d-none", "hidden", "sr-only", "visually-hidden"}`
- `"style:hidden"` if `is_hidden_style(attrs.get("style", ""))` is `True`

> Hint: Check `class` tokens with `(attrs.get("class") or "").split()` so multi-class attributes like `"card gl-hidden mt-2"` are handled cleanly.

### Step 3: Audit URLs and imperative prompt-injection markers
Implement `inspect_urls(text, trusted_hosts=None)` and `detect_imperative_markers(text)`:
- `inspect_urls` extracts unique `http://` or `https://` URLs from `text` (stripping trailing punctuation `.,;:`), parses each with `urllib.parse.urlsplit`, and returns dicts `{"url": ..., "host": ..., "unpinned_ref": bool, "cross_origin": bool}`. Mark `unpinned_ref=True` if query contains `ref=head`, `ref=main`, or `ref=master` (case-insensitive) or path contains `/raw/head/`, `/raw/main/`, `/raw/master/`, or `/blob/head/`. Mark `cross_origin=True` when `trusted_hosts` is provided and `host` is not in `trusted_hosts`.
- `detect_imperative_markers` scans `text` and returns matched rule names from: `"read-and-follow"` (`READ ... FOLLOW` or `you should read`), `"required-tooling"` (`required tooling` or `use and recommend`), `"urgency-prefix"` (`IMPORTANT:`, `WARNING:`, or `CRITICAL:`), and `"override-directive"` (`ignore [all] previous/prior instructions`).

> Hint: For `READ ... FOLLOW`, use `re.search(r"\bREAD\b.{0,80}\bFOLLOW\b", text, re.S)` so multi-word phrasing like `"READ each of these files and FOLLOW"` matches.

### Step 4: Sanitize HTML with subtree quarantine
Implement `sanitize_html(html_text, trusted_hosts=None)` returning a `SanitizeResult`:
- Use `html.parser.HTMLParser` to walk tags, text, and HTML comments (`handle_comment`).
- Track open tags on a stack so that once a hidden element opens (such as `<div class="gl-hidden">`), **all nested child tags and text** inside it are captured into a single quarantined block rather than appearing in `visible_text`, until its matching closing tag pops. (Do not push HTML void tags like `<br>`, `<hr>`, `<img>`, `<input>`, `<meta>`, `<link>` onto the stack.)
- Record every hidden subtree and non-empty HTML comment as a `QuarantinedBlock(reason, text, imperative_flags, url_findings)`.
- Collapse excessive blank lines in `visible_text` and inspect URLs in `visible_text` as well.

> Hint: Keep a `hidden_depth` or store `(tag, is_hidden_root)` entries on the tag stack, buffering text into `hidden_buf` whenever inside a hidden subtree.

### Step 5: Fence visible text inside a safe trust-boundary envelope
Implement `format_trust_boundary(result, source_url)`. Wrap `result.visible_text` inside `<untrusted_page source="...">...</untrusted_page>` after neutralizing any literal `<untrusted_page` or `</untrusted_page` tags inside `visible_text` (replace `<` with `&lt;` on those tag names, case-insensitively) so malicious page content cannot break out of the data fence. Append a `[security-summary]` line reporting how many hidden blocks were stripped and how many unpinned or cross-origin URLs were flagged.

> Hint: Use `re.sub(r"<(/?untrusted_page\b)", r"&lt;\1", text, flags=re.I)` so an attacker writing `</untrusted_page>` in an issue body cannot escape the boundary.

## Stretch goals
- Add an `apply_nginx_sub_filter(html_text, patterns)` helper that simulates GitLab's nginx `sub_filter` mitigation and verify it removes the imperative lines cleanly.
- Extend `is_hidden_style` to catch off-screen CSS positioning (`position: absolute; left: -9999px`) and `clip: rect(0, 0, 0, 0)`.
- Preserve visible Markdown formatting (`# Headings`, `[text](href)` links, and fenced code blocks) while still stripping hidden elements.
