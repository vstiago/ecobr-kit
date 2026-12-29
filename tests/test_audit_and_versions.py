from __future__ import annotations

import json
from pathlib import Path

import pytest

from ecobr_kit import VersionCheckConfig, WebAuditConfig, audit_web_dir, check_project_versions
from ecobr_kit.cli import main


def _create_clean_web_dir(web_dir: Path, prefix: str = "app-teste-") -> None:
    web_dir.mkdir(parents=True, exist_ok=True)
    (web_dir / "icons").mkdir(exist_ok=True)
    (web_dir / "icons" / "icon-192.png").write_bytes(b"png")
    (web_dir / "app.js").write_text("console.log('ok');\n", encoding="utf-8")
    (web_dir / "index.html").write_text(
        """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'" />
  <span class="brand-tag">v1.2.3</span>
</head>
<body>
  <a href="https://vstiago.github.io/mei-br/">MEI</a>
</body>
</html>
""",
        encoding="utf-8",
    )
    (web_dir / "manifest.webmanifest").write_text(
        json.dumps(
            {
                "id": "/app-teste/",
                "name": "App Teste",
                "icons": [{"src": "./icons/icon-192.png", "sizes": "192x192"}],
            }
        ),
        encoding="utf-8",
    )
    (web_dir / "sw.js").write_text(
        f"""
const CACHE_NAME = "{prefix}v1.2.3";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
self.addEventListener("activate", (ev) => {{
  caches.keys().then((keys) => keys.filter((k) => k.startsWith("{prefix}") && k !== CACHE_NAME));
}});
""",
        encoding="utf-8",
    )


def test_audit_web_dir_clean_and_violations(tmp_path: Path) -> None:
    web_dir = tmp_path / "web"
    _create_clean_web_dir(web_dir)

    cfg = WebAuditConfig(
        web_dir=web_dir,
        cache_prefix="app-teste-",
        require_all_js_precached=True,
    )
    assert audit_web_dir(cfg) == []
    assert main(["audit", "--web-dir", str(web_dir), "--cache-prefix", "app-teste-"]) == 0

    # Introduce violations
    (web_dir / "extra.js").write_text("import 'https://fonts.googleapis.com/css';\n", "utf-8")
    (web_dir / "index.html").write_text(
        """<!DOCTYPE html>
<html>
<head>
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'self'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'" />
</head>
<body>
  <p>Garantia ZERO-PII</p>
  <a href="https://vstiago.github.io/direitos-br/" target="_blank">Direitos</a>
</body>
</html>
""",
        encoding="utf-8",
    )
    issues = audit_web_dir(cfg)
    codes = {issue.code for issue in issues}
    assert "forbidden-cdn-host" in codes
    assert "csp-unsafe-inline-script" in codes
    assert "csp-frame-ancestors-meta" in codes
    assert "forbidden-ui-jargon" in codes
    assert "sibling-target-blank" in codes
    assert "sw-js-not-precached" in codes
    assert main(["audit", "--web-dir", str(web_dir), "--cache-prefix", "app-teste-"]) == 1

    # Allowed host escape hatch (e.g., atlas-risco-br)
    allowed_cfg = WebAuditConfig(
        web_dir=web_dir,
        cache_prefix="app-teste-",
        allowed_hosts=("fonts.googleapis.com",),
    )
    assert "forbidden-cdn-host" not in {i.code for i in audit_web_dir(allowed_cfg)}

    # Reject dotfile prefix confusion and path traversal in PRECACHE_URLS / icons
    (web_dir / "sw.js").write_text(
        'const CACHE_NAME = "app-teste-v1.2.3";\n'
        'const PRECACHE_URLS = ["./", "../escape.js", "./.well-known/a.txt"];\n'
        'self.addEventListener("activate", () =>\n'
        '  caches.keys().then(k => k.filter(x => x.startsWith("app-teste-"))));\n',
        encoding="utf-8",
    )
    sw_issues = [i.message for i in audit_web_dir(cfg) if i.code == "sw-missing-precache-target"]
    assert any("../escape.js" in msg for msg in sw_issues)
    assert any("./.well-known/a.txt" in msg for msg in sw_issues)


