"""Kit compartilhado do Ecossistema Aberto BR."""

from __future__ import annotations

from ecobr_kit.audit import (
    DEFAULT_FORBIDDEN_CDN_HOSTS,
    AuditIssue,
    WebAuditConfig,
    audit_web_dir,
    extract_bypass_path_prefixes,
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
from ecobr_kit.params_export import (
    assert_no_json_floats,
    dump_canonical_json,
    sync_text_targets,
)
from ecobr_kit.parity import (
    NodeParityRunner,
    assert_node_available,
    norm_decimal,
)
from ecobr_kit.registry import (
    EcosystemRegistry,
    SiteEntry,
    get_site,
    load_ecosystem_registry,
)
from ecobr_kit.site_builder import (
    DataStageMapping,
    RouteSeoMeta,
    render_robots_txt,
    render_route_jsonld,
    rewrite_seo_head,
    stage_data_files,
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

__version__ = "0.2.12"

__all__ = [
    "ASSET_SOURCES",
    "DEFAULT_FORBIDDEN_CDN_HOSTS",
    "OG_HEIGHT",
    "OG_WIDTH",
    "PROFILES",
    "AuditIssue",
    "DataStageMapping",
    "EcosystemRegistry",
    "NodeParityRunner",
    "NotFoundLink",
    "NotFoundPageConfig",
    "OgCardSpec",
    "RouteSeoMeta",
    "SiteEntry",
    "SitemapEntry",
    "SyncResult",
    "VersionCheckConfig",
    "WebAuditConfig",
    "__version__",
    "assert_no_json_floats",
    "assert_node_available",
    "audit_web_dir",
    "check_balanced_tags",
    "check_project_versions",
    "dump_canonical_json",
    "extract_bypass_path_prefixes",
    "extract_precache_urls",
    "find_element_span",
    "generate_og_cards",
    "get_site",
    "insert_after_element",
    "inspect_png_dimensions",
    "load_ecosystem_registry",
    "minify_css",
    "minify_html",
    "norm_decimal",
    "remove_elements_by_id",
    "render_404_html",
    "render_og_card_png",
    "render_robots_txt",
    "render_route_jsonld",
    "render_sitemap_xml",
    "replace_element_inner_html",
    "rewrite_relative_asset_urls",
    "rewrite_seo_head",
    "set_element_hidden",
    "stage_data_files",
    "sync_text_targets",
    "sync_web_assets",
]
