"""Motor HTML5 real (``html.parser.HTMLParser``) para manipulação segura de DOM,
minificação segura de HTML/CSS, geração de ``sitemap.xml`` e página ``404.html``.
"""

from __future__ import annotations

import html as html_stdlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from xml.sax.saxutils import escape as xml_escape

VOID_HTML_ELEMENTS: frozenset[str] = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


@dataclass(frozen=True)
class ElementSpan:
    tag: str
    element_id: str
    start_offset: int
    start_tag_end: int
    inner_end: int
    end_offset: int


class _LineIndex:
    def __init__(self, text: str) -> None:
        self.text = text
        self.starts: list[int] = [0]
        for idx, ch in enumerate(text):
            if ch == "\n":
                self.starts.append(idx + 1)

    def offset(self, lineno: int, col: int) -> int:
        line_idx = lineno - 1
        if line_idx < 0:
            return 0
        if line_idx >= len(self.starts):
            return len(self.text)
        return self.starts[line_idx] + col


def _scan_tag_end(text: str, start_offset: int) -> int:
    in_quote: str | None = None
    n = len(text)
    idx = start_offset
    while idx < n:
        ch = text[idx]
        if in_quote is not None:
            if ch == in_quote:
                in_quote = None
        elif ch in {"'", '"'}:
            in_quote = ch
        elif ch == ">":
            return idx + 1
        idx += 1
    return n


@dataclass
class _OpenFrame:
    tag: str
    element_id: str | None
    start_offset: int
    start_tag_end: int


class _ElementSpanFinder(HTMLParser):
    def __init__(self, text: str, *, target_id: str, target_tag: str | None = None) -> None:
        super().__init__(convert_charrefs=False)
        self.text = text
        self.line_index = _LineIndex(text)
        self.target_id = target_id
        self.target_tag = target_tag.lower() if target_tag else None
        self.stack: list[_OpenFrame] = []
        self.found: ElementSpan | None = None

    def _matches(self, tag_lower: str, element_id: str | None) -> bool:
        if element_id != self.target_id:
            return False
        return self.target_tag is None or self.target_tag == tag_lower

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.found is not None:
            return
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        start_offset = self.line_index.offset(lineno, col)
        tag_end = _scan_tag_end(self.text, start_offset)
        elem_id = next((val for key, val in attrs if key.lower() == "id"), None)

        if tag_lower in VOID_HTML_ELEMENTS:
            if self._matches(tag_lower, elem_id):
                self.found = ElementSpan(
                    tag=tag_lower,
                    element_id=self.target_id,
                    start_offset=start_offset,
                    start_tag_end=tag_end,
                    inner_end=tag_end,
                    end_offset=tag_end,
                )
            return

        self.stack.append(
            _OpenFrame(
                tag=tag_lower,
                element_id=elem_id if self._matches(tag_lower, elem_id) else None,
                start_offset=start_offset,
                start_tag_end=tag_end,
            )
        )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.found is not None:
            return
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        start_offset = self.line_index.offset(lineno, col)
        tag_end = _scan_tag_end(self.text, start_offset)
        elem_id = next((val for key, val in attrs if key.lower() == "id"), None)
        if self._matches(tag_lower, elem_id):
            self.found = ElementSpan(
                tag=tag_lower,
                element_id=self.target_id,
                start_offset=start_offset,
                start_tag_end=tag_end,
                inner_end=tag_end,
                end_offset=tag_end,
            )

    def handle_endtag(self, tag: str) -> None:
        if self.found is not None:
            return
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        end_tag_start = self.line_index.offset(lineno, col)
        end_tag_end = _scan_tag_end(self.text, end_tag_start)

        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx].tag == tag_lower:
                popped = self.stack[idx:]
                del self.stack[idx:]
                for pos, frame in enumerate(popped):
                    if frame.element_id is not None:
                        self.found = ElementSpan(
                            tag=frame.tag,
                            element_id=frame.element_id,
                            start_offset=frame.start_offset,
                            start_tag_end=frame.start_tag_end,
                            inner_end=end_tag_start,
                            end_offset=end_tag_end if pos == 0 else end_tag_start,
                        )
                        return
                return


