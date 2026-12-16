from __future__ import annotations

from pathlib import Path

from ecobr_kit import (
    ASSET_SOURCES,
    NotFoundLink,
    NotFoundPageConfig,
    SitemapEntry,
    WebAuditConfig,
    audit_web_dir,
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

SAMPLE_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <title>Teste</title>
  <link rel="stylesheet" href="./styles.css" />
  <link rel="manifest" href="manifest.webmanifest" />
  <style>
    /* Comentario */
    .box { width: calc(100% - 1rem); color: #146341; }
  </style>
</head>
<body>
  <section id="hero-section" data-note="x > y">
    <section id="hero-inner"><p>Inner</p><br><img src="./a.png" alt="a"></section>
  </section>
  <main id="main">
    <div id="form-panel-keep" hidden>
      <div class="nested"><span>Manter</span></div>
    </div>
    <div id="form-panel-drop">
      <div class="nested"><section>Apagar</section></div>
    </div>
    <div id="results-root">Antigo</div>
  </main>
  <!-- comentario html -->
  <pre>  linha 1
    linha 2  </pre>
  <script type="module" src="./app.js"></script>
  <script>
    const msg = "<div>não tocar</div>";
  </script>
</body>
</html>
"""


def test_html_parser_nested_pruning_and_balanced_tags() -> None:
    span = find_element_span(SAMPLE_HTML, element_id="hero-section")
    assert span is not None
    assert span.tag == "section"

    pruned = remove_elements_by_id(SAMPLE_HTML, ["hero-section", "form-panel-drop"])
    assert "hero-section" not in pruned
    assert "hero-inner" not in pruned
    assert "form-panel-drop" not in pruned
    assert "Manter" in pruned
    assert check_balanced_tags(pruned) == []

    unhidden = set_element_hidden(pruned, "form-panel-keep", hidden=False)
    assert '<div id="form-panel-keep">' in unhidden
    rehidden = set_element_hidden(unhidden, "form-panel-keep", hidden=True)
    assert "hidden" in rehidden

    replaced = replace_element_inner_html(rehidden, "results-root", "<p>Novo</p>")
    assert '<div id="results-root"><p>Novo</p></div>' in replaced

    inserted = insert_after_element(replaced, "results-root", '<section id="faq">FAQ</section>')
    assert '<div id="results-root"><p>Novo</p></div><section id="faq">FAQ</section>' in inserted
    assert check_balanced_tags(inserted) == []


def test_rewrite_urls_and_safe_minification() -> None:
    rewritten = rewrite_relative_asset_urls(SAMPLE_HTML, prefix="../")
    assert 'href="../styles.css"' in rewritten
    assert 'src="../app.js"' in rewritten
    assert 'href="../manifest.webmanifest"' in rewritten

    minified_css = minify_css("/* c */\n.a { margin: 0px 4px; width: calc(100% - 8px); }\n")
    assert "/* c */" not in minified_css
    assert "calc(100% - 8px)" in minified_css
    assert minified_css.endswith("}")

    minified_html = minify_html(SAMPLE_HTML)
    assert "<!-- comentario html -->" not in minified_html
    assert "  linha 1\n    linha 2  " in minified_html
    assert 'const msg = "<div>não tocar</div>";' in minified_html
    assert "width:calc(100% - 1rem)" in minified_html


def test_sitemap_and_404_generation(tmp_path: Path) -> None:
    assert len(ASSET_SOURCES) == 16
    xml = render_sitemap_xml(
        [
            SitemapEntry(loc="https://vstiago.github.io/app/", changefreq="weekly", priority="1.0"),
            SitemapEntry(loc="https://vstiago.github.io/app/calc/", lastmod="2026-12-16"),
        ]
    )
    assert "<loc>https://vstiago.github.io/app/</loc>" in xml
    assert "<lastmod>2026-12-15</lastmod>" in xml
    assert "<lastmod>2026-12-16</lastmod>" in xml

    html_404 = render_404_html(
        NotFoundPageConfig(
            app_name="estudante-br",
            home_url="/estudante-br/",
            theme_init_src="/estudante-br/js/theme-init.js",
            tokens_css_href="/estudante-br/vendor/ecobr/tokens.css",
            site_id="estudante",
            links=(
                NotFoundLink(label="Simulador SISU", href="/estudante-br/sisu/"),
                NotFoundLink(label="Cotas", href="/estudante-br/cotas/"),
            ),
        )
    )
    assert 'data-eco-site="estudante"' in html_404
    assert 'meta name="robots" content="noindex"' in html_404
    assert "script-src 'self'" in html_404
    assert "/estudante-br/sisu/" in html_404

    web_dir = tmp_path / "web"
    web_dir.mkdir()
    (web_dir / "index.html").write_text(html_404, encoding="utf-8")
    issues = audit_web_dir(
        WebAuditConfig(
            web_dir=web_dir,
            check_manifest=False,
            check_sw=False,
        )
    )
    assert issues == []


def test_web_builder_v011_edge_cases() -> None:
    # 1. set_element_hidden must not corrupt class/title containing 'hidden'
    tricky = '<section id="x" class="card hidden" title="is hidden here" hidden><p>Oi</p></section>'
    shown = set_element_hidden(tricky, "x", hidden=False)
    assert shown == '<section id="x" class="card hidden" title="is hidden here"><p>Oi</p></section>'
    hidden_again = set_element_hidden(shown, "x", hidden=True)
    assert 'class="card hidden"' in hidden_again
    assert 'title="is hidden here"' in hidden_again
    assert hidden_again.endswith(" hidden><p>Oi</p></section>")

    # 2. find_element_span on unclosed optional-end-tag child keeps parent closing tag intact
    unclosed = '<div id="outer"><p id="target">Hello<p>World</div>'
    span = find_element_span(unclosed, element_id="target")
    assert span is not None
    assert unclosed[span.start_offset : span.end_offset] == '<p id="target">Hello<p>World'
    assert remove_elements_by_id(unclosed, ["target"]) == '<div id="outer"></div>'

    # 3. minify_css preserves descendant :not and strings
    css_in = '.panel :not(.hidden) { content: "a: b, c;"; margin: 0px 4px; }\n'
    css_out = minify_css(css_in)
    assert css_out == '.panel :not(.hidden){content:"a: b, c;";margin:0px 4px}'

    # 4. minify_html preserves inline element spacing and compacts JSON-LD
    html_in = (
        '<script type="application/ld+json">\n  { "name": "Teste", "items": [1, 2] }\n</script>\n'
        '<p><strong>Aviso:</strong> <span>Texto</span> e <a href="/">Link A</a> '
        '<a href="/b">Link B</a></p>\n'
        "<div>\n  <section><p>Bloco</p></section>\n</div>"
    )
    html_out = minify_html(html_in)
    assert '{"name":"Teste","items":[1,2]}' in html_out
    assert "<strong>Aviso:</strong> <span>Texto</span>" in html_out
    assert '<a href="/">Link A</a> <a href="/b">Link B</a>' in html_out
    assert "<div><section><p>Bloco</p></section></div>" in html_out

    # 5. check_balanced_tags detects prematurely closed tags even when net count is zero
    assert check_balanced_tags("</div><div>") != []

    # 6. JSON-LD </ breakout sequences are escaped inside inline ld+json scripts
    ld_html = (
        '<script type="application/ld+json">{"text": "x<\\/script>y", "sub": "a</head>b"}</script>'
    )
    ld_out = minify_html(ld_html)
    assert r"x<\/script>y" in ld_out
    assert r"a<\/head>b" in ld_out
    assert ld_out.count("</script>") == 1
