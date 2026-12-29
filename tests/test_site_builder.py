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
