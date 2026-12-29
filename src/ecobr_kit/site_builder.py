"""Helpers compartilhados para staging de dados estáticos, SEO por rota, JSON-LD e robots.txt."""

from __future__ import annotations

import html
import json
import os
import re
import stat
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DataStageMapping:
    """Mapeamento origem -> destino para cópia/validação segura de arquivos de dados."""

    src: Path
    dest: Path


@dataclass(frozen=True)
class RouteSeoMeta:
    """Metadados SEO/OpenGraph/Twitter para reescrita determinística de ``<head>``."""

    title: str
    description: str
    canonical_url: str
    og_image_url: str
    robots: str = "index, follow"
    og_title: str | None = None
    og_description: str | None = None
    og_type: str = "website"
    twitter_card: str = "summary_large_image"


def _assert_no_symlink_ancestors(parent: Path, *, stop_at: Path | None = None) -> None:
    cur = parent
    stop_resolved = stop_at.resolve() if stop_at is not None else None
    while True:
        if stop_resolved is not None:
            try:
                if cur.resolve() == stop_resolved:
                    if cur.is_symlink():
                        raise ValueError(
                            f"Diretório base de staging não pode ser symlink: '{cur}'."
                        )
                    break
            except OSError:
                pass
        if cur.is_symlink():
            raise ValueError(f"Diretório pai de staging não pode ser symlink: '{cur}'.")
        if cur == cur.parent:
            break
        cur = cur.parent


def _read_regular_file_nofollow(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(str(path), flags)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Arquivo de origem ausente para staging: '{path}'.") from exc
    except OSError as exc:
        if path.is_symlink():
            raise ValueError(f"Symlink recusado no staging de dados: '{path}'.") from exc
        raise ValueError(f"Falha segura ao abrir origem de staging '{path}': {exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"Origem de staging não é arquivo regular: '{path}'.")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def stage_data_files(
    mappings: Sequence[DataStageMapping],
    *,
    check: bool = False,
    base_dir: Path | None = None,
) -> list[Path]:
    """Copia (atomicamente) ou verifica arquivos de dados recusando ausentes/symlinks."""
    resolved_base = base_dir.resolve() if base_dir is not None else None
    if base_dir is not None and base_dir.is_symlink():
        raise ValueError(f"Diretório base de staging não pode ser symlink: '{base_dir}'.")
    verified_paths: list[Path] = []
    for mapping in mappings:
        src_bytes = _read_regular_file_nofollow(mapping.src)
        if mapping.dest.is_symlink():
            raise ValueError(f"Destino de staging não pode ser symlink: '{mapping.dest}'.")
        _assert_no_symlink_ancestors(mapping.dest.parent, stop_at=base_dir)
        if resolved_base is not None and not mapping.dest.resolve().is_relative_to(resolved_base):
            raise ValueError(
                f"Destino de staging fora de base_dir ('{resolved_base}'): '{mapping.dest}'."
            )
        if check:
            if not mapping.dest.is_file():
                raise ValueError(f"Arquivo staged ausente: '{mapping.dest}'.")
            if mapping.dest.read_bytes() != src_bytes:
                raise ValueError(f"Arquivo staged divergente: '{mapping.dest}' != '{mapping.src}'.")
        else:
            mapping.dest.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{mapping.dest.name}.",
                suffix=".tmp",
                dir=mapping.dest.parent,
            )
            tmp_path = Path(tmp_name)
            closed = False
            try:
                os.write(fd, src_bytes)
                os.close(fd)
                closed = True
                os.replace(tmp_path, mapping.dest)
            except Exception:
                if not closed:
                    os.close(fd)
                tmp_path.unlink(missing_ok=True)
                raise
        verified_paths.append(mapping.dest)
    return verified_paths


