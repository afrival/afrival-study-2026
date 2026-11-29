"""Minimal, deterministic stdlib-only Markdown-to-HTML renderer for the Part 2 essay and working paper.

Supports:
- ATX headings with optional {#id} and {.unnumbered} attributes (and optional section numbering)
- Unordered (- ) and ordered (1. ) lists
- Footnote definitions ([^key]: ...) and inline references ([^key])
- Inline citations ([@k1; @k2] or [@k1]) converted to <span class="citation" data-cites="..."></span>
- Inline links [text](url), **bold**, *italic*, `code`, ^superscript^, ~subscript~
- Typographic smart quotes and apostrophes outside HTML tags and <code> spans
- Passthrough markers [[FIG:...]], [[TABLE:...]], [[PULL:...]], [[GAPS]], [[STRIP]], [[REFS]]
"""
from __future__ import annotations

import html
import re


def _smart_quotes(text: str) -> str:
    """Apply clean typographic quotes outside HTML tags and <code>...</code> spans."""
    parts = re.split(r"(<code\b[^>]*>.*?</code>|<[^>]+>)", text, flags=re.S)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(part)
            continue
        # Preserve escaped characters temporarily
        p = part.replace(r"\*", "&#42;")
        # Double quotes
        p = re.sub(r'(^|[\s(\[—–/])"', "\\1\u201c", p)
        p = p.replace('"', "\u201d")
        # Single quotes / apostrophes
        p = re.sub(r"(^|[\s(\[—–/])'", "\\1\u2018", p)
        p = p.replace("'", "\u2019")
        p = p.replace("&#42;", "*")
        out.append(p)
    return "".join(out)


def _inline(text: str, fn_order: list[str] | None = None) -> str:
    # Protect inline code first
    codes: list[str] = []

    def _stash_code(m: re.Match[str]) -> str:
        idx = len(codes)
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{idx}\x00"

    t = re.sub(r"`([^`]+)`", _stash_code, text)

    # Protect escaped asterisks before bold/italic
    t = t.replace(r"\*", "\x00AST\x00")

    # Inline citations [@key] or [@a; @b]
    def _cite(m: re.Match[str]) -> str:
        keys = [k.strip().lstrip("@") for k in re.split(r"[;,\s]+", m.group(1)) if k.strip()]
        return f'<span class="citation" data-cites="{" ".join(keys)}"></span>'

    t = re.sub(r"\[(@[^\]]+)\]", _cite, t)

    # Footnote references [^key]
    if fn_order is not None:
        def _fnref(m: re.Match[str]) -> str:
            key = m.group(1)
            if key not in fn_order:
                fn_order.append(key)
            n = fn_order.index(key) + 1
            return f'<a href="#fn{n}" class="footnote-ref" id="fnref{n}" role="doc-noteref"><sup>{n}</sup></a>'

        t = re.sub(r"\[\^([A-Za-z0-9_-]+)\]", _fnref, t)

    # Links [label](url)
    t = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>',
        t,
    )

    # Bold then italic
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)

    # Superscript ^...^ and subscript ~...~
    t = re.sub(r"\^([^^\s]+)\^", r"<sup>\1</sup>", t)
    t = re.sub(r"~([^~\s]+)~", r"<sub>\1</sub>", t)

    t = t.replace("\x00AST\x00", "*")
    t = _smart_quotes(t)

    for idx, code_html in enumerate(codes):
        t = t.replace(f"\x00CODE{idx}\x00", code_html)
    return t


def _parse_heading(raw: str) -> tuple[str, str, bool]:
    """Return (text, id, unnumbered) from heading body."""
    hid = ""
    unnumbered = False
    m = re.search(r"\s*\{([^}]+)\}\s*$", raw)
    if m:
        attrs = m.group(1)
        raw = raw[: m.start()].strip()
        idm = re.search(r"#([A-Za-z0-9_-]+)", attrs)
        if idm:
            hid = idm.group(1)
        if ".unnumbered" in attrs:
            unnumbered = True
    return raw.strip(), hid, unnumbered


def render_markdown(md: str, *, number_sections: bool = False) -> tuple[str, list[tuple[int, str]]]:
    """Render Markdown to HTML and return (html, list_of_(note_num, note_html))."""
    fn_defs: dict[str, str] = {}
    body_lines: list[str] = []
    for ln in md.splitlines():
        fm = re.match(r"^\[\^([A-Za-z0-9_-]+)\]:\s*(.*)$", ln)
        if fm:
            fn_defs[fm.group(1)] = fm.group(2).strip()
        else:
            body_lines.append(ln)

    fn_order: list[str] = []
    out: list[str] = []
    h1_num = 0
    h2_num = 0

    i = 0
    n = len(body_lines)
    while i < n:
        ln = body_lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue

        # Headings
        hm = re.match(r"^(#{1,3})\s+(.*)$", s)
        if hm:
            lvl = len(hm.group(1))
            htxt, hid, unnum = _parse_heading(hm.group(2))
            num_span = ""
            if number_sections and not unnum:
                if lvl == 1:
                    h1_num += 1
                    h2_num = 0
                    num_span = f'<span class="header-section-number">{h1_num}</span> '
                elif lvl == 2:
                    h2_num += 1
                    num_span = f'<span class="header-section-number">{h1_num}.{h2_num}</span> '
            id_attr = f' id="{hid}"' if hid else ""
            out.append(f"<h{lvl}{id_attr}>{num_span}{_inline(htxt, fn_order)}</h{lvl}>")
            i += 1
            continue

        # Unordered list
        if s.startswith("- "):
            items = []
            while i < n and body_lines[i].strip().startswith("- "):
                items.append(f"<li>{_inline(body_lines[i].strip()[2:].strip(), fn_order)}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", s):
            items = []
            while i < n and re.match(r"^\d+\.\s+", body_lines[i].strip()):
                item_txt = re.sub(r"^\d+\.\s+", "", body_lines[i].strip())
                items.append(f"<li>{_inline(item_txt, fn_order)}</li>")
                i += 1
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        # Marker line on its own
        if re.match(r"^\[\[[A-Z0-9_]+(?::.+)?\]\]$", s):
            out.append(f"<p>{s}</p>")
            i += 1
            continue

        # Paragraph (collect contiguous non-blank lines)
        para = [s]
        i += 1
        while i < n:
            nxt = body_lines[i].strip()
            if not nxt or nxt.startswith("#") or nxt.startswith("- ") or re.match(r"^\d+\.\s+", nxt) or re.match(r"^\[\[[A-Z0-9_]+(?::.+)?\]\]$", nxt):
                break
            para.append(nxt)
            i += 1
        out.append(f"<p>{_inline(' '.join(para), fn_order)}</p>")

    notes_rendered = [(idx + 1, _inline(fn_defs[k], None)) for idx, k in enumerate(fn_order) if k in fn_defs]
    return "\n".join(out), notes_rendered


def count_words(md: str) -> int:
    """Count prose words cleanly, excluding marker tags and URLs."""
    t = re.sub(r"\[\[(FIG|TABLE|GAPS|STRIP|REFS)[^\]]*\]\]", " ", md)
    t = re.sub(r"\[\[PULL:(.+?)\]\]", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"\[@[^\]]+\]", " ", t)
    t = re.sub(r"\[\^[^\]]+\]:?", " ", t)
    t = re.sub(r"\{[#.][^}]+\}", " ", t)
    t = re.sub(r"[#*_`~^]", " ", t)
    return len(t.split())