def test_check_project_versions(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    (root / "src" / "pkg").mkdir(parents=True)
    _create_clean_web_dir(root / "web", prefix="pkg-")
    (root / "pyproject.toml").write_text('[project]\nname="pkg"\nversion="1.2.3"\n', "utf-8")
    (root / "src" / "pkg" / "__init__.py").write_text('__version__ = "1.2.3"\n', "utf-8")
    (root / "src" / "pkg" / "mcp_server.py").write_text(
        'srv = Server("pkg", version="1.2.3")\n', "utf-8"
    )
    (root / "server.json").write_text(
        json.dumps(
            {
                "name": "io.github.vstiago/pkg",
                "description": "Ferramenta determinística offline.",
                "version": "1.2.3",
                "packages": [{"version": "1.2.3"}],
                "remotes": [{"type": "streamable-http", "url": "https://example.org/mcp"}],
            }
        ),
        "utf-8",
    )
    (root / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": ["vstiago"],
            }
        ),
        "utf-8",
    )
    (root / "README.md").write_text("# pkg\n<!-- mcp-name: io.github.vstiago/pkg -->\n", "utf-8")

    cfg = VersionCheckConfig(
        root=root,
        init_file_rel="src/pkg/__init__.py",
        mcp_server_rel="src/pkg/mcp_server.py",
        expected_mcp_name="io.github.vstiago/pkg",
        glama_json_rel="glama.json",
        require_mcp_name_in_readme=True,
        index_html_rel="web/index.html",
        sw_js_rel="web/sw.js",
        sw_cache_prefix="pkg-",
    )
    assert check_project_versions(cfg) == []

    # Reject empty packages/remotes and wrong glama schema
    (root / "server.json").write_text(
        json.dumps(
            {
                "name": "io.github.vstiago/pkg",
                "description": "Ferramenta determinística offline.",
                "version": "1.2.3",
                "packages": [],
                "remotes": [],
            }
        ),
        "utf-8",
    )
    (root / "glama.json").write_text(
        json.dumps({"$schema": "https://example.org/wrong.json", "maintainers": ["vstiago"]}),
        "utf-8",
    )
    schema_errs = check_project_versions(cfg)
    assert any("packages" in e for e in schema_errs)
    assert any("remotes" in e for e in schema_errs)
    assert any("$schema" in e for e in schema_errs)

    # Restore valid server/glama and test sw.js version mismatch
    (root / "server.json").write_text(
        json.dumps(
            {
                "name": "io.github.vstiago/pkg",
                "description": "Ferramenta determinística offline.",
                "version": "1.2.3",
                "packages": [{"version": "1.2.3"}],
            }
        ),
        "utf-8",
    )
    (root / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": ["vstiago"],
            }
        ),
        "utf-8",
    )
    (root / "web" / "sw.js").write_text('const CACHE_NAME = "pkg-v1.0.0";\n', "utf-8")
    errs = check_project_versions(cfg)
    assert len(errs) == 1
    assert "CACHE_NAME" in errs[0]


