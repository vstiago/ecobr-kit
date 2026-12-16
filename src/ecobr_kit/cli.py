"""Interface de linha de comando ``ecobr-kit``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from ecobr_kit.audit import WebAuditConfig, audit_web_dir
from ecobr_kit.registry import load_ecosystem_registry
from ecobr_kit.sync import PROFILES, sync_web_assets
from ecobr_kit.versions import VersionCheckConfig, check_project_versions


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

    p_ver = sub.add_parser("check-versions", help="Verifica sincronia de versões do projeto.")
    p_ver.add_argument("--root", type=Path, default=Path("."), help="Raiz do repositório.")
    p_ver.add_argument("--init-file", default=None, help="Caminho relativo de __init__.py.")
    p_ver.add_argument("--sw-js", default=None, help="Caminho relativo de sw.js.")
    p_ver.add_argument("--sw-cache-prefix", default=None, help="Prefixo esperado no sw.js.")
    p_ver.add_argument("--index-html", default=None, help="Caminho relativo de index.html.")
    p_ver.add_argument("--expected-mcp-name", default=None, help="Nome esperado em server.json.")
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
        ver_cfg = VersionCheckConfig(
            root=args.root,
            init_file_rel=args.init_file,
            sw_js_rel=args.sw_js,
            sw_cache_prefix=args.sw_cache_prefix,
            index_html_rel=args.index_html,
            expected_mcp_name=args.expected_mcp_name,
            server_json_rel=None if args.no_server_json else "server.json",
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