def _replace_required_regex(
    html_text: str,
    pattern: str,
    replacement: str,
    *,
    label: str,
) -> str:
    new_text, count = re.subn(
        pattern,
        lambda _m: replacement,
        html_text,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if count != 1:
        raise ValueError(f"Tag SEO obrigatória ausente no HTML base: {label}.")
    return new_text


_ATTR_RE = re.compile(
    r"""([A-Za-z_:][A-Za-z0-9_.:-]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))"""
)


def _replace_tag_attr(
    html_text: str,
    *,
    tag_name: str,
    match_attr: str,
    match_value: str,
    target_attr: str,
    new_value: str,
    label: str,
) -> str:
    tag_re = re.compile(
        rf"<{re.escape(tag_name)}\b(?:[^\"'>]|\"[^\"]*\"|'[^']*')*>",
        flags=re.IGNORECASE,
    )
    want_attr = match_attr.lower()
    want_val = match_value.lower()
    want_target = target_attr.lower()
    for tag_match in tag_re.finditer(html_text):
        tag_str = tag_match.group(0)
        matched_key = False
        target_span: tuple[int, int] | None = None
        for attr_match in _ATTR_RE.finditer(tag_str):
            name = attr_match.group(1).lower()
            if attr_match.group(2) is not None:
                val = attr_match.group(2)
                val_group = 2
            elif attr_match.group(3) is not None:
                val = attr_match.group(3)
                val_group = 3
            else:
                val = attr_match.group(4) or ""
                val_group = 4
            if name == want_attr and val.lower() == want_val:
                matched_key = True
            elif name == want_target and target_span is None:
                target_span = attr_match.span(val_group)
        if matched_key and target_span is not None:
            start = tag_match.start() + target_span[0]
            end = tag_match.start() + target_span[1]
            return f"{html_text[:start]}{new_value}{html_text[end:]}"
    raise ValueError(f"Tag SEO obrigatória ausente no HTML base: {label}.")


def _replace_meta_attr(
    html_text: str,
    *,
    attr_name: str,
    attr_value: str,
    content_value: str,
) -> str:
    escaped_content = html.escape(content_value, quote=True)
    return _replace_tag_attr(
        html_text,
        tag_name="meta",
        match_attr=attr_name,
        match_value=attr_value,
        target_attr="content",
        new_value=escaped_content,
        label=f'meta[{attr_name}="{attr_value}"]',
    )


def rewrite_seo_head(
    base_html: str,
    meta: RouteSeoMeta,
    *,
    jsonld_script_html: str | None = None,
) -> str:
    """Reescreve ``<title>``, meta SEO/OG/Twitter, canonical e opcionalmente JSON-LD."""
    out = _replace_required_regex(
        base_html,
        r"<title>.*?</title>",
        f"<title>{html.escape(meta.title, quote=False)}</title>",
        label="<title>",
    )
    out = _replace_meta_attr(
        out,
        attr_name="name",
        attr_value="description",
        content_value=meta.description,
    )
    out = _replace_meta_attr(
        out,
        attr_name="name",
        attr_value="robots",
        content_value=meta.robots,
    )
    canonical_escaped = html.escape(meta.canonical_url, quote=True)
    out = _replace_tag_attr(
        out,
        tag_name="link",
        match_attr="rel",
        match_value="canonical",
        target_attr="href",
        new_value=canonical_escaped,
        label='link[rel="canonical"]',
    )
    og_title = meta.og_title if meta.og_title is not None else meta.title
    og_desc = meta.og_description if meta.og_description is not None else meta.description
    for prop, val in (
        ("og:type", meta.og_type),
        ("og:title", og_title),
        ("og:description", og_desc),
        ("og:url", meta.canonical_url),
        ("og:image", meta.og_image_url),
    ):
        out = _replace_meta_attr(out, attr_name="property", attr_value=prop, content_value=val)
    for name, val in (
        ("twitter:card", meta.twitter_card),
        ("twitter:title", og_title),
        ("twitter:description", og_desc),
        ("twitter:image", meta.og_image_url),
    ):
        out = _replace_meta_attr(out, attr_name="name", attr_value=name, content_value=val)
    if jsonld_script_html is not None:
        out = _replace_required_regex(
            out,
            r'<script\b[^>]*\bid="structured-data"[^>]*>.*?</script>',
            jsonld_script_html,
            label="script#structured-data",
        )
    return out


def render_route_jsonld(
    name: str,
    *,
    description: str,
    url: str,
    application_category: str = "UtilitiesApplication",
    operating_system: str = "Any",
    faq_items: Sequence[tuple[str, str]] = (),
    script_id: str = "structured-data",
) -> str:
    """Renderiza tag ``<script type="application/ld+json">`` imune a breakout ``</script>``."""
    graph: list[dict[str, object]] = [
        {
            "@type": "WebApplication",
            "name": name,
            "description": description,
            "url": url,
            "applicationCategory": application_category,
            "operatingSystem": operating_system,
        }
    ]
    if faq_items:
        graph.append(
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in faq_items
                ],
            }
        )
    payload: dict[str, object] = (
        {"@context": "https://schema.org", "@graph": graph}
        if len(graph) > 1
        else {"@context": "https://schema.org", **graph[0]}
    )
    safe_json = (
        json.dumps(payload, ensure_ascii=False, indent=2)
        .replace("</", "<\\/")
        .replace("<!--", "\\u003c!--")
    )
    escaped_id = html.escape(script_id, quote=True)
    return f'<script id="{escaped_id}" type="application/ld+json">\n{safe_json}\n</script>'


def render_robots_txt(base_url: str) -> str:
    """Gera ``robots.txt`` padrão apontando para ``<base_url>/sitemap.xml``."""
    clean = base_url.strip().rstrip("/")
    if not clean.startswith("https://") or re.search(r"[\s\x00-\x1f\x7f]", clean):
        raise ValueError(
            f"base_url de robots.txt deve usar https:// sem espaços/controles: {base_url!r}."
        )
    if re.search(r"[\x00-\x1f\x7f]", base_url):
        raise ValueError(
            f"base_url de robots.txt não pode conter caracteres de controle: {base_url!r}."
        )
    return f"User-agent: *\nAllow: /\n\nSitemap: {clean}/sitemap.xml\n"


__all__ = [
    "DataStageMapping",
    "RouteSeoMeta",
    "render_robots_txt",
    "render_route_jsonld",
    "rewrite_seo_head",
    "stage_data_files",
]