def test_wave3_r2_audit_and_versions_regressions(tmp_path: Path) -> None:
    web_dir = tmp_path / "web"
    _create_clean_web_dir(web_dir)

    outside_file = tmp_path / "outside.png"
    outside_file.write_bytes(b"secret")
    escape_link = web_dir / "icons" / "escape.png"
    escape_link.symlink_to(outside_file)

    (web_dir / "index.html").write_text(
        """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta http-equiv="Content-Security-Policy"
        content="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'" />
</head>
<body>Zero-PII e ZERO-PII no texto.</body>
</html>
""",
        encoding="utf-8",
    )
    (web_dir / "manifest.webmanifest").write_text(
        json.dumps(
            {
                "id": "/app-teste/",
                "name": "App Teste",
                "icons": [
                    {"src": "./icons/icon-192.png", "sizes": "192x192"},
                    {"src": "//etc/passwd", "sizes": "512x512"},
                    {"src": "./icons/escape.png", "sizes": "256x256"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (web_dir / "sw.js").write_text(
        """
const CACHE_NAME = "app-teste-v1.2.3";
const PRECACHE_URLS = ["./", "./index.html", "./app.js", "//etc/passwd", "./icons/escape.png"];
self.addEventListener("activate", (ev) => {
  caches.keys().then((keys) => keys.filter((k) => k.startsWith("app-teste-") && k !== CACHE_NAME));
});
""",
        encoding="utf-8",
    )

    cfg = WebAuditConfig(
        web_dir=web_dir,
        cache_prefix="app-teste-",
        forbidden_ui_terms=("Zero-PII", "ZERO-PII"),
    )
    issues = audit_web_dir(cfg)
    icon_msgs = [i.message for i in issues if i.code == "manifest-missing-icon"]
    sw_msgs = [i.message for i in issues if i.code == "sw-missing-precache-target"]
    ui_msgs = [i.message for i in issues if i.code == "forbidden-ui-jargon"]
    assert any("/etc/passwd" in msg for msg in icon_msgs)
    assert any("escape.png" in msg for msg in icon_msgs)
    assert any("//etc/passwd" in msg for msg in sw_msgs)
    assert any("./icons/escape.png" in msg for msg in sw_msgs)
    assert len(ui_msgs) == 1

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    (repo / "README.md").write_text("Versão v1.2.3\n", encoding="utf-8")
    (repo / "server.json").write_text(
        json.dumps(
            {
                "version": "1.2.3",
                "packages": ["not-a-dict"],
                "remotes": [42],
            }
        ),
        encoding="utf-8",
    )
    errs = check_project_versions(
        VersionCheckConfig(root=repo, server_json_rel="server.json", readme_rel="README.md")
    )
    assert any("packages[0]" in err for err in errs)
    assert any("remotes[0]" in err for err in errs)


def test_wave3_r3_non_dict_json_guards(tmp_path: Path) -> None:
    web_dir = tmp_path / "web"
    _create_clean_web_dir(web_dir)
    (web_dir / "manifest.webmanifest").write_text("[]", encoding="utf-8")
    issues = audit_web_dir(WebAuditConfig(web_dir=web_dir, cache_prefix="app-teste-"))
    assert any(
        i.code == "manifest-invalid-json" and "Objeto JSON raiz esperado" in i.message
        for i in issues
    )

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    (repo / "README.md").write_text("Versão v1.2.3\n", encoding="utf-8")
    (repo / "server.json").write_text("[]", encoding="utf-8")
    (repo / "glama.json").write_text("[]", encoding="utf-8")
    errs = check_project_versions(
        VersionCheckConfig(
            root=repo,
            server_json_rel="server.json",
            glama_json_rel="glama.json",
            readme_rel="README.md",
        )
    )
    assert any("server.json: objeto JSON raiz esperado" in e for e in errs)
    assert any("glama.json: objeto JSON raiz esperado" in e for e in errs)

    (repo / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": "vstiago",
            }
        ),
        encoding="utf-8",
    )
    errs_str = check_project_versions(
        VersionCheckConfig(
            root=repo,
            server_json_rel=None,
            glama_json_rel="glama.json",
            expected_maintainer="vstiago",
            readme_rel="README.md",
        )
    )
    assert any("ausente em maintainers" in e for e in errs_str)

    (repo / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": None,
            }
        ),
        encoding="utf-8",
    )
    errs_null = check_project_versions(
        VersionCheckConfig(
            root=repo,
            server_json_rel=None,
            glama_json_rel="glama.json",
            expected_maintainer="vstiago",
            readme_rel="README.md",
        )
    )
    assert any("ausente em maintainers" in e for e in errs_null)


def test_cli_check_versions_full_config_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "cli_proj"
    (root / "src" / "pkg").mkdir(parents=True)
    _create_clean_web_dir(root / "web", prefix="pkg-")
    (root / "pyproject.toml").write_text('[project]\nname="pkg"\nversion="1.2.3"\n', "utf-8")
    (root / "src" / "pkg" / "__init__.py").write_text('__version__ = "1.2.3"\n', "utf-8")
    (root / "src" / "pkg" / "mcp_server.py").write_text(
        'srv = Server("pkg", version="1.2.3")\n', "utf-8"
    )
    (root / "server.json").write_text(
        json.dumps(
            {
                "name": "io.github.vstiago/pkg",
                "description": "Ferramenta determinística offline.",
                "version": "1.2.3",
                "packages": [{"version": "1.2.3"}],
            }
        ),
        "utf-8",
    )
    (root / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": ["alice"],
            }
        ),
        "utf-8",
    )
    (root / "DOCS.md").write_text(
        "# pkg\n<!-- mcp-name: io.github.vstiago/pkg -->\nrelease=1.2.3\n",
        "utf-8",
    )

    base_args = [
        "check-versions",
        "--root",
        str(root),
        "--init-file",
        "src/pkg/__init__.py",
        "--mcp-server",
        "src/pkg/mcp_server.py",
        "--expected-mcp-name",
        "io.github.vstiago/pkg",
        "--glama-json",
        "glama.json",
        "--expected-maintainer",
        "alice",
        "--readme",
        "DOCS.md",
        "--require-mcp-name-in-readme",
        "--index-html",
        "web/index.html",
        "--sw-js",
        "web/sw.js",
        "--sw-cache-prefix",
        "pkg-",
        "--extra-regex",
        "DOCS.md=release=([0-9.]+)",
    ]
    assert main(base_args) == 0

    # Pattern mismatch on --extra-regex (including splitting on the first '=' only)
    (root / "DOCS.md").write_text(
        "# pkg\n<!-- mcp-name: io.github.vstiago/pkg -->\nrelease=9.9.9\n",
        "utf-8",
    )
    capsys.readouterr()
    assert main(base_args) == 1
    assert "9.9.9" in capsys.readouterr().err

    # Maintainer mismatch & default maintainer ("vstiago") when flag omitted
    (root / "DOCS.md").write_text(
        "# pkg\n<!-- mcp-name: io.github.vstiago/pkg -->\nrelease=1.2.3\n",
        "utf-8",
    )
    assert main([a for a in base_args if a not in {"--expected-maintainer", "alice"}]) == 1
    assert "vstiago" in capsys.readouterr().err

    # Missing mcp-name marker in custom readme
    (root / "DOCS.md").write_text("# pkg\nrelease=1.2.3\n", "utf-8")
    assert main(base_args) == 1
    assert "mcp-name" in capsys.readouterr().err

    # MCP server version mismatch
    (root / "DOCS.md").write_text(
        "# pkg\n<!-- mcp-name: io.github.vstiago/pkg -->\nrelease=1.2.3\n",
        "utf-8",
    )
    (root / "src" / "pkg" / "mcp_server.py").write_text(
        'srv = Server("pkg", version="0.1.0")\n', "utf-8"
    )
    assert main(base_args) == 1
    assert "mcp_server.py" in capsys.readouterr().err

    # Malformed --extra-regex inputs exit with code 2 and clear stderr message
    for bad in ["no-equals-sign", "=([0-9.]+)", "DOCS.md=", "   =([0-9.]+)", "DOCS.md=   "]:
        capsys.readouterr()
        assert main(["check-versions", "--root", str(root), "--extra-regex", bad]) == 2
        assert "--extra-regex" in capsys.readouterr().err