class _MultiElementSpanFinder(HTMLParser):
    def __init__(
        self,
        text: str,
        *,
        target_ids: frozenset[str],
        target_tag: str | None = None,
    ) -> None:
        super().__init__(convert_charrefs=False)
        self.text = text
        self.line_index = _LineIndex(text)
        self.target_ids = target_ids
        self.target_tag = target_tag.lower() if target_tag else None
        self.stack: list[_OpenFrame] = []
        self.spans: list[ElementSpan] = []

    def _matches(self, tag_lower: str, elem_id: str | None) -> bool:
        if elem_id is None or elem_id not in self.target_ids:
            return False
        return self.target_tag is None or self.target_tag == tag_lower

    def _inside_active_target(self) -> bool:
        return any(frame.element_id is not None for frame in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        start_offset = self.line_index.offset(lineno, col)
        tag_end = _scan_tag_end(self.text, start_offset)
        elem_id = next((val for key, val in attrs if key.lower() == "id"), None)
        matched = not self._inside_active_target() and self._matches(tag_lower, elem_id)

        if tag_lower in VOID_HTML_ELEMENTS:
            if matched and elem_id is not None:
                self.spans.append(
                    ElementSpan(
                        tag=tag_lower,
                        element_id=elem_id,
                        start_offset=start_offset,
                        start_tag_end=tag_end,
                        inner_end=tag_end,
                        end_offset=tag_end,
                    )
                )
            return

        self.stack.append(
            _OpenFrame(
                tag=tag_lower,
                element_id=elem_id if matched else None,
                start_offset=start_offset,
                start_tag_end=tag_end,
            )
        )

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        start_offset = self.line_index.offset(lineno, col)
        tag_end = _scan_tag_end(self.text, start_offset)
        elem_id = next((val for key, val in attrs if key.lower() == "id"), None)
        if not self._inside_active_target() and self._matches(tag_lower, elem_id):
            assert elem_id is not None
            self.spans.append(
                ElementSpan(
                    tag=tag_lower,
                    element_id=elem_id,
                    start_offset=start_offset,
                    start_tag_end=tag_end,
                    inner_end=tag_end,
                    end_offset=tag_end,
                )
            )

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        lineno, col = self.getpos()
        end_tag_start = self.line_index.offset(lineno, col)
        end_tag_end = _scan_tag_end(self.text, end_tag_start)

        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx].tag == tag_lower:
                popped = self.stack[idx:]
                del self.stack[idx:]
                for pos, frame in enumerate(popped):
                    if frame.element_id is not None:
                        self.spans.append(
                            ElementSpan(
                                tag=frame.tag,
                                element_id=frame.element_id,
                                start_offset=frame.start_offset,
                                start_tag_end=frame.start_tag_end,
                                inner_end=end_tag_start,
                                end_offset=end_tag_end if pos == 0 else end_tag_start,
                            )
                        )
                return


def find_element_span(
    html_text: str,
    *,
    element_id: str,
    tag: str | None = None,
) -> ElementSpan | None:
    parser = _ElementSpanFinder(html_text, target_id=element_id, target_tag=tag)
    parser.feed(html_text)
    parser.close()
    return parser.found


def remove_elements_by_id(
    html_text: str,
    element_ids: Sequence[str],
    *,
    tag: str | None = None,
) -> str:
    id_set = frozenset(elem_id for elem_id in element_ids if elem_id)
    if not id_set:
        return html_text
    finder = _MultiElementSpanFinder(html_text, target_ids=id_set, target_tag=tag)
    finder.feed(html_text)
    finder.close()
    if not finder.spans:
        return html_text
    parts: list[str] = []
    cursor = 0
    for span in sorted(finder.spans, key=lambda s: s.start_offset):
        if span.start_offset < cursor:
            continue
        parts.append(html_text[cursor : span.start_offset])
        cursor = span.end_offset
    parts.append(html_text[cursor:])
    return "".join(parts)


