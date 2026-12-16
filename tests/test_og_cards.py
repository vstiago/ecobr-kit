from __future__ import annotations

import builtins
from pathlib import Path

import pytest

from ecobr_kit import (
    OG_HEIGHT,
    OG_WIDTH,
    OgCardSpec,
    generate_og_cards,
    inspect_png_dimensions,
    render_og_card_png,
)


def test_generate_and_inspect_og_cards(tmp_path: Path) -> None:
    specs = [
        OgCardSpec(
            slug="home",
            title="Simulador MEI e Microempresa",
            subtitle="Calcule DAS, Fator R e enquadramento sem sair do aparelho.",
            category="MEI & Negócios",
            pills=("Sem cadastro", "Offline", "Teal"),
            brand_name="mei-br",
            accent_hex="#0F6B6E",
            accent_soft_hex="#E6F5F5",
            accent_ink_hex="#094548",
            emblem_letter="M",
        )
    ]
    files = generate_og_cards(tmp_path / "og", specs, quantize_colors=64)
    assert len(files) == 1
    dims = inspect_png_dimensions(files[0])
    assert dims == (OG_WIDTH, OG_HEIGHT)
    assert files[0].stat().st_size < 120_000


def test_missing_pillow_raises_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name.startswith("PIL"):
            raise ModuleNotFoundError("No module named 'PIL'")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("importlib.import_module", fake_import)
    spec = OgCardSpec(
        slug="x",
        title="Titulo",
        subtitle="Sub",
        category="Cat",
        pills=("A",),
        brand_name="direitos-br",
        accent_hex="#146341",
        accent_soft_hex="#EAF5EF",
        accent_ink_hex="#103E29",
    )
    with pytest.raises(RuntimeError, match=r"ecobr-kit\[graphics\]"):
        render_og_card_png(spec)
