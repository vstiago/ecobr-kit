"""Helpers compartilhados para staging de dados estáticos, SEO por rota, JSON-LD e robots.txt."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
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


def _assert_regular_non_symlink(path: Path) -> None:
    try:
        st = os.lstat(path)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Arquivo de origem ausente para staging: '{path}'.") from exc
    if stat.S_ISLNK(st.st_mode):
        raise ValueError(f"Symlink recusado no staging de dados: '{path}'.")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"Origem de staging não é arquivo regular: '{path}'.")


def stage_data_files(
    mappings: Sequence[DataStageMapping],
    *,
    check: bool = False,
) -> list[Path]:
    """Copia (atomicamente) ou verifica arquivos de dados recusando ausentes/symlinks."""
    verified_paths: list[Path] = []
    for mapping in mappings:
        _assert_regular_non_symlink(mapping.src)
        if mapping.dest.is_symlink():
            raise ValueError(f"Destino de staging não pode ser symlink: '{mapping.dest}'.")
        if check:
            if not mapping.dest.is_file():
                raise ValueError(f"Arquivo staged ausente: '{mapping.dest}'.")
            if mapping.dest.read_bytes() != mapping.src.read_bytes():
                raise ValueError(f"Arquivo staged divergente: '{mapping.dest}' != '{mapping.src}'.")
        else:
            mapping.dest.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{mapping.dest.name}.",
                suffix=".tmp",
                dir=mapping.dest.parent,
            )
            tmp_path = Path(tmp_name)
            try:
                os.close(fd)
                shutil.copyfile(mapping.src, tmp_path)
                os.replace(tmp_path, mapping.dest)
            except Exception:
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


def _replace_meta_attr(
    html_text: str,
    *,
    attr_name: str,
    attr_value: str,
    content_value: str,
) -> str:
    escaped_key = re.escape(attr_value)
    escaped_content = html.escape(content_value, quote=True)
    pattern = rf'(<meta\b[^>]*\b{attr_name}="{escaped_key}"[^>]*\bcontent=")[^"]*(")'
    return _replace_meta_content(
        html_text,
        pattern=pattern,
        content=escaped_content,
        label=f'meta[{attr_name}="{attr_value}"]',
    )


def _replace_meta_content(
    html_text: str,
    *,
    pattern: str,
    content: str,
    label: str,
) -> str:
    def _sub(match: re.Match[str]) -> str:
        return f"{match.group(1)}{content}{match.group(2)}"

    new_text, count = re.subn(pattern, _sub, html_text, count=1, flags=re.IGNORECASE | re.DOTALL)
    if count != 1:
        raise ValueError(f"Tag SEO obrigatória ausente no HTML base: {label}.")
    return new_text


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
    out = _replace_meta_content(
        out,
        pattern=r'(<link\b[^>]*\brel="canonical"[^>]*\bhref=")[^"]*(")',
        content=canonical_escaped,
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