def _strip_hidden_attribute_from_open_tag(open_tag: str) -> str:
    inner_end = len(open_tag) - (2 if open_tag.endswith("/>") else 1)
    suffix = open_tag[inner_end:]
    pos = 1
    while pos < inner_end and not open_tag[pos].isspace():
        pos += 1
    out: list[str] = [open_tag[:pos]]

    while pos < inner_end:
        ws_start = pos
        while pos < inner_end and open_tag[pos].isspace():
            pos += 1
        if pos >= inner_end:
            break
        tok_start = pos
        name_end = pos
        while name_end < inner_end and not (
            open_tag[name_end].isspace() or open_tag[name_end] == "="
        ):
            name_end += 1
        attr_name = open_tag[tok_start:name_end]
        pos = name_end
        while pos < inner_end and open_tag[pos].isspace():
            pos += 1
        if pos < inner_end and open_tag[pos] == "=":
            pos += 1
            while pos < inner_end and open_tag[pos].isspace():
                pos += 1
            if pos < inner_end and open_tag[pos] in {"'", '"'}:
                quote_char = open_tag[pos]
                pos += 1
                while pos < inner_end and open_tag[pos] != quote_char:
                    pos += 1
                if pos < inner_end:
                    pos += 1
            else:
                while pos < inner_end and not open_tag[pos].isspace():
                    pos += 1
        else:
            pos = name_end

        if attr_name.lower() == "hidden":
            continue
        out.append(open_tag[ws_start:pos])

    if suffix == "/>" and not out[-1].endswith(" "):
        return "".join(out) + " " + suffix
    return "".join(out) + suffix


def set_element_hidden(
    html_text: str,
    element_id: str,
    *,
    hidden: bool,
    tag: str | None = None,
) -> str:
    span = find_element_span(html_text, element_id=element_id, tag=tag)
    if span is None:
        return html_text
    open_tag = html_text[span.start_offset : span.start_tag_end]
    cleaned_open_tag = _strip_hidden_attribute_from_open_tag(open_tag)
    if hidden:
        if cleaned_open_tag.endswith("/>"):
            new_open_tag = cleaned_open_tag[:-2].rstrip() + " hidden />"
        else:
            new_open_tag = cleaned_open_tag[:-1].rstrip() + " hidden>"
    else:
        new_open_tag = cleaned_open_tag
    return html_text[: span.start_offset] + new_open_tag + html_text[span.start_tag_end :]


def replace_element_inner_html(
    html_text: str,
    element_id: str,
    new_inner_html: str,
    *,
    tag: str | None = None,
) -> str:
    span = find_element_span(html_text, element_id=element_id, tag=tag)
    if span is None:
        return html_text
    return html_text[: span.start_tag_end] + new_inner_html + html_text[span.inner_end :]


def insert_after_element(
    html_text: str,
    element_id: str,
    snippet: str,
    *,
    tag: str | None = None,
) -> str:
    span = find_element_span(html_text, element_id=element_id, tag=tag)
    if span is None:
        return html_text
    return html_text[: span.end_offset] + snippet + html_text[span.end_offset :]


def rewrite_relative_asset_urls(
    html_text: str,
    *,
    prefix: str = "../",
    exact_rel_files: Sequence[str] = ("llms.txt", "llms-full.txt", "manifest.webmanifest"),
) -> str:
    attr_re = re.compile(r'((?:href|src|content)=["\'])\./', re.IGNORECASE)
    out = attr_re.sub(rf"\1{prefix}", html_text)
    for rel_file in exact_rel_files:
        escaped = re.escape(rel_file)
        file_re = re.compile(rf'(href=["\']){escaped}(["\'])', re.IGNORECASE)
        out = file_re.sub(rf"\1{prefix}{rel_file}\2", out)
    return out


