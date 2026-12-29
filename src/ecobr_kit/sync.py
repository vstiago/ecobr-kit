"""Materialização e verificação de integridade dos assets web compartilhados."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

ASSET_SOURCES: dict[str, str] = {
    "tokens.css": "assets/css/tokens.css",
    "components.css": "assets/css/components.css",
    "theme-init.js": "assets/js/theme-init.js",
    "prefs.js": "assets/js/prefs.js",
    "eco-shell.js": "assets/js/eco-shell.js",
    "qrcode.js": "assets/js/qrcode.js",
    "pii-guard.js": "assets/js/pii-guard.js",
    "decimal-math.js": "assets/js/decimal-math.js",
    "share-state-core.js": "assets/js/share-state-core.js",
    "share-card.js": "assets/js/share-card.js",
    "report-core.js": "assets/js/report-core.js",
    "shared-state-core.js": "assets/js/shared-state-core.js",
    "compare-core.js": "assets/js/compare-core.js",
    "webmcp-core.js": "assets/js/webmcp-core.js",
    "sw-runtime.js": "assets/js/sw-runtime.js",
    "catalog-loader.js": "assets/js/catalog-loader.js",
    "text-params.js": "assets/js/text-params.js",
    "ecosystem.json": "assets/registry/ecosystem.json",
}

_ALL_NAMES: tuple[str, ...] = tuple(ASSET_SOURCES.keys())

PROFILES: dict[str, tuple[str, ...]] = {
    "all": _ALL_NAMES,
    "core": _ALL_NAMES,
    "hub": (
        "tokens.css",
        "components.css",
        "theme-init.js",
        "prefs.js",
        "eco-shell.js",
        "ecosystem.json",
    ),
    "tier1": (
        "tokens.css",
        "theme-init.js",
        "prefs.js",
        "qrcode.js",
        "pii-guard.js",
        "share-card.js",
        "report-core.js",
        "ecosystem.json",
    ),
}


@dataclass
class SyncResult:
    dest: Path
    profile: str
    written: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    drifted: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.drifted or self.unexpected)


def read_packaged_asset(name: str) -> bytes:
    rel = ASSET_SOURCES.get(name)
    if rel is None:
        raise KeyError(f"Asset desconhecido em ecobr-kit: {name!r}")
    return resources.files("ecobr_kit").joinpath(rel).read_bytes()


def resolve_selected_assets(
    *,
    profile: str = "all",
    files: Sequence[str] | None = None,
) -> tuple[str, ...]:
    if files is not None:
        selected: list[str] = []
        for item in files:
            if item not in ASSET_SOURCES:
                raise KeyError(f"Asset desconhecido: {item!r}")
            if item not in selected:
                selected.append(item)
        return tuple(selected)

    if profile not in PROFILES:
        valid = ", ".join(sorted(PROFILES))
        raise ValueError(f"Perfil inválido {profile!r}; use um de: {valid}")
    return PROFILES[profile]


def sync_web_assets(
    dest: Path,
    *,
    profile: str = "all",
    files: Sequence[str] | None = None,
    check: bool = False,
    prune_unexpected: bool = True,
) -> SyncResult:
    selected = resolve_selected_assets(profile=profile, files=files)
    selected_set = set(selected)
    result = SyncResult(dest=dest, profile=profile)

    if not check:
        dest.mkdir(parents=True, exist_ok=True)

    for name in selected:
        expected_bytes = read_packaged_asset(name)
        target = dest / name
        if not target.exists():
            if check:
                result.missing.append(name)
            else:
                target.write_bytes(expected_bytes)
                result.written.append(name)
            continue

        current_bytes = target.read_bytes()
        if current_bytes == expected_bytes:
            result.unchanged.append(name)
        elif check:
            result.drifted.append(name)
        else:
            target.write_bytes(expected_bytes)
            result.written.append(name)

    if dest.exists():
        for existing in sorted(dest.iterdir()):
            if not existing.is_file():
                continue
            if existing.name not in selected_set:
                if check:
                    result.unexpected.append(existing.name)
                elif prune_unexpected:
                    existing.unlink()
                    result.removed.append(existing.name)

    return result
