"""Kit compartilhado do Ecossistema Aberto BR."""

from __future__ import annotations

from ecobr_kit.audit import (
    DEFAULT_FORBIDDEN_CDN_HOSTS,
    AuditIssue,
    WebAuditConfig,
    audit_web_dir,
    extract_precache_urls,
)
from ecobr_kit.og_cards import (
    OG_HEIGHT,
    OG_WIDTH,
    OgCardSpec,
    generate_og_cards,
    inspect_png_dimensions,
    render_og_card_png,
)
from ecobr_kit.registry import (
    EcosystemRegistry,
    SiteEntry,
    get_site,
    load_ecosystem_registry,
)
from ecobr_kit.sync import ASSET_SOURCES, PROFILES, SyncResult, sync_web_assets
from ecobr_kit.versions import VersionCheckConfig, check_project_versions
from ecobr_kit.web_builder import (
    NotFoundLink,
    NotFoundPageConfig,
    SitemapEntry,
    check_balanced_tags,
    find_element_span,
    insert_after_element,
    minify_css,
    minify_html,
    remove_elements_by_id,
    render_404_html,
    render_sitemap_xml,
    replace_element_inner_html,
    rewrite_relative_asset_urls,
    set_element_hidden,
)

__version__ = "0.2.10"

__all__ = [
    "ASSET_SOURCES",
    "DEFAULT_FORBIDDEN_CDN_HOSTS",
    "OG_HEIGHT",
    "OG_WIDTH",
    "PROFILES",
    "AuditIssue",
    "EcosystemRegistry",
    "NotFoundLink",
    "NotFoundPageConfig",
    "OgCardSpec",
    "SiteEntry",
    "SitemapEntry",
    "SyncResult",
    "VersionCheckConfig",
    "WebAuditConfig",
    "__version__",
    "audit_web_dir",
    "check_balanced_tags",
    "check_project_versions",
    "extract_precache_urls",
    "find_element_span",
    "generate_og_cards",
    "get_site",
    "insert_after_element",
    "inspect_png_dimensions",
    "load_ecosystem_registry",
    "minify_css",
    "minify_html",
    "remove_elements_by_id",
    "render_404_html",
    "render_og_card_png",
    "render_sitemap_xml",
    "replace_element_inner_html",
    "rewrite_relative_asset_urls",
    "set_element_hidden",
    "sync_web_assets",
]
