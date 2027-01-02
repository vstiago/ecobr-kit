from __future__ import annotations

import json
from pathlib import Path

import pytest

from ecobr_kit import (
    ASSET_SOURCES,
    PROFILES,
    get_site,
    load_ecosystem_registry,
    sync_web_assets,
)
from ecobr_kit.cli import main


def test_registry_loads_all_seven_sites() -> None:
    reg = load_ecosystem_registry()
    assert reg.schema_version == "1.0.0"
    assert [s.id for s in reg.sites] == [
        "portal",
        "direitos",
        "mei",
        "estudante",
        "saude",
        "campo",
        "atlas",
    ]
    mei = get_site("mei")
    assert mei.version == "0.13.0"
    assert mei.modules_count == 28
    assert mei.mcp_tools_count == 28
    assert mei.accent_light == "#0f6b6e"
    estudante = get_site("estudante")
    assert estudante.version == "0.14.0"
    assert estudante.modules_count == 28
    assert estudante.mcp_tools_count == 41
    direitos = get_site("direitos")
    assert direitos.version == "0.25.0"
    assert direitos.modules_count == 46
    saude = get_site("saude")
    assert saude.version == "0.9.2"
    assert saude.modules_count == 32
    assert saude.accent_light == "#b4233d"
    campo = get_site("campo")
    assert campo.version == "0.7.0"
    assert campo.modules_count == 26
    assert campo.mcp_tools_count == 28
    assert campo.accent_light == "#8a5a12"
    atlas = get_site("atlas")
    assert atlas.version == "0.2.1"
    assert atlas.modules_count == 5573

    with pytest.raises(KeyError):
        get_site("inexistente")


def test_sync_web_assets_profiles_and_drift(tmp_path: Path) -> None:
    assert len(ASSET_SOURCES) == 18
    assert len(PROFILES["core"]) == 18
    assert set(PROFILES["hub"]) < set(PROFILES["core"])
    assert set(PROFILES["tier1"]) < set(PROFILES["core"])

    dest = tmp_path / "vendor" / "ecobr"
    res = sync_web_assets(dest, profile="hub")
    assert res.ok
    assert sorted(res.written) == sorted(PROFILES["hub"])

    chk = sync_web_assets(dest, profile="hub", check=True)
    assert chk.ok
    assert sorted(chk.unchanged) == sorted(PROFILES["hub"])

    # Drift detection
    tokens_file = dest / "tokens.css"
    tokens_file.write_text("/* drifted */", encoding="utf-8")
    (dest / "stray.js").write_text("console.log(1);", encoding="utf-8")
    (dest / "ecosystem.json").unlink()

    chk_drift = sync_web_assets(dest, profile="hub", check=True)
    assert not chk_drift.ok
    assert chk_drift.drifted == ["tokens.css"]
    assert chk_drift.missing == ["ecosystem.json"]
    assert chk_drift.unexpected == ["stray.js"]

    # Re-sync repairs drift and prunes stray file
    res_fix = sync_web_assets(dest, profile="hub")
    assert sorted(res_fix.written) == ["ecosystem.json", "tokens.css"]
    assert res_fix.removed == ["stray.js"]
    assert not (dest / "stray.js").exists()
    assert sync_web_assets(dest, profile="hub", check=True).ok


def test_cli_sync_web_and_registry(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dest = tmp_path / "out"
    assert main(["sync-web", "--dest", str(dest), "--profile", "tier1"]) == 0
    assert main(["sync-web", "--dest", str(dest), "--profile", "tier1", "--check"]) == 0

    (dest / "prefs.js").write_text("corrupted", encoding="utf-8")
    assert main(["sync-web", "--dest", str(dest), "--profile", "tier1", "--check"]) == 1

    capsys.readouterr()
    assert main(["registry", "--site", "atlas"]) == 0
    captured = capsys.readouterr().out
    parsed = json.loads(captured)
    assert parsed["id"] == "atlas"
    assert parsed["modules_count"] == 5573
    assert main(["registry", "--site", "nao-existe"]) == 1
