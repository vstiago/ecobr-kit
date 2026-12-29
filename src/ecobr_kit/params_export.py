"""Helpers determinísticos de exportação JSON canônica sem floats e checagem --check."""

from __future__ import annotations

import difflib
import json
import sys
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any


def assert_no_json_floats(obj: Any, path: str = "$") -> None:
    """Rejeita recursivamente valores ``float`` para preservar aritmética decimal exata."""
    if isinstance(obj, bool):
        return
    if isinstance(obj, float):
        raise TypeError(f"Float proibido no JSON canônico em '{path}': {obj!r}.")
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            assert_no_json_floats(key, f"{path}.<key>")
            assert_no_json_floats(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            assert_no_json_floats(item, f"{path}[{idx}]")


def _json_default(value: Any) -> str:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Tipo não serializável em JSON canônico: {type(value).__name__}.")


def dump_canonical_json(
    payload: Any,
    *,
    indent: int | None = 2,
    sort_keys: bool = True,
    ensure_ascii: bool = False,
) -> str:
    """Serializa ``payload`` em JSON determinístico com ``Decimal -> str`` e newline final."""
    assert_no_json_floats(payload)
    return (
        json.dumps(
            payload,
            default=_json_default,
            indent=indent,
            sort_keys=sort_keys,
            ensure_ascii=ensure_ascii,
        )
        + "\n"
    )


def sync_text_targets(
    targets: Mapping[Path, str],
    *,
    check: bool,
    fix_hint: str = "",
) -> int:
    """Grava arquivos UTF-8 ou valida paridade byte-a-byte imprimindo unified_diff no stderr."""
    drifted = False
    for target_path, expected in targets.items():
        if check:
            if not target_path.is_file():
                print(f"[MISSING] {target_path}", file=sys.stderr)
                drifted = True
                continue
            actual = target_path.read_text(encoding="utf-8")
            if actual != expected:
                diff = difflib.unified_diff(
                    actual.splitlines(keepends=True),
                    expected.splitlines(keepends=True),
                    fromfile=str(target_path),
                    tofile=f"{target_path} (esperado)",
                )
                sys.stderr.writelines(diff)
                drifted = True
        else:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(expected, encoding="utf-8")

    if drifted:
        if fix_hint:
            print(fix_hint, file=sys.stderr)
        return 1
    return 0


__all__ = [
    "assert_no_json_floats",
    "dump_canonical_json",
    "sync_text_targets",
]