class _BalancedTagChecker(HTMLParser):
    def __init__(self, tags: Sequence[str]) -> None:
        super().__init__(convert_charrefs=False)
        self.tracked: frozenset[str] = frozenset(t.lower() for t in tags)
        self.counts: dict[str, int] = {t: 0 for t in self.tracked}
        self.underflows: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        if tl in self.tracked and tl not in VOID_HTML_ELEMENTS:
            self.counts[tl] += 1

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if tl in self.tracked and tl not in VOID_HTML_ELEMENTS:
            self.counts[tl] -= 1
            if self.counts[tl] < 0:
                self.underflows.add(tl)


def check_balanced_tags(
    html_text: str,
    tags: Sequence[str] = ("div", "section", "main"),
) -> list[str]:
    checker = _BalancedTagChecker(tags)
    checker.feed(html_text)
    checker.close()
    errors: list[str] = []
    for t in sorted(checker.tracked):
        if t in checker.underflows:
            errors.append(f"Tag </{t}> fechada antes de abertura correspondente")
        elif checker.counts[t]:
            errors.append(f"Tag <{t}> desbalanceada (saldo {checker.counts[t]})")
    return errors


_CSS_NO_TRAILING_SPACE_CHARS = frozenset({" ", "{", "}", ";", ",", ">", "~", ":"})
_CSS_STRIP_PRE_SPACE_CHARS = frozenset({"{", "}", ";", ",", ">", "~"})


def minify_css(css_text: str) -> str:
    out: list[str] = []
    n = len(css_text)
    i = 0
    in_quote: str | None = None
    in_comment = False

    while i < n:
        ch = css_text[i]
        if in_comment:
            if ch == "*" and i + 1 < n and css_text[i + 1] == "/":
                in_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(css_text[i + 1])
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue

        if ch in {"'", '"'}:
            in_quote = ch
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n and css_text[i + 1] == "*":
            in_comment = True
            i += 2
            continue

        if ch.isspace():
            if not out or out[-1] in _CSS_NO_TRAILING_SPACE_CHARS:
                i += 1
                continue
            out.append(" ")
            i += 1
            continue

        if ch in _CSS_STRIP_PRE_SPACE_CHARS:
            while out and out[-1] == " ":
                out.pop()
            if ch == "}" and out and out[-1] == ";":
                out.pop()
            out.append(ch)
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out).strip()