def test_audit_sw_bypass_invariant(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    web_dir = tmp_path / "web"
    _create_clean_web_dir(web_dir)
    zarc_dir = web_dir / "data" / "zarc"
    zarc_dir.mkdir(parents=True)
    (zarc_dir / "mt.json.gz").write_bytes(b"gz")

    sw_ok = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: ["/data/zarc/"],
});
"""
    (web_dir / "sw.js").write_text(sw_ok, encoding="utf-8")

    # Normalized variants all match /data/zarc/
    for variant in ("./data/zarc/", "/data/zarc/", "data/zarc/"):
        issues = audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=(variant,),
            )
        )
        assert issues == [], f"{variant}: {issues}"

    assert (
        main(
            [
                "audit",
                "--web-dir",
                str(web_dir),
                "--cache-prefix",
                "app-teste-",
                "--require-sw-bypass",
                "./data/zarc/",
            ]
        )
        == 0
    )

    # Missing bypass prefix + bypassed shard leaked into PRECACHE_URLS
    sw_bad = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js", "./data/zarc/mt.json.gz"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: ["/api/"],
});
"""
    (web_dir / "sw.js").write_text(sw_bad, encoding="utf-8")
    issues_bad = audit_web_dir(
        WebAuditConfig(
            web_dir=web_dir,
            cache_prefix="app-teste-",
            required_sw_bypass_paths=("data/zarc/",),
        )
    )
    codes = {item.code for item in issues_bad}
    assert "sw-missing-bypass-prefix" in codes
    assert "sw-bypass-in-precache" in codes

    capsys.readouterr()
    assert (
        main(
            [
                "audit",
                "--web-dir",
                str(web_dir),
                "--cache-prefix",
                "app-teste-",
                "--require-sw-bypass",
                "/data/zarc/",
            ]
        )
        == 1
    )
    err_out = capsys.readouterr().err
    assert "sw-missing-bypass-prefix" in err_out
    assert "sw-bypass-in-precache" in err_out

    # Line-commented bypassPathPrefixes MUST fail
    sw_line_comment = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  // bypassPathPrefixes: ["./data/zarc/"],
});
"""
    (web_dir / "sw.js").write_text(sw_line_comment, encoding="utf-8")
    codes_line = {
        i.code
        for i in audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=("./data/zarc/",),
            )
        )
    }
    assert "sw-missing-bypass-prefix" in codes_line

    # Block-commented bypassPathPrefixes MUST fail
    sw_block_comment = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  /* bypassPathPrefixes: ["./data/zarc/"], */
});
"""
    (web_dir / "sw.js").write_text(sw_block_comment, encoding="utf-8")
    codes_block = {
        i.code
        for i in audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=("./data/zarc/",),
            )
        )
    }
    assert "sw-missing-bypass-prefix" in codes_block

    # Unreferenced const array MUST fail
    sw_unref = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
