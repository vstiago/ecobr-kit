from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from ecobr_kit import (
    NodeParityRunner,
    assert_no_json_floats,
    assert_node_available,
    dump_canonical_json,
    norm_decimal,
    sync_text_targets,
)


def test_assert_no_json_floats_and_dump_canonical_json() -> None:
    assert_no_json_floats({"a": [Decimal("1.50"), True, None, "texto", 42]})
    with pytest.raises(TypeError, match=r"float|Float"):
        assert_no_json_floats({"b": [1, {"c": 1.25}]})
    with pytest.raises(TypeError, match=r"float|Float"):
        assert_no_json_floats({1.5: "chave_float"})

    out = dump_canonical_json({"z": Decimal("1621.00"), "a": "São Paulo"})
    assert out.endswith("\n")
    assert out.index('"a"') < out.index('"z"')
    assert '"1621.00"' in out
    assert "São Paulo" in out

    with pytest.raises(TypeError):
        dump_canonical_json({"bad": 3.14})
    with pytest.raises(TypeError):
        dump_canonical_json({"bad": object()})


def test_sync_text_targets_write_and_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f1 = tmp_path / "sub" / "params.json"
    assert sync_text_targets({f1: '{"a": 1}\n'}, check=True, fix_hint="run export") == 1
    assert "[MISSING]" in capsys.readouterr().err

    assert sync_text_targets({f1: '{"a": 1}\n'}, check=False) == 0
    assert sync_text_targets({f1: '{"a": 1}\n'}, check=True) == 0

    assert sync_text_targets({f1: '{"a": 2}\n'}, check=True, fix_hint="run export") == 1
    err = capsys.readouterr().err
    assert '-{"a": 1}' in err
    assert '+{"a": 2}' in err
    assert "run export" in err


def test_norm_decimal_and_node_parity_runner(tmp_path: Path) -> None:
    assert norm_decimal(None) is None
    assert norm_decimal("-0") == "0"
    assert norm_decimal("-0.001", places=2) == "0.00"
    assert norm_decimal(Decimal("-0.00"), places=2) == "0.00"
    assert norm_decimal(Decimal("10.125"), places=2) == "10.13"
    assert norm_decimal("1234.50") == "1234.50"

    node = assert_node_available(min_major=22)
    assert node

    runner = NodeParityRunner(tmp_path, min_node_major=22)
    result = runner.run_esm(
        'import fs from "node:fs"; '
        'const data = JSON.parse(fs.readFileSync(0, "utf8")); '
        "console.log(JSON.stringify({ sum: data.a + data.b }));",
        {"a": 20, "b": 22},
    )
    assert result == {"sum": 42}

    with pytest.raises(RuntimeError, match="boom"):
        runner.run_esm('console.error("boom"); process.exit(2);')

    with pytest.raises(RuntimeError, match="timeout"):
        runner.run_esm("setTimeout(() => {}, 5000);", timeout=0.1)