class _ProtectedBlockFinder(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=False)
        self.text = text
        self.line_index = _LineIndex(text)
        self.raw_tags = {"pre", "textarea", "script", "style"}
        self.active_tag: str | None = None
        self.active_start: int = -1
        self.blocks: list[tuple[int, int]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        if self.active_tag is None and tl in self.raw_tags:
            lineno, col = self.getpos()
            self.active_tag = tl
            self.active_start = self.line_index.offset(lineno, col)

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if self.active_tag == tl:
            lineno, col = self.getpos()
            end_start = self.line_index.offset(lineno, col)
            end_close = _scan_tag_end(self.text, end_start)
            self.blocks.append((self.active_start, end_close))
            self.active_tag = None
            self.active_start = -1


_BLOCK_HTML_TAGS = frozenset(
    {
        "html",
        "head",
        "body",
        "meta",
        "link",
        "title",
        "style",
        "script",
        "header",
        "nav",
        "main",
        "section",
        "article",
        "aside",
        "footer",
        "div",
        "p",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "ul",
        "ol",
        "li",
        "dl",
        "dt",
        "dd",
        "table",
        "thead",
        "tbody",
        "tfoot",
        "tr",
        "th",
        "td",
        "caption",
        "colgroup",
        "col",
        "form",
        "fieldset",
        "legend",
        "figure",
        "figcaption",
        "details",
        "summary",
        "dialog",
        "hr",
        "br",
    }
)
_BLOCK_TAG_LIST_RE = "|".join(sorted(_BLOCK_HTML_TAGS))
_BLOCK_CLOSE_TO_TAG_RE = re.compile(
    rf"(</(?:{_BLOCK_TAG_LIST_RE})\s*>)\s+(<)",
    re.IGNORECASE,
)
_TAG_TO_BLOCK_OPEN_RE = re.compile(
    rf"(>)\s+(<(?:{_BLOCK_TAG_LIST_RE})(?=[\s>/]))",
    re.IGNORECASE,
)


def _minify_html_fragment(fragment: str) -> str:
    cleaned = re.sub(r"<!--(?!\[if)[\s\S]*?-->", "", fragment)
    cleaned = _BLOCK_CLOSE_TO_TAG_RE.sub(r"\1\2", cleaned)
    cleaned = _TAG_TO_BLOCK_OPEN_RE.sub(r"\1\2", cleaned)
    cleaned = re.sub(r"[ \t\r\n]{2,}", " ", cleaned)
    return cleaned


def minify_html(html_text: str) -> str:
    finder = _ProtectedBlockFinder(html_text)
    finder.feed(html_text)
    finder.close()

    if not finder.blocks:
        return _minify_html_fragment(html_text).strip()

    parts: list[str] = []
    cursor = 0
    for start, end in finder.blocks:
        if start > cursor:
            parts.append(_minify_html_fragment(html_text[cursor:start]))
        block = html_text[start:end]
        lowered_block = block.lower()
        if lowered_block.startswith("<style") and lowered_block.endswith("</style>"):
            open_end = _scan_tag_end(block, 0)
            close_idx = lowered_block.rfind("</style>")
            parts.append(
                block[:open_end] + minify_css(block[open_end:close_idx]) + block[close_idx:]
            )
        elif lowered_block.startswith("<script") and lowered_block.endswith("</script>"):
            open_end = _scan_tag_end(block, 0)
            open_tag = block[:open_end].lower()
            if "application/ld+json" in open_tag:
                close_idx = lowered_block.rfind("</script>")
                raw_json = block[open_end:close_idx].strip()
                try:
                    compact = json.dumps(
                        json.loads(raw_json), ensure_ascii=False, separators=(",", ":")
                    ).replace("</", "<\\/")
                    parts.append(block[:open_end] + compact + block[close_idx:])
                except json.JSONDecodeError:
                    parts.append(block)
            else:
                parts.append(block)
        else:
            parts.append(block)
        cursor = end
    if cursor < len(html_text):
        parts.append(_minify_html_fragment(html_text[cursor:]))
    return "".join(parts).strip()


@dataclass(frozen=True)
class SitemapEntry:
    loc: str
    lastmod: str | None = None
    changefreq: str = "monthly"
    priority: str = "0.8"


def render_sitemap_xml(
    entries: Sequence[SitemapEntry],
    *,
    default_lastmod: str | None = "2026-12-15",
) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for entry in entries:
        lastmod = entry.lastmod if entry.lastmod is not None else default_lastmod
        lines.append("  <url>")
        lines.append(f"    <loc>{xml_escape(entry.loc)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{xml_escape(lastmod)}</lastmod>")
        if entry.changefreq:
            lines.append(f"    <changefreq>{xml_escape(entry.changefreq)}</changefreq>")
        if entry.priority:
            lines.append(f"    <priority>{xml_escape(entry.priority)}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


@dataclass(frozen=True)
class NotFoundLink:
    label: str
    href: str


@dataclass(frozen=True)
class NotFoundPageConfig:
    app_name: str
    home_url: str
    theme_init_src: str
    tokens_css_href: str
    csp_content: str = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "font-src 'self'; img-src 'self' data:; connect-src 'self'; "
        "base-uri 'self'; form-action 'self'"
    )
    site_id: str = ""
    title: str = "Página não encontrada"
    message: str = (
        "O endereço acessado não existe ou foi movido. Use os atalhos abaixo para abrir "
        "o portal principal sem perder privacidade."
    )
    links: tuple[NotFoundLink, ...] = ()


def render_404_html(config: NotFoundPageConfig) -> str:
    site_attr = (
        f' data-eco-site="{html_stdlib.escape(config.site_id, quote=True)}"'
        if config.site_id
        else ""
    )
    links_html = "".join(
        (
            f'<li><a class="nf-link" href="{html_stdlib.escape(link.href, quote=True)}">'
            f"{html_stdlib.escape(link.label)}</a></li>"
        )
        for link in config.links
    )
    links_block = f'<ul class="nf-links">{links_html}</ul>' if links_html else ""
    escaped_home = html_stdlib.escape(config.home_url, quote=True)
    escaped_app = html_stdlib.escape(config.app_name)
    escaped_title = html_stdlib.escape(config.title)
    escaped_msg = html_stdlib.escape(config.message)
    escaped_csp = (
        config.csp_content.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
    escaped_theme_src = html_stdlib.escape(config.theme_init_src, quote=True)
    escaped_tokens_href = html_stdlib.escape(config.tokens_css_href, quote=True)

    return f"""<!DOCTYPE html>
<html lang="pt-BR"{site_attr}>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <meta name="robots" content="noindex" />
  <meta http-equiv="Content-Security-Policy" content="{escaped_csp}" />
  <title>{escaped_title} — {escaped_app}</title>
  <script src="{escaped_theme_src}"></script>
  <link rel="stylesheet" href="{escaped_tokens_href}" />
  <style>
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      padding: 1.5rem;
      background: var(--bg-canvas);
      color: var(--ink-primary);
      font-family: var(--font-sans);
    }}
    .nf-card {{
      width: 100%;
      max-width: 680px;
      padding: 1.75rem;
      background: var(--bg-surface);
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-lg);
      box-shadow: var(--shadow-sheet);
    }}
    .nf-badge {{
      display: inline-block;
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
      background: var(--civic-green-soft);
      border: 1px solid var(--civic-green-border);
      color: var(--civic-green-ink);
      font-size: 0.78rem;
      font-weight: 700;
      margin-bottom: 0.65rem;
    }}
    h1 {{
      margin: 0 0 0.5rem;
      font-family: var(--font-serif);
      font-size: 1.6rem;
      color: var(--ink-primary);
    }}
    p {{
      margin: 0 0 1rem;
      line-height: 1.55;
      color: var(--ink-secondary);
    }}
    .nf-home {{
      display: inline-flex;
      align-items: center;
      padding: 0.58rem 1rem;
      border-radius: var(--radius-sm);
      background: var(--civic-green-btn);
      color: #ffffff;
      text-decoration: none;
      font-weight: 700;
    }}
    .nf-home:hover {{
      background: var(--civic-green-btn-hover);
    }}
    .nf-links {{
      list-style: none;
      padding: 0;
      margin: 1.25rem 0 0;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 0.5rem;
    }}
    .nf-link {{
      display: block;
      padding: 0.48rem 0.65rem;
      border: 1px solid var(--border-hairline);
      border-radius: var(--radius-sm);
      background: var(--bg-subtle);
      color: var(--ink-primary);
      text-decoration: none;
      font-size: 0.88rem;
    }}
    .nf-link:hover {{
      border-color: var(--civic-green);
      color: var(--civic-green-ink);
    }}
  </style>
</head>
<body>
  <main class="nf-card">
    <span class="nf-badge">{escaped_app} · 404</span>
    <h1>{escaped_title}</h1>
    <p>{escaped_msg}</p>
    <a class="nf-home" href="{escaped_home}">Voltar para {escaped_app}</a>
    {links_block}
  </main>
</body>
</html>
"""