const VERIFIED_DATA_BYPASS_PATHS = ["./data/zarc/"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
});
"""
    (web_dir / "sw.js").write_text(sw_unref, encoding="utf-8")
    codes_unref = {
        i.code
        for i in audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=("./data/zarc/",),
            )
        )
    }
    assert "sw-missing-bypass-prefix" in codes_unref

    # Fake prefix ./data/zarc-fake/ MUST NOT match ./data/zarc/
    sw_fake = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: ["./data/zarc-fake/"],
});
"""
    (web_dir / "sw.js").write_text(sw_fake, encoding="utf-8")
    codes_fake = {
        i.code
        for i in audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=("./data/zarc/",),
            )
        )
    }
    assert "sw-missing-bypass-prefix" in codes_fake

    # Identifier-referenced const array with spread/template entries MUST pass
    sw_ident = """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
const VERIFIED_DATA_BYPASS_PATHS = [
  "./data/zarc/", // keeps literal while comment is ignored
  ...VALID_UFS.map((u) => `./data/${u}.json.gz`),
];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: VERIFIED_DATA_BYPASS_PATHS,
});
"""
    (web_dir / "sw.js").write_text(sw_ident, encoding="utf-8")
    assert (
        audit_web_dir(
            WebAuditConfig(
                web_dir=web_dir,
                cache_prefix="app-teste-",
                required_sw_bypass_paths=("./data/zarc/",),
            )
        )
        == []
    )

    # Strings containing https:// MUST NOT be truncated as line comments
    from ecobr_kit.audit import extract_bypass_path_prefixes, extract_precache_urls

    sw_urls = """
const PRECACHE_URLS = [
  "https://example.com/app.js", // trailing comment
  "./index.html",
];
const CFG = {
  bypassPathPrefixes: ["https://example.com/data/", "./data/zarc/"],
};
"""
    assert extract_precache_urls(sw_urls) == ["https://example.com/app.js", "./index.html"]
    assert extract_bypass_path_prefixes(sw_urls) == [
        "https://example.com/data/",
        "./data/zarc/",
    ]


