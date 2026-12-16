"""Leitura tipada do registro canônico ``registry/ecosystem.json``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from typing import Any


@dataclass(frozen=True)
class SiteEntry:
    id: str
    name: str
    nav_label: str
    url: str
    repo_url: str
    version: str | None
    mcp_registry_name: str | None
    mcp_command: str | None
    modules_count: int
    modules_unit: str
    mcp_tools_count: int
    accent_light: str
    accent_dark: str
    description: str
    dev_url: str | None = None


@dataclass(frozen=True)
class EcosystemRegistry:
    schema_version: str
    ecosystem_name: str
    hub_url: str
    dev_hub_url: str
    kit_repo_url: str
    sites: tuple[SiteEntry, ...]

    def by_id(self, site_id: str) -> SiteEntry | None:
        for site in self.sites:
            if site.id == site_id:
                return site
        return None


def _parse_site(raw: dict[str, Any]) -> SiteEntry:
    return SiteEntry(
        id=str(raw["id"]),
        name=str(raw["name"]),
        nav_label=str(raw["navLabel"]),
        url=str(raw["url"]),
        repo_url=str(raw["repoUrl"]),
        version=str(raw["version"]) if raw.get("version") is not None else None,
        mcp_registry_name=(
            str(raw["mcpRegistryName"]) if raw.get("mcpRegistryName") is not None else None
        ),
        mcp_command=str(raw["mcpCommand"]) if raw.get("mcpCommand") is not None else None,
        modules_count=int(raw.get("modulesCount", 0)),
        modules_unit=str(raw.get("modulesUnit", "")),
        mcp_tools_count=int(raw.get("mcpToolsCount", 0)),
        accent_light=str(raw["accentLight"]),
        accent_dark=str(raw["accentDark"]),
        description=str(raw["description"]),
        dev_url=str(raw["devUrl"]) if raw.get("devUrl") is not None else None,
    )


def load_ecosystem_registry() -> EcosystemRegistry:
    reg_file = resources.files("ecobr_kit").joinpath("assets/registry/ecosystem.json")
    raw = json.loads(reg_file.read_text(encoding="utf-8"))
    sites = tuple(_parse_site(item) for item in raw.get("sites", []))
    return EcosystemRegistry(
        schema_version=str(raw["schemaVersion"]),
        ecosystem_name=str(raw["ecosystemName"]),
        hub_url=str(raw["hubUrl"]),
        dev_hub_url=str(raw["devHubUrl"]),
        kit_repo_url=str(raw["kitRepoUrl"]),
        sites=sites,
    )


def get_site(site_id: str) -> SiteEntry:
    reg = load_ecosystem_registry()
    found = reg.by_id(site_id)
    if found is None:
        raise KeyError(f"Portal desconhecido no registro ecobr-kit: {site_id!r}")
    return found
