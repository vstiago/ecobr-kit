"""Auditoria automatizada de segurança CSP, Zero-CDN, manifesto PWA e Service Worker."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Literal

DEFAULT_FORBIDDEN_CDN_HOSTS: tuple[str, ...] = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "cdnjs.cloudflare.com",
    "googletagmanager.com",
    "google-analytics.com",
    "plausible.io",
    "sentry.io",
)

_SCAN_SUFFIXES: frozenset[str] = frozenset({".html", ".css", ".js", ".webmanifest", ".txt", ".xml"})
_TEXT_UI_SUFFIXES: frozenset[str] = frozenset({".html", ".webmanifest"})


def _resolve_web_asset(web_dir: Path, raw_ref: str) -> tuple[str, Path | None]:
    ref = str(raw_ref).strip()
    if not ref or "\x00" in ref or "\\" in ref or ref.startswith("//"):
        return ref.removeprefix("./").removeprefix("/"), None
    if ref.startswith("./"):
        rel = ref[2:]
    elif ref.startswith("/"):
        rel = ref[1:]
    else:
        rel = ref
    if not rel or rel.startswith("/") or ".." in Path(rel).parts:
        return rel, None
    root = web_dir.resolve()
    candidate = (web_dir / rel).resolve()
    if not candidate.is_relative_to(root):
        return rel, None
    return rel, candidate


@dataclass(frozen=True)
class AuditIssue:
    level: Literal["error", "warning"]
    code: str
    path: str
    message: str


@dataclass(frozen=True)
class WebAuditConfig:
    web_dir: Path
    cache_prefix: str = ""
    require_csp: bool = True
    allow_unsafe_inline_scripts: bool = False
    forbidden_hosts: tuple[str, ...] = DEFAULT_FORBIDDEN_CDN_HOSTS
    allowed_hosts: tuple[str, ...] = ()
    check_manifest: bool = True
    check_sw: bool = True
    require_all_js_precached: bool = False
    required_sw_bypass_paths: tuple[str, ...] = ()
    forbidden_ui_terms: tuple[str, ...] = ("Zero-PII",)
    check_no_target_blank_siblings: bool = True
    sibling_host_prefix: str = "https://vstiago.github.io/"


class _HtmlSecurityParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.csp_values: list[str] = []
        self.anchor_attrs: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tl = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tl == "meta" and attr_map.get("http-equiv", "").lower() == "content-security-policy":
            self.csp_values.append(attr_map.get("content", ""))
        elif tl == "a":
            self.anchor_attrs.append(attr_map)


def _strip_js_comments(js_text: str) -> str:
    """Remove comentários JS ``//`` e ``/* */`` preservando literais de string e template."""
    out: list[str] = []
    i = 0
    n = len(js_text)
    in_quote: str | None = None
    while i < n:
        ch = js_text[i]
        nxt = js_text[i + 1] if i + 1 < n else ""
        if in_quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(nxt)
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
            i += 1
            continue
        if ch in ("'", '"', "`"):
            in_quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and js_text[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (js_text[i] == "*" and js_text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_quoted_strings(array_body: str) -> list[str]:
    return re.findall(r"""['"]([^'"]+)['"]""", array_body)


def extract_precache_urls(sw_text: str) -> list[str]:
    """Extrai literais de ``PRECACHE_URLS`` ignorando comentários JS."""
    cleaned = _strip_js_comments(sw_text)
    match = re.search(r"(?:const|var|let)\s+PRECACHE_URLS\s*=\s*\[([\s\S]*?)\];", cleaned)
    if not match:
        return []
    return _extract_quoted_strings(match.group(1))


def extract_bypass_path_prefixes(sw_text: str) -> list[str]:
    """Extrai literais de ``bypassPathPrefixes`` (array inline ou identificador ``const/let/var``).

    Spreads/templates dinâmicos não são expandidos estaticamente; prefira prefixos de
    diretório literais (ex.: ``"./data/zarc/"``).
    """
    cleaned = _strip_js_comments(sw_text)
    inline_match = re.search(r"\bbypassPathPrefixes\s*:\s*\[([\s\S]*?)\]", cleaned)
    if inline_match:
        return _extract_quoted_strings(inline_match.group(1))
    ident_match = re.search(
        r"\bbypassPathPrefixes\s*:\s*([A-Za-z_$][A-Za-z0-9_$]*)\b",
        cleaned,
    )
    if not ident_match:
        return []
    ident = re.escape(ident_match.group(1))
    decl_match = re.search(
        rf"(?:const|let|var)\s+{ident}\s*=\s*\[([\s\S]*?)\]",
        cleaned,
    )
    if not decl_match:
        return []
    return _extract_quoted_strings(decl_match.group(1))


def _normalize_sw_prefix(raw: str) -> str:
    cleaned = str(raw).strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _check_csp_directives(
    csp_text: str,
    rel_path: str,
    *,
    allow_unsafe_inline_scripts: bool,
) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    lowered = csp_text.lower()
    if "frame-ancestors" in lowered:
        issues.append(
            AuditIssue(
                level="error",
                code="csp-frame-ancestors-meta",
                path=rel_path,
                message="Diretiva 'frame-ancestors' não funciona em meta tag CSP.",
            )
        )
    script_match = re.search(r"script-src\s+([^;]+)", lowered)
    if (
        not allow_unsafe_inline_scripts
        and script_match
        and "'unsafe-inline'" in script_match.group(1)
    ):
        issues.append(
            AuditIssue(
                level="error",
                code="csp-unsafe-inline-script",
                path=rel_path,
                message="'unsafe-inline' não é permitido em script-src.",
            )
        )
    if "default-src" not in lowered:
        issues.append(
            AuditIssue(
                level="error",
                code="csp-missing-default-src",
                path=rel_path,
                message="CSP precisa declarar default-src.",
            )
        )
    return issues


def audit_web_dir(config: WebAuditConfig) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    web_dir = config.web_dir

    if not web_dir.is_dir():
        return [
            AuditIssue(
                level="error",
                code="missing-web-dir",
                path=str(web_dir),
                message="Diretório web não encontrado.",
            )
        ]

    forbidden_hosts = tuple(h for h in config.forbidden_hosts if h not in config.allowed_hosts)
    index_path = web_dir / "index.html"
    if not index_path.is_file():
        issues.append(
            AuditIssue(
                level="error",
                code="missing-index",
                path="index.html",
                message="Arquivo index.html obrigatório ausente.",
            )
        )

    for file_path in sorted(web_dir.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in _SCAN_SUFFIXES:
            continue
        rel = file_path.relative_to(web_dir).as_posix()
        text = file_path.read_text(encoding="utf-8")

        for host in forbidden_hosts:
            if host in text:
                issues.append(
                    AuditIssue(
                        level="error",
                        code="forbidden-cdn-host",
                        path=rel,
                        message=f"Referência a CDN/host externo proibido: {host}.",
                    )
                )

        if file_path.suffix.lower() in _TEXT_UI_SUFFIXES:
            lowered_text = text.lower()
            seen_terms: set[str] = set()
            for term in config.forbidden_ui_terms:
                norm_term = term.lower()
                if norm_term in seen_terms:
                    continue
                seen_terms.add(norm_term)
                if norm_term in lowered_text:
                    issues.append(
                        AuditIssue(
                            level="error",
                            code="forbidden-ui-jargon",
                            path=rel,
                            message=f"Termo técnico não recomendado na UI: {term!r}.",
                        )
                    )

        if file_path.suffix.lower() == ".html":
            parser = _HtmlSecurityParser()
            parser.feed(text)
            parser.close()

            if config.require_csp and file_path == index_path and not parser.csp_values:
                issues.append(
                    AuditIssue(
                        level="error",
                        code="missing-csp",
                        path=rel,
                        message="Meta tag Content-Security-Policy ausente em index.html.",
                    )
                )
            for csp_val in parser.csp_values:
                issues.extend(
                    _check_csp_directives(
                        csp_val,
                        rel,
                        allow_unsafe_inline_scripts=config.allow_unsafe_inline_scripts,
                    )
                )
            if config.check_no_target_blank_siblings:
                for attrs in parser.anchor_attrs:
                    href = attrs.get("href", "")
                    if href.startswith(config.sibling_host_prefix) and attrs.get("target") == (
                        "_blank"
                    ):
                        issues.append(
                            AuditIssue(
                                level="error",
                                code="sibling-target-blank",
                                path=rel,
                                message=(
                                    f"Link entre portais ({href}) não deve usar target='_blank'."
                                ),
                            )
                        )

    if config.check_manifest:
        manifest_path = web_dir / "manifest.webmanifest"
        if not manifest_path.is_file():
            issues.append(
                AuditIssue(
                    level="error",
                    code="missing-manifest",
                    path="manifest.webmanifest",
                    message="Arquivo manifest.webmanifest ausente.",
                )
            )
        else:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if not isinstance(manifest, dict):
                    issues.append(
                        AuditIssue(
                            level="error",
                            code="manifest-invalid-json",
                            path="manifest.webmanifest",
                            message="Objeto JSON raiz esperado em manifest.webmanifest.",
                        )
                    )
                else:
                    if not manifest.get("id"):
                        issues.append(
                            AuditIssue(
                                level="error",
                                code="manifest-missing-id",
                                path="manifest.webmanifest",
                                message="Campo obrigatório 'id' ausente em manifest.webmanifest.",
                            )
                        )
                    icons = manifest.get("icons", [])
                    if isinstance(icons, list):
                        for icon in icons:
                            if not isinstance(icon, dict):
                                continue
                            raw_src = str(icon.get("src", "")).strip()
                            if not raw_src:
                                continue
                            rel_icon, icon_path = _resolve_web_asset(web_dir, raw_src)
                            if icon_path is None or not icon_path.is_file():
                                msg = f"Ícone listado no manifesto não existe: {rel_icon}."
                                issues.append(
                                    AuditIssue(
                                        level="error",
                                        code="manifest-missing-icon",
                                        path="manifest.webmanifest",
                                        message=msg,
                                    )
                                )
            except json.JSONDecodeError as exc:
                issues.append(
                    AuditIssue(
                        level="error",
                        code="manifest-invalid-json",
                        path="manifest.webmanifest",
                        message=f"JSON inválido em manifest.webmanifest: {exc}.",
                    )
                )

    if config.check_sw:
        sw_path = web_dir / "sw.js"
        if not sw_path.is_file():
            issues.append(
                AuditIssue(
                    level="error",
                    code="missing-sw",
                    path="sw.js",
                    message="Service Worker sw.js ausente.",
                )
            )
        else:
            sw_text = sw_path.read_text(encoding="utf-8")
            if config.cache_prefix:
                cache_match = re.search(r"""CACHE_NAME\s*=\s*["']([^"']+)["']""", sw_text)
                if not cache_match or not cache_match.group(1).startswith(config.cache_prefix):
                    issues.append(
                        AuditIssue(
                            level="error",
                            code="sw-cache-prefix",
                            path="sw.js",
                            message=(
                                f"CACHE_NAME do sw.js deve iniciar com {config.cache_prefix!r}."
                            ),
                        )
                    )
                has_prefix_filter = config.cache_prefix in sw_text and (
                    "startsWith(" in sw_text or "EcoBrSw" in sw_text
                )
                if not has_prefix_filter:
                    issues.append(
                        AuditIssue(
                            level="error",
                            code="sw-missing-prefix-filter",
                            path="sw.js",
                            message=(
                                "sw.js deve isolar limpeza de cache usando o prefixo "
                                f"{config.cache_prefix!r}."
                            ),
                        )
                    )

            precache_urls = extract_precache_urls(sw_text)
            normalized_precache: set[str] = set()
            for raw_url in precache_urls:
                if raw_url in {"./", "."}:
                    normalized_precache.add("index.html")
                    continue
                rel_asset, asset_path = _resolve_web_asset(web_dir, raw_url)
                normalized_precache.add(rel_asset)
                if asset_path is None or not asset_path.is_file():
                    issues.append(
                        AuditIssue(
                            level="error",
                            code="sw-missing-precache-target",
                            path="sw.js",
                            message=f"Item de PRECACHE_URLS não existe no disco: {raw_url}.",
                        )
                    )

            if config.require_all_js_precached:
                for js_file in sorted(web_dir.rglob("*.js")):
                    rel_js = js_file.relative_to(web_dir).as_posix()
                    if rel_js == "sw.js":
                        continue
                    if rel_js not in normalized_precache:
                        issues.append(
                            AuditIssue(
                                level="error",
                                code="sw-js-not-precached",
                                path="sw.js",
                                message=f"Módulo JS ausente do PRECACHE_URLS: ./{rel_js}.",
                            )
                        )

            if config.required_sw_bypass_paths:
                declared_bypasses = [
                    _normalize_sw_prefix(p) for p in extract_bypass_path_prefixes(sw_text)
                ]
                for raw_req in config.required_sw_bypass_paths:
                    norm_req = _normalize_sw_prefix(raw_req)
                    if not norm_req:
                        continue
                    is_bypassed = any(
                        norm_req == bp
                        or (bp.endswith("/") and (norm_req.startswith(bp) or f"{norm_req}/" == bp))
                        for bp in declared_bypasses
                    )
                    if not is_bypassed:
                        issues.append(
                            AuditIssue(
                                level="error",
                                code="sw-missing-bypass-prefix",
                                path="sw.js",
                                message=(
                                    f"Prefixo de dados verificados ausente em "
                                    f"bypassPathPrefixes: {raw_req!r}."
                                ),
                            )
                        )
                    req_dir = norm_req.rstrip("/") + "/"
                    for precached in sorted(normalized_precache):
                        if precached == norm_req or precached.startswith(req_dir):
                            issues.append(
                                AuditIssue(
                                    level="error",
                                    code="sw-bypass-in-precache",
                                    path="sw.js",
                                    message=(
                                        f"Shard bypassed não pode constar em PRECACHE_URLS: "
                                        f"{precached!r} (prefixo {raw_req!r})."
                                    ),
                                )
                            )

    return issues