def test_hardening_031_audit_and_cli_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 1. --require-sw-bypass without trailing slash matches "/data/zarc/"
    web_dir = tmp_path / "web"
    _create_clean_web_dir(web_dir)
    zarc_dir = web_dir / "data" / "zarc"
    zarc_dir.mkdir(parents=True)
    (zarc_dir / "mt.json.gz").write_bytes(b"gz")
    (web_dir / "sw.js").write_text(
        """
const CACHE_NAME = "app-teste-v1.0.0";
const PRECACHE_URLS = ["./", "./index.html", "./app.js"];
EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "app-teste-",
  cacheName: CACHE_NAME,
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: ["/data/zarc/"],
});
""",
        encoding="utf-8",
    )
    assert (
        main(
            [
                "audit",
                "--web-dir",
                str(web_dir),
                "--cache-prefix",
                "app-teste-",
                "--require-sw-bypass",
                "data/zarc",
            ]
        )
        == 0
    )

    # 2. Invalid regex and missing capture group exit with code 2
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "custom.toml").write_text('[project]\nname="demo"\nversion="2.0.0"\n', "utf-8")
    (repo / "README.md").write_text(
        "# demo\n<!-- mcp-name: io.github.vstiago/demo -->\nrelease=2.0.0\ntag=v2.0.0\n",
        "utf-8",
    )
    (repo / "glama.json").write_text(
        json.dumps(
            {
                "$schema": "https://glama.ai/mcp/schemas/server.json",
                "maintainers": ["someone-else"],
            }
        ),
        "utf-8",
    )
    for bad_regex in ("README.md=[unclosed", "README.md=release=[0-9.]+"):
        capsys.readouterr()
        assert (
            main(
                [
                    "check-versions",
                    "--root",
                    str(repo),
                    "--pyproject",
                    "custom.toml",
                    "--no-server-json",
                    "--extra-regex",
                    bad_regex,
                ]
            )
            == 2
        )
        assert "--extra-regex" in capsys.readouterr().err

    # 3. Multiple --extra-regex on same REL_PATH, --pyproject, default --readme,
    #    and --expected-maintainer "" disabling maintainer check
    assert (
        main(
            [
                "check-versions",
                "--root",
                str(repo),
                "--pyproject",
                "custom.toml",
                "--no-server-json",
                "--glama-json",
                "glama.json",
                "--expected-maintainer",
                "",
                "--expected-mcp-name",
                "io.github.vstiago/demo",
                "--require-mcp-name-in-readme",
                "--extra-regex",
                "README.md=release=([0-9.]+)",
                "--extra-regex",
                "README.md=tag=v([0-9.]+)",
            ]
        )
        == 0
    )

    # 4. If second pattern on same REL_PATH mismatches, check MUST fail (no silent overwrite)
    (repo / "README.md").write_text(
        "# demo\n<!-- mcp-name: io.github.vstiago/demo -->\nrelease=2.0.0\ntag=v9.9.9\n",
        "utf-8",
    )
    capsys.readouterr()
    assert (
        main(
            [
                "check-versions",
                "--root",
                str(repo),
                "--pyproject",
                "custom.toml",
                "--no-server-json",
                "--extra-regex",
                "README.md=release=([0-9.]+)",
                "--extra-regex",
                "README.md=tag=v([0-9.]+)",
            ]
        )
        == 1
    )
    assert "9.9.9" in capsys.readouterr().err
