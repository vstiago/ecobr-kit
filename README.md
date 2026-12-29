# ecobr-kit

Kit compartilhado do **Ecossistema Aberto BR** (`vstiago.github.io`, `direitos-br`, `mei-br`, `estudante-br`, `saude-br`, `campo-br` e `atlas-risco-br`): sistema de design acessível, módulos JS 100% offline/sem cadastro, registro canônico de portais e utilitários Python para build estático de PWAs.

> **Biblioteca companheira de runtime:** o núcleo Python compartilhado (`Decimal`, Zero-PII, citações, normativa TOML, snapshots seguros e ICS) vive em [`ecobr-core`](https://github.com/vstiago/ecobr-core) (`v0.1.3` no PyPI — dependência estrita `pydantic>=2.10,<3`, extra opcional `[mcp]`), desacoplado do ferramental dev/build-time de `ecobr-kit`.

## Garantias de Arquitetura e Privacidade

- **Zero CDN e funcionamento offline completo:** todos os assets CSS/JS rodam integralmente a partir de `self` (`CSP script-src 'self'`).
- **Aritmética decimal exata:** utilitários BigInt com arredondamento `ROUND_HALF_UP` compatíveis com `decimal.Decimal` do Python (`decimal-math.js`).
- **Proteção contra dados pessoais no navegador:** validação de chaves e padrões (`pii-guard.js`) impedindo que CPF, CNPJ, NIS, e-mail, telefone ou CEP entrem em links compartilhados, cartões PNG ou chamadas WebMCP.
- **Zero dependências obrigatórias em runtime:** apenas stdlib Python 3.12+; `pillow>=11.0` é opcional via extra `ecobr-kit[graphics]`.

## Instalação via `uv`

Adicione ao `pyproject.toml` do repositório consumidor (fixando uma tag SemVer):

```toml
[dependency-groups]
web = [
  "ecobr-kit[graphics] @ git+https://github.com/vstiago/ecobr-kit.git@v0.3.2",
]
dev = [
  "ecobr-kit @ git+https://github.com/vstiago/ecobr-kit.git@v0.3.2",
]
```

## CLI

```bash
# Sincronizar assets compartilhados para uma pasta local (perfis: all | core | hub | tier1)
uv run ecobr-kit sync-web --dest web/vendor/ecobr --profile core

# Verificar no CI que nenhum arquivo divergiu dos assets do ecobr-kit
uv run ecobr-kit sync-web --dest web/vendor/ecobr --profile core --check

# Auditar diretório web (CSP, zero-CDN, manifest.id, precache do sw.js, bypass de shards)
uv run ecobr-kit audit --web-dir web --cache-prefix meu-app- --require-sw-bypass ./data/zarc/

# Validar sincronização de versões (pyproject.toml, __init__.py, server.json, sw.js, index.html)
uv run ecobr-kit check-versions --root .

# Inspecionar registro canônico do ecossistema
uv run ecobr-kit registry
```

## Ativos Web (`src/ecobr_kit/assets/`)

- `css/tokens.css` e `css/components.css`: paleta editorial, presets `--civic-green*` por portal (`data-eco-site`), tema claro/escuro (`ecobr:theme`), escala de fonte (`ecobr:font`), estilos de `@media print`, Micro-Bar, `<dialog>`, Paleta `⌘K` e tabela comparativa.
- `js/theme-init.js` e `js/prefs.js`: inicialização síncrona sem FOUC + gerenciamento reativo (`storage`, `pageshow`, `prefers-color-scheme`) de tema e tamanho de fonte.
- `js/eco-shell.js`: renderização da Micro-Bar a partir de `ecosystem.json` e Paleta `⌘K` acessível.
- `js/qrcode.js`: encoder ISO/IEC 18004 puro (modo Byte, ECC-L, versões 1–20).
- `js/pii-guard.js`, `js/decimal-math.js`, `js/share-state-core.js`, `js/share-card.js`, `js/report-core.js`, `js/shared-state-core.js`, `js/compare-core.js`, `js/webmcp-core.js`.
- `js/catalog-loader.js`: validação estrita de URLs de datasets, integridade SHA-256/tamanho antes de descompressão gzip limitada (anti-bomb) e Cache API resiliente.
- `js/text-params.js`: normalização textual PT-BR (`foldText`/`normalizeText`), seleção versionada de parâmetros por data (`selectParamsByDate`) e exponenciação exata `BigInt` (`powScaledBigInt`).
- `js/sw-runtime.js`: runtime de Service Worker com exigência explícita de `cachePrefix` único por aplicativo para não apagar caches de repositórios irmãos sob o mesmo domínio `vstiago.github.io`.
- `registry/ecosystem.json`: catálogo único de URLs, versões, contagens de ferramentas/módulos e metadados MCP do hub central e dos 5 portais temáticos.

## API Python (`ecobr_kit`)

- `ecobr_kit.registry`: modelos tipados e leitura de `ecosystem.json`.
- `ecobr_kit.sync`: materialização e verificação determinística de assets (`sync_web_assets`, 18 assets nos perfis `all`/`core`).
- `ecobr_kit.params_export`: rejeição recursiva de `float`, `dump_canonical_json` (`Decimal -> str`) e `sync_text_targets` byte-exato com `unified_diff`.
- `ecobr_kit.site_builder`: staging seguro de dados (`stage_data_files`), reescrita estrita de `<head>` SEO/OG/Twitter (`rewrite_seo_head`), JSON-LD seguro (`render_route_jsonld`) e `render_robots_txt`.
- `ecobr_kit.parity`: validação Node.js >= 22 (`assert_node_available`), `norm_decimal` e `NodeParityRunner` para paridade Python ↔ JS (ESM).
- `ecobr_kit.web_builder`: parser HTML5 baseado em `html.parser.HTMLParser` para localização exata de elementos por `id`, remoção segura com preservação de tags aninhadas, ocultação/injeção de blocos, reescrita de URLs relativas, minificação segura de HTML/CSS, `sitemap.xml` e `404.html`.
- `ecobr_kit.og_cards`: renderização de cartões Open Graph 1200×630 quantizados em até 64 cores (`ecobr-kit[graphics]`) e inspeção PNG via stdlib.
- `ecobr_kit.audit`: auditoria automatizada de CSP, Zero-CDN, manifesto PWA, Service Worker e invariante `--require-sw-bypass` para shards verificados (análise estática com remoção de comentários JS; spreads/templates dinâmicos não são expandidos, então prefira prefixos de diretório literais como `"./data/zarc/"`).
- `ecobr_kit.versions`: verificação de paridade de versões entre código, manifesto de servidor MCP e interface.

## Workflows Reutilizáveis (`.github/workflows/`)

- `reusable-ci.yml`: lint/format Ruff, mypy, checagens extras, `node --check`, `tsc`, pytest e smoke checks (actions fixadas por commit SHA e inputs via `env:`).
- `reusable-pages.yml`: build estático + deploy GitHub Pages com permissões mínimas (`pages: write`/`id-token: write` restritos ao job `deploy`).
- `reusable-release.yml`: validação tag × versão, `uv build`, publicação PyPI via OIDC e GitHub Release com `SHA256SUMS` e `--repo "$GITHUB_REPOSITORY"`.
- **Segurança de callers:** inputs `*-command` (`extra-check-command`, `smoke-command`, `build-command`, `verify-wheel-command`) devem receber exclusivamente comandos literais/confiáveis codificados no workflow chamador (nunca metadados não confiáveis de PR/issue).
