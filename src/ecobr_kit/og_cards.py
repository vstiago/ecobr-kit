"""Renderizacao leve de cartoes Open Graph (1200x630) quantizados em ate 64 cores.

A dependencia ``pillow`` eh opcional (`ecobr-kit[graphics]`); `inspect_png_dimensions` usa stdlib.
"""

from __future__ import annotations

import importlib
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

OG_WIDTH = 1200
OG_HEIGHT = 630

_FONT_CANDIDATES_BOLD: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
)

_FONT_CANDIDATES_REGULAR: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
)


@dataclass(frozen=True)
class OgCardSpec:
    slug: str
    title: str
    subtitle: str
    category: str
    pills: tuple[str, ...]
    brand_name: str
    accent_hex: str
    accent_soft_hex: str
    accent_ink_hex: str
    badge_text: str = "100% no aparelho · Sem cadastro"
    emblem_letter: str = "B"


def inspect_png_dimensions(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        raise ValueError(f"Arquivo PNG inválido: {path}")
    width, height = struct.unpack(">II", raw[16:24])
    return int(width), int(height)


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    clean = hex_color.strip().lstrip("#")
    if len(clean) != 6:
        raise ValueError(f"Cor hex inválida: {hex_color!r}")
    return (int(clean[0:2], 16), int(clean[2:4], 16), int(clean[4:6], 16))


def _load_pil() -> tuple[Any, Any, Any]:
    try:
        image_mod = importlib.import_module("PIL.Image")
        draw_mod = importlib.import_module("PIL.ImageDraw")
        font_mod = importlib.import_module("PIL.ImageFont")
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Pillow não instalado. Instale o extra opcional com `ecobr-kit[graphics]`."
        ) from exc
    return image_mod, draw_mod, font_mod


def _resolve_font(font_mod: Any, candidates: Sequence[str], size: int) -> Any:
    for path_str in candidates:
        path = Path(path_str)
        if path.exists():
            return font_mod.truetype(str(path), size=size)
    return font_mod.load_default()


def _wrap_text(draw: Any, text: str, font: Any, max_width: int, max_lines: int) -> list[str]:
    words = " ".join(text.split()).split(" ")
    lines: list[str] = []
    cur = ""
    for word in words:
        if not word:
            continue
        candidate = f"{cur} {word}".strip() if cur else word
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
            if len(lines) >= max_lines - 1:
                consumed = sum(len(line.split()) for line in lines)
                tail = " ".join(words[consumed:])
                while len(tail) > 10:
                    tb = draw.textbbox((0, 0), tail, font=font)
                    if tb[2] - tb[0] <= max_width:
                        break
                    tail = tail[:-4].rstrip() + "..."
                lines.append(tail)
                return lines
    if cur:
        lines.append(cur)
    return lines[:max_lines]


def render_og_card_png(spec: OgCardSpec, *, quantize_colors: int = 64) -> bytes:
    image_mod, draw_mod, font_mod = _load_pil()

    accent = _hex_to_rgb(spec.accent_hex)
    accent_soft = _hex_to_rgb(spec.accent_soft_hex)
    accent_ink = _hex_to_rgb(spec.accent_ink_hex)
    canvas_bg = (250, 248, 243)
    card_bg = (255, 255, 255)
    hairline = (226, 218, 203)
    ink_primary = (24, 36, 48)
    ink_secondary = (61, 76, 92)

    img = image_mod.new("RGB", (OG_WIDTH, OG_HEIGHT), canvas_bg)
    draw = draw_mod.Draw(img)

    draw.rounded_rectangle(
        (36, 36, OG_WIDTH - 36, OG_HEIGHT - 36),
        radius=24,
        fill=card_bg,
        outline=hairline,
        width=2,
    )
    draw.rounded_rectangle((60, 62, 70, OG_HEIGHT - 62), radius=5, fill=accent)

    font_brand = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 28)
    font_badge = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 18)
    font_cat = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 20)
    font_title = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 46)
    font_sub = _resolve_font(font_mod, _FONT_CANDIDATES_REGULAR, 24)
    font_pill = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 19)
    font_emblem = _resolve_font(font_mod, _FONT_CANDIDATES_BOLD, 34)

    x0 = 96
    right_edge = OG_WIDTH - 76

    draw.rounded_rectangle((x0, 66, x0 + 52, 118), radius=12, fill=accent)
    draw.text((x0 + 14, 72), spec.emblem_letter[:1].upper(), fill=(255, 255, 255), font=font_emblem)
    draw.text((x0 + 68, 76), spec.brand_name, fill=accent, font=font_brand)

    badge_bbox = draw.textbbox((0, 0), spec.badge_text, font=font_badge)
    bw = (badge_bbox[2] - badge_bbox[0]) + 30
    draw.rounded_rectangle(
        (right_edge - bw, 72, right_edge, 112),
        radius=18,
        fill=accent_soft,
        outline=accent,
        width=2,
    )
    draw.text((right_edge - bw + 15, 81), spec.badge_text, fill=accent_ink, font=font_badge)

    draw.text((x0, 146), spec.category.upper(), fill=ink_secondary, font=font_cat)

    title_lines = _wrap_text(draw, spec.title, font_title, right_edge - x0, 2)
    y = 186
    for line in title_lines:
        draw.text((x0, y), line, fill=ink_primary, font=font_title)
        y += 58

    sub_lines = _wrap_text(draw, spec.subtitle, font_sub, right_edge - x0, 3)
    y += 12
    for line in sub_lines:
        draw.text((x0, y), line, fill=ink_secondary, font=font_sub)
        y += 34

    px = x0
    py = OG_HEIGHT - 122
    for pill in spec.pills[:4]:
        pb = draw.textbbox((0, 0), pill, font=font_pill)
        pw = (pb[2] - pb[0]) + 28
        if px + pw > right_edge:
            break
        draw.rounded_rectangle(
            (px, py, px + pw, py + 42),
            radius=21,
            fill=accent_soft,
            outline=accent,
            width=2,
        )
        draw.text((px + 14, py + 9), pill, fill=accent_ink, font=font_pill)
        px += pw + 12

    if quantize_colors > 0:
        fastoctree = getattr(image_mod.Quantize, "FASTOCTREE", 2)
        out_img = img.quantize(colors=quantize_colors, method=fastoctree)
    else:
        out_img = img

    buf = BytesIO()
    out_img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def generate_og_cards(
    output_dir: Path,
    specs: Sequence[OgCardSpec],
    *,
    quantize_colors: int = 64,
) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for spec in specs:
        dest = output_dir / f"{spec.slug}.png"
        dest.write_bytes(render_og_card_png(spec, quantize_colors=quantize_colors))
        written.append(dest)
    return written
