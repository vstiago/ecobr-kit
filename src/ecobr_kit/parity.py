"""Runner compartilhado de testes de paridade Python <-> Node.js (ESM)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any


def assert_node_available(min_major: int = 22) -> str:
    """Garante presença de Node.js ``>= min_major`` e retorna o caminho do binário."""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError(f"Node.js >= {min_major} não encontrado no PATH.")
    proc = subprocess.run(
        [node, "--version"],
        capture_output=True,
        text=True,
        timeout=15.0,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Falha ao verificar versão do Node.js: {proc.stderr.strip()}")
    match = re.match(r"^v?(\d+)\.", proc.stdout.strip())
    if match is None:
        raise RuntimeError(f"Versão do Node.js não reconhecida: {proc.stdout.strip()!r}")
    major = int(match.group(1))
    if major < min_major:
        raise RuntimeError(
            f"Node.js >= {min_major} obrigatório (encontrado v{major}: {proc.stdout.strip()})."
        )
    return node


def norm_decimal(val: Decimal | str | None, places: int | None = None) -> str | None:
    """Normaliza Decimal/str/None para string fixa exata (``ROUND_HALF_UP`` se ``places`` dado)."""
    if val is None:
        return None
    dec = val if isinstance(val, Decimal) else Decimal(str(val))
    if places is not None:
        quantum = Decimal(1).scaleb(-places)
        dec = dec.quantize(quantum, rounding=ROUND_HALF_UP)
    if dec.is_zero():
        dec = abs(dec)
    return format(dec, "f")


class NodeParityRunner:
    """Executa scripts ESM em Node.js com payload JSON via stdin e erros claros."""

    def __init__(self, cwd: Path, *, min_node_major: int = 22) -> None:
        self.cwd = cwd
        self.node_bin = assert_node_available(min_major=min_node_major)

    def run_esm(
        self,
        js_code: str,
        payload: Any = None,
        *,
        timeout: float = 60.0,
    ) -> Any:
        stdin_text = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
        try:
            proc = subprocess.run(
                [self.node_bin, "--input-type=module", "-e", js_code],
                input=stdin_text,
                capture_output=True,
                text=True,
                cwd=str(self.cwd),
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"NodeParityRunner excedeu timeout de {timeout}s.") from exc
        if proc.returncode != 0:
            raise RuntimeError(
                f"Falha Node.js (exit {proc.returncode}):\n"
                f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
            )
        out = proc.stdout.strip()
        return json.loads(out) if out else None


__all__ = [
    "NodeParityRunner",
    "assert_node_available",
    "norm_decimal",
]
