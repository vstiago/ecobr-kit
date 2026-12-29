from __future__ import annotations

from pathlib import Path

import pytest

from ecobr_kit import (
    DataStageMapping,
    RouteSeoMeta,
    render_robots_txt,
    render_route_jsonld,
    rewrite_seo_head,
    stage_data_files,
)

BASE_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <title>Base Title</title>
  <meta name="description" content="Base Desc" />
  <meta name="robots" content="index, follow" />
  <link rel="canonical" href="https://vstiago.github.io/app/" />
  <meta property="og:type" content="website" />
  <meta property="og:title" content="Base OG" />
  <meta property="og:description" content="Base OG Desc" />
  <meta property="og:url" content="https://vstiago.github.io/app/" />
  <meta property="og:image" content="https://vstiago.github.io/app/og.png" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="Base TW" />
  <meta name="twitter:description" content="Base TW Desc" />
  <meta name="twitter:image" content="https://vstiago.github.io/app/og.png" />
  <script id="structured-data" type="application/ld+json">{}</script>
</head>
<body></body>
</html>
"""


def test_stage_data_files_copy_check_and_symlink_rejection(tmp_path: Path) -> None:
    src = tmp_path / "src" / "params.json"
    src.parent.mkdir()
    src.write_text('{"v": 1}\n', encoding="utf-8")
    dest = tmp_path / "dist" / "data" / "params.json"

    assert stage_data_files([DataStageMapping(src=src, dest=dest)], check=False) == [dest]
    assert dest.read_text(encoding="utf-8") == '{"v": 1}\n'
    assert stage_data_files([DataStageMapping(src=src, dest=dest)], check=True) == [dest]

    dest.write_text('{"v": 2}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="divergente"):
        stage_data_files([DataStageMapping(src=src, dest=dest)], check=True)

    link_src = tmp_path / "src" / "link.json"
    link_src.symlink_to(src)
    with pytest.raises(ValueError, match="Symlink"):
        stage_data_files([DataStageMapping(src=link_src, dest=tmp_path / "out.json")])

    link_dest = tmp_path / "dest_link.json"
    link_dest.symlink_to(dest)
    with pytest.raises(ValueError, match="symlink"):
        stage_data_files([DataStageMapping(src=src, dest=link_dest)])

    with pytest.raises(FileNotFoundError):
        stage_data_files([DataStageMapping(src=tmp_path / "missing.json", dest=dest)])


def test_rewrite_seo_head_jsonld_and_robots() -> None:
    jsonld = render_route_jsonld(
        'App "Teste" </script>',
        description="Descrição <segura>",
        url="https://vstiago.github.io/app/rota/",
        faq_items=[("Como funciona?", "100% offline </script>.")],
    )
    assert "</script>" not in jsonld.split("\n", 1)[1].rsplit("\n", 1)[0]
    assert r"<\/script>" in jsonld

    meta = RouteSeoMeta(
        title='Rota & "Cálculo" <2027>',
        description='Desc "aspas" & <tags>',
        canonical_url="https://vstiago.github.io/app/rota/",
        og_image_url="https://vstiago.github.io/app/og-rota.png",
        robots="index, follow",
    )
    rendered = rewrite_seo_head(BASE_HTML, meta, jsonld_script_html=jsonld)
    assert '<title>Rota &amp; "Cálculo" &lt;2027&gt;</title>' in rendered
    assert 'content="Desc &quot;aspas&quot; &amp; &lt;tags&gt;"' in rendered
    assert 'rel="canonical" href="https://vstiago.github.io/app/rota/"' in rendered
    assert "FAQPage" in rendered

    with pytest.raises(ValueError, match="<title>"):
        rewrite_seo_head("<html><head></head></html>", meta)

    robots = render_robots_txt("https://vstiago.github.io/app/")
    assert (
        robots == "User-agent: *\nAllow: /\n\nSitemap: https://vstiago.github.io/app/sitemap.xml\n"
    )
    with pytest.raises(ValueError, match="https://"):
        render_robots_txt("http://vstiago.github.io/app/")
    with pytest.raises(ValueError):
        render_robots_txt("https://vstiago.github.io/app/\nDisallow: /")
    with pytest.raises(ValueError):
        render_robots_txt("https://vstiago.github.io/app /bad")

    jsonld_comment = render_route_jsonld(
        "App <!-- comment -->",
        description="desc",
        url="https://vstiago.github.io/app/",
    )
    assert "<!--" not in jsonld_comment
    assert r"\u003c!--" in jsonld_comment


def test_stage_data_files_parent_symlink_base_dir_and_reversed_meta(tmp_path: Path) -> None:
    src = tmp_path / "src.json"
    src.write_text('{"ok": true}\n', encoding="utf-8")

    # dest.parent symlink rejected (even when pointing inside base_dir)
    base = tmp_path / "site"
    real_sub = base / "real"
    real_sub.mkdir(parents=True)
    link_parent = base / "linked"
    link_parent.symlink_to(real_sub)
    with pytest.raises(ValueError, match="symlink"):
        stage_data_files([DataStageMapping(src=src, dest=link_parent / "a.json")], base_dir=base)

    # base_dir confinement rejects destination outside base_dir
    outside = tmp_path / "outside" / "a.json"
    with pytest.raises(ValueError, match="base_dir"):
        stage_data_files([DataStageMapping(src=src, dest=outside)], base_dir=base)

    # Valid destination inside base_dir passes
    inside = base / "data" / "a.json"
    assert stage_data_files([DataStageMapping(src=src, dest=inside)], base_dir=base) == [inside]
    assert inside.read_text(encoding="utf-8") == '{"ok": true}\n'

    # Reversed attribute order and single quotes in <meta> and <link rel="canonical">
    reversed_html = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <title>Old</title>
  <meta content='Old Desc' name='description' />
  <meta content="noindex" name="robots" />
  <link href='https://vstiago.github.io/old/' rel='canonical' />
  <meta content="website" property="og:type" />
  <meta content="Old OG" property="og:title" />
  <meta content="Old OG Desc" property="og:description" />
  <meta content="https://vstiago.github.io/old/" property="og:url" />
  <meta content="https://vstiago.github.io/old/og.png" property="og:image" />
  <meta content="summary_large_image" name="twitter:card" />
  <meta content="Old TW" name="twitter:title" />
  <meta content="Old TW Desc" name="twitter:description" />
  <meta content="https://vstiago.github.io/old/og.png" name="twitter:image" />
</head>
</html>
"""
    meta = RouteSeoMeta(
        title="Novo Título",
        description='Nova "Desc"',
        canonical_url="https://vstiago.github.io/novo/",
        og_image_url="https://vstiago.github.io/novo/og.png",
    )
    out = rewrite_seo_head(reversed_html, meta)
    assert "<meta content='Nova &quot;Desc&quot;' name='description' />" in out
    assert "<link href='https://vstiago.github.io/novo/' rel='canonical' />" in out
    assert '<meta content="index, follow" name="robots" />' in out
