"""Interface de linha de comando ``ecobr-kit``."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from ecobr_kit.audit import WebAuditConfig, audit_web_dir
from ecobr_kit.registry import load_ecosystem_registry
from ecobr_kit.sync import PROFILES, sync_web_assets
from ecobr_kit.versions import VersionCheckConfig, check_project_versions


def _parse_extra_regex_args(
    items: Sequence[str],
) -> tuple[dict[str, tuple[str, ...]] | None, str | None]:
    checks: dict[str, list[str]] = {}
    for raw in items:
        if "=" not in raw:
            return None, f"Valor inválido para --extra-regex (esperado REL_PATH=PATTERN): {raw!r}"
        rel_path, pattern = raw.split("=", 1)
        rel_path = rel_path.strip()
        if not rel_path or not pattern.strip():
            return None, f"Valor inválido para --extra-regex (caminho ou padrão vazio): {raw!r}"
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            return None, f"Regex inválida para --extra-regex ({rel_path!r}): {exc}"
        if compiled.groups < 1:
            return (
                None,
                f"Regex em --extra-regex deve conter ao menos 1 grupo de captura: {raw!r}",
            )
        checks.setdefault(rel_path, []).append(pattern)
    return {path: tuple(patterns) for path, patterns in checks.items()}, None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ecobr-kit",
        description="CLI compartilhada do Ecossistema Aberto BR.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync-web", help="Materializa ou verifica assets web em --dest.")
    p_sync.add_argument("--dest", type=Path, required=True, help="Diretório de destino.")
    p_sync.add_argument(
        "--profile",
        choices=sorted(PROFILES.keys()),
        default="all",
        help="Conjunto de assets a materializar.",
    )
    p_sync.add_argument(
        "--check",
        action="store_true",
        help="Verifica divergências sem modificar arquivos.",
    )

    p_audit = sub.add_parser("audit", help="Audita CSP, Zero-CDN, manifesto e SW.")
    p_audit.add_argument("--web-dir", type=Path, required=True, help="Diretório web.")
    p_audit.add_argument("--cache-prefix", default="", help="Prefixo esperado no sw.js.")
    p_audit.add_argument(
        "--allow-host",
        action="append",
        default=[],
        help="Host externo explicitamente permitido.",
    )
    p_audit.add_argument("--no-manifest", action="store_true", help="Pula checagem do manifesto.")
    p_audit.add_argument("--no-sw", action="store_true", help="Pula checagem do sw.js.")
    p_audit.add_argument(
        "--require-all-js-precached",
        action="store_true",
        help="Exige todos os arquivos JS em PRECACHE_URLS.",
    )
    p_audit.add_argument(
        "--require-sw-bypass",
        action="append",
        default=[],
        metavar="PATH",
        help="Prefixo que deve estar em bypassPathPrefixes e fora de PRECACHE_URLS.",
    )

    p_ver = sub.add_parser("check-versions", help="Verifica sincronia de versões do projeto.")
    p_ver.add_argument("--root", type=Path, default=Path("."), help="Raiz do repositório.")
    p_ver.add_argument(
        "--pyproject",
        default="pyproject.toml",
        help="Caminho relativo de pyproject.toml (padrão: pyproject.toml).",
    )
    p_ver.add_argument("--init-file", default=None, help="Caminho relativo de __init__.py.")
    p_ver.add_argument("--mcp-server", default=None, help="Caminho relativo do servidor MCP.")
    p_ver.add_argument("--sw-js", default=None, help="Caminho relativo de sw.js.")
    p_ver.add_argument("--sw-cache-prefix", default=None, help="Prefixo esperado no sw.js.")
    p_ver.add_argument("--index-html", default=None, help="Caminho relativo de index.html.")
    p_ver.add_argument("--expected-mcp-name", default=None, help="Nome esperado em server.json.")
    p_ver.add_argument("--glama-json", default=None, help="Caminho relativo de glama.json.")
    p_ver.add_argument(
        "--expected-maintainer",
        default=None,
        help="Mantenedor esperado em glama.json (padrão: vstiago).",
    )
    p_ver.add_argument(
        "--readme",
        default=None,
        help="Caminho relativo do README (padrão: README.md).",
    )
    p_ver.add_argument(
        "--require-mcp-name-in-readme",
        action="store_true",
        help="Exige marcador mcp-name no README.",
    )
    p_ver.add_argument(
        "--extra-regex",
        action="append",
        default=[],
        metavar="REL_PATH=PATTERN",
        help="Checagem regex adicional (grupo 1 deve igualar a versão).",
    )
    p_ver.add_argument("--no-server-json", action="store_true", help="Ignora server.json.")

    p_reg = sub.add_parser("registry", help="Exibe o registro ecosystem.json em JSON.")
    p_reg.add_argument("--site", default="", help="Filtra por ID de site (ex.: mei).")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "sync-web":
        res = sync_web_assets(args.dest, profile=args.profile, check=args.check)
        if args.check:
            if not res.ok:
                print(
                    json.dumps(
                        {
                            "ok": False,
                            "missing": res.missing,
                            "drifted": res.drifted,
                            "unexpected": res.unexpected,
                        },
                        ensure_ascii=False,
                    ),
                    file=sys.stderr,
                )
                return 1
            print(f"OK ({len(res.unchanged)} assets sincronizados em {args.dest})")
            return 0
        print(
            f"Sincronizado perfil '{args.profile}' em {args.dest}: "
            f"{len(res.written)} gravado(s), {len(res.unchanged)} inalterado(s), "
            f"{len(res.removed)} removido(s)."
        )
        return 0

    if args.command == "audit":
        cfg = WebAuditConfig(
            web_dir=args.web_dir,
            cache_prefix=args.cache_prefix,
            allowed_hosts=tuple(args.allow_host),
            check_manifest=not args.no_manifest,
            check_sw=not args.no_sw,
            require_all_js_precached=args.require_all_js_precached,
            required_sw_bypass_paths=tuple(args.require_sw_bypass),
        )
        issues = audit_web_dir(cfg)
        errors = [item for item in issues if item.level == "error"]
        if errors:
            for item in errors:
                print(f"[ERROR] {item.path} ({item.code}): {item.message}", file=sys.stderr)
            return 1
        print(f"OK (auditoria concluída em {args.web_dir})")
        return 0

    if args.command == "check-versions":
        extra_checks, parse_err = _parse_extra_regex_args(args.extra_regex)
        if parse_err is not None or extra_checks is None:
            print(f"[ERROR] {parse_err}", file=sys.stderr)
            return 2
        ver_cfg = VersionCheckConfig(
            root=args.root,
            pyproject_rel=args.pyproject,
            init_file_rel=args.init_file,
            mcp_server_rel=args.mcp_server,
            sw_js_rel=args.sw_js,
            sw_cache_prefix=args.sw_cache_prefix,
            index_html_rel=args.index_html,
            expected_mcp_name=args.expected_mcp_name,
            glama_json_rel=args.glama_json,
            expected_maintainer=(
                args.expected_maintainer if args.expected_maintainer is not None else "vstiago"
            ),
            readme_rel=args.readme if args.readme is not None else "README.md",
            require_mcp_name_in_readme=args.require_mcp_name_in_readme,
            server_json_rel=None if args.no_server_json else "server.json",
            extra_regex_checks=extra_checks,
        )
        errs = check_project_versions(ver_cfg)
        if errs:
            for err in errs:
                print(f"[VERSION MISMATCH] {err}", file=sys.stderr)
            return 1
        print(f"OK (versões sincronizadas em {args.root})")
        return 0

    if args.command == "registry":
        reg = load_ecosystem_registry()
        if args.site:
            entry = reg.by_id(args.site)
            if entry is None:
                print(f"Site não encontrado: {args.site}", file=sys.stderr)
                return 1
            print(json.dumps(entry.__dict__, ensure_ascii=False, indent=2))
            return 0
        print(
            json.dumps(
                {
                    "schemaVersion": reg.schema_version,
                    "ecosystemName": reg.ecosystem_name,
                    "sites": [s.__dict__ for s in reg.sites],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
