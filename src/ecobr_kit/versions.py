"""Verificação unificada de paridade de versões e metadados MCP entre arquivos."""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class VersionCheckConfig:
    root: Path
    pyproject_rel: str = "pyproject.toml"
    init_file_rel: str | None = None
    mcp_server_rel: str | None = None
    server_json_rel: str | None = "server.json"
    expected_mcp_name: str | None = None
    glama_json_rel: str | None = None
    expected_maintainer: str = "vstiago"
    readme_rel: str | None = "README.md"
    require_mcp_name_in_readme: bool = False
    index_html_rel: str | None = None
    sw_js_rel: str | None = None
    sw_cache_prefix: str | None = None
    extra_regex_checks: Mapping[str, str | tuple[str, ...]] = field(default_factory=dict)


def _read_pyproject_version(path: Path) -> str:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    version = project.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError(f"Campo [project].version ausente em {path}")
    return version.strip()


def check_project_versions(config: VersionCheckConfig) -> list[str]:
    errors: list[str] = []
    root = config.root
    pyproject_path = root / config.pyproject_rel
    if not pyproject_path.is_file():
        return [f"Arquivo não encontrado: {config.pyproject_rel}"]

    try:
        expected = _read_pyproject_version(pyproject_path)
    except ValueError as exc:
        return [str(exc)]

    if config.init_file_rel:
        init_path = root / config.init_file_rel
        if not init_path.is_file():
            errors.append(f"Arquivo ausente: {config.init_file_rel}")
        else:
            m = re.search(r"""__version__\s*=\s*["']([^"']+)["']""", init_path.read_text("utf-8"))
            if not m or m.group(1) != expected:
                actual = m.group(1) if m else "<ausente>"
                errors.append(f"{config.init_file_rel}: __version__={actual!r} != {expected!r}")

    if config.mcp_server_rel:
        mcp_path = root / config.mcp_server_rel
        if not mcp_path.is_file():
            errors.append(f"Arquivo ausente: {config.mcp_server_rel}")
        else:
            m = re.search(r"""version\s*=\s*["']([^"']+)["']""", mcp_path.read_text("utf-8"))
            if not m or m.group(1) != expected:
                actual = m.group(1) if m else "<ausente>"
                errors.append(f"{config.mcp_server_rel}: version={actual!r} != {expected!r}")

    if config.server_json_rel:
        server_path = root / config.server_json_rel
        if not server_path.is_file():
            errors.append(f"Arquivo ausente: {config.server_json_rel}")
        else:
            try:
                srv = json.loads(server_path.read_text(encoding="utf-8"))
                if not isinstance(srv, dict):
                    errors.append(f"{config.server_json_rel}: objeto JSON raiz esperado.")
                else:
                    if srv.get("version") != expected:
                        errors.append(
                            f"{config.server_json_rel}: version="
                            f"{srv.get('version')!r} != {expected!r}"
                        )
                    packages = srv.get("packages")
                    if not isinstance(packages, list) or not packages:
                        errors.append(
                            f"{config.server_json_rel}: lista 'packages' obrigatória e não vazia."
                        )
                    else:
                        for idx, pkg in enumerate(packages):
                            if not isinstance(pkg, dict) or pkg.get("version") != expected:
                                actual_v = pkg.get("version") if isinstance(pkg, dict) else pkg
                                errors.append(
                                    f"{config.server_json_rel}: packages[{idx}].version="
                                    f"{actual_v!r} != {expected!r}"
                                )
                    if config.expected_mcp_name and srv.get("name") != config.expected_mcp_name:
                        errors.append(
                            f"{config.server_json_rel}: name={srv.get('name')!r} != "
                            f"{config.expected_mcp_name!r}"
                        )
                    desc = srv.get("description", "")
                    if not isinstance(desc, str) or not (1 <= len(desc) <= 100):
                        errors.append(
                            f"{config.server_json_rel}: description deve ter "
                            "entre 1 e 100 caracteres."
                        )
                    if "remotes" in srv:
                        remotes = srv.get("remotes")
                        if not isinstance(remotes, list) or not remotes:
                            errors.append(
                                f"{config.server_json_rel}: lista 'remotes' presente "
                                "não pode ser vazia."
                            )
                        else:
                            for idx, remote in enumerate(remotes):
                                if not isinstance(remote, dict):
                                    errors.append(
                                        f"{config.server_json_rel}: remotes[{idx}] "
                                        f"inválido ({remote!r})."
                                    )
                                    continue
                                url = str(remote.get("url", ""))
                                if remote.get("type") != "streamable-http" or not url.startswith(
                                    "https://"
                                ):
                                    errors.append(
                                        f"{config.server_json_rel}: remotes[{idx}] "
                                        f"inválido ({remote!r})."
                                    )
            except json.JSONDecodeError as exc:
                errors.append(f"{config.server_json_rel}: JSON inválido ({exc}).")

    if config.glama_json_rel:
        glama_path = root / config.glama_json_rel
        if not glama_path.is_file():
            errors.append(f"Arquivo ausente: {config.glama_json_rel}")
        else:
            try:
                glama = json.loads(glama_path.read_text(encoding="utf-8"))
                if not isinstance(glama, dict):
                    errors.append(f"{config.glama_json_rel}: objeto JSON raiz esperado.")
                else:
                    expected_schema = "https://glama.ai/mcp/schemas/server.json"
                    if glama.get("$schema") != expected_schema:
                        errors.append(
                            f"{config.glama_json_rel}: '$schema' deve ser {expected_schema!r}."
                        )
                    maintainers = glama.get("maintainers", [])
                    if config.expected_maintainer and (
                        not isinstance(maintainers, list)
                        or config.expected_maintainer not in maintainers
                    ):
                        errors.append(
                            f"{config.glama_json_rel}: '{config.expected_maintainer}' "
                            "ausente em maintainers."
                        )
            except json.JSONDecodeError as exc:
                errors.append(f"{config.glama_json_rel}: JSON inválido ({exc}).")

    if config.require_mcp_name_in_readme and config.readme_rel and config.expected_mcp_name:
        readme_path = root / config.readme_rel
        if not readme_path.is_file():
            errors.append(f"Arquivo ausente: {config.readme_rel}")
        else:
            marker = f"mcp-name: {config.expected_mcp_name}"
            if marker not in readme_path.read_text(encoding="utf-8"):
                errors.append(f"{config.readme_rel}: marcador {marker!r} ausente.")

    if config.index_html_rel:
        idx_path = root / config.index_html_rel
        if not idx_path.is_file():
            errors.append(f"Arquivo ausente: {config.index_html_rel}")
        else:
            idx_text = idx_path.read_text(encoding="utf-8")
            m = re.search(r"""class=["'][^"']*brand-tag[^"']*["'][^>]*>v([^<]+)<""", idx_text)
            if not m or m.group(1).strip() != expected:
                actual = m.group(1) if m else "<ausente>"
                errors.append(f"{config.index_html_rel}: brand-tag={actual!r} != {expected!r}")

    if config.sw_js_rel and config.sw_cache_prefix:
        sw_path = root / config.sw_js_rel
        if not sw_path.is_file():
            errors.append(f"Arquivo ausente: {config.sw_js_rel}")
        else:
            prefix = re.escape(config.sw_cache_prefix)
            pattern = rf"""CACHE_NAME\s*=\s*["']{prefix}v([^"'-]+)(?:-[^"']*)?["']"""
            m = re.search(pattern, sw_path.read_text(encoding="utf-8"))
            if not m or m.group(1) != expected:
                actual = m.group(1) if m else "<ausente>"
                errors.append(f"{config.sw_js_rel}: CACHE_NAME versão {actual!r} != {expected!r}")

    for rel_path, regex_spec in config.extra_regex_checks.items():
        fpath = root / rel_path
        if not fpath.is_file():
            errors.append(f"Arquivo ausente: {rel_path}")
            continue
        content = fpath.read_text(encoding="utf-8")
        patterns = (regex_spec,) if isinstance(regex_spec, str) else regex_spec
        for regex_pattern in patterns:
            m = re.search(regex_pattern, content)
            if not m or m.lastindex is None or m.lastindex < 1 or m.group(1) != expected:
                actual = (
                    m.group(1)
                    if m and m.lastindex is not None and m.lastindex >= 1
                    else "<ausente>"
                )
                errors.append(f"{rel_path}: versão encontrada {actual!r} != {expected!r}")

    return errors
