from __future__ import annotations

import base64
import os
import struct
from pathlib import Path
try:
    import winreg
except ImportError:  # pragma: no cover - Windows-only registry support
    winreg = None

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from PIL import ImageFont

from app.config import get_settings

router = APIRouter(prefix="/api/fonts", tags=["fonts"])


PROJECT_FONTS = [
    ("LXGW WenKai Regular", "LXGWWenKai-Regular.ttf"),
    ("LXGW WenKai Light", "LXGWWenKai-Light.ttf"),
    ("LXGW WenKai Medium", "LXGWWenKai-Medium.ttf"),
    ("Ma Shan Zheng", "MaShanZheng-Regular.ttf"),
    ("Long Cang", "LongCang-Regular.ttf"),
    ("Zhi Mang Xing", "ZhiMangXing-Regular.ttf"),
]

FONT_CANDIDATES = [
    "STXINGKA.TTF",
    "FZSTK.TTF",
    "simkai.ttf",
    "STKAITI.TTF",
]

FONT_SUFFIXES = {".ttf", ".ttc", ".otf"}
CJK_PROBE_POINTS = [ord(char) for char in "中文测试汉字吉林大学手写"]
FONT_MIME_TYPES = {
    ".ttf": "font/ttf",
    ".ttc": "font/collection",
    ".otf": "font/otf",
}


def _font_id(path: Path) -> str:
    raw = str(path.resolve()).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _path_from_font_id(font_id: str) -> Path:
    padding = "=" * (-len(font_id) % 4)
    try:
        raw = base64.urlsafe_b64decode(font_id + padding).decode("utf-8")
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Font not found.") from exc
    return Path(raw)


def _allowed_font_roots() -> list[Path]:
    settings = get_settings()
    return [settings.fonts_dir, *_font_dirs()]


def _resolve_allowed_font(path: Path) -> Path:
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise HTTPException(status_code=404, detail="Font not found.") from exc
    if resolved.suffix.lower() not in FONT_SUFFIXES:
        raise HTTPException(status_code=404, detail="Font not found.")
    for root in _allowed_font_roots():
        try:
            if resolved.is_relative_to(root.resolve()):
                return resolved
        except OSError:
            continue
    raise HTTPException(status_code=404, detail="Font not found.")


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">H", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def _sfnt_offsets(data: bytes) -> list[int]:
    if data[:4] == b"ttcf" and len(data) >= 12:
        count = _u32(data, 8)
        return [_u32(data, 12 + index * 4) for index in range(min(count, 32))]
    return [0]


def _table_offset(data: bytes, sfnt_offset: int, tag: bytes) -> int | None:
    if len(data) < sfnt_offset + 12:
        return None
    table_count = _u16(data, sfnt_offset + 4)
    table_dir = sfnt_offset + 12
    for index in range(table_count):
        record = table_dir + index * 16
        if len(data) < record + 16:
            return None
        if data[record : record + 4] == tag:
            return _u32(data, record + 8)
    return None


def _format4_has_codepoint(data: bytes, subtable: int, codepoint: int) -> bool:
    if codepoint > 0xFFFF or len(data) < subtable + 16:
        return False
    seg_count = _u16(data, subtable + 6) // 2
    end_codes = subtable + 14
    start_codes = end_codes + seg_count * 2 + 2
    deltas = start_codes + seg_count * 2
    range_offsets = deltas + seg_count * 2
    if len(data) < range_offsets + seg_count * 2:
        return False
    for index in range(seg_count):
        end_code = _u16(data, end_codes + index * 2)
        start_code = _u16(data, start_codes + index * 2)
        if start_code <= codepoint <= end_code:
            range_offset_pos = range_offsets + index * 2
            range_offset = _u16(data, range_offset_pos)
            delta = _u16(data, deltas + index * 2)
            if range_offset == 0:
                return ((codepoint + delta) & 0xFFFF) != 0
            glyph_pos = range_offset_pos + range_offset + (codepoint - start_code) * 2
            if len(data) < glyph_pos + 2:
                return False
            glyph = _u16(data, glyph_pos)
            return glyph != 0 and ((glyph + delta) & 0xFFFF) != 0
    return False


def _format12_has_codepoint(data: bytes, subtable: int, codepoint: int) -> bool:
    if len(data) < subtable + 16:
        return False
    groups = _u32(data, subtable + 12)
    group_offset = subtable + 16
    for index in range(groups):
        record = group_offset + index * 12
        if len(data) < record + 12:
            return False
        start = _u32(data, record)
        end = _u32(data, record + 4)
        glyph = _u32(data, record + 8)
        if start <= codepoint <= end:
            return glyph + (codepoint - start) != 0
    return False


def _cmap_has_codepoint(data: bytes, cmap: int, codepoint: int) -> bool:
    if len(data) < cmap + 4:
        return False
    count = _u16(data, cmap + 2)
    records = []
    for index in range(count):
        record = cmap + 4 + index * 8
        if len(data) < record + 8:
            break
        platform = _u16(data, record)
        encoding = _u16(data, record + 2)
        offset = cmap + _u32(data, record + 4)
        if len(data) >= offset + 2:
            records.append((platform, encoding, offset))
    records.sort(key=lambda item: 0 if item[0] == 3 and item[1] in {10, 1} else 1)
    for _, _, offset in records:
        fmt = _u16(data, offset)
        if fmt == 12 and _format12_has_codepoint(data, offset, codepoint):
            return True
        if fmt == 4 and _format4_has_codepoint(data, offset, codepoint):
            return True
    return False


def font_supports_cjk(path: Path) -> bool:
    try:
        data = path.read_bytes()
        for sfnt_offset in _sfnt_offsets(data):
            cmap = _table_offset(data, sfnt_offset, b"cmap")
            if cmap is None:
                continue
            hits = sum(1 for codepoint in CJK_PROBE_POINTS if _cmap_has_codepoint(data, cmap, codepoint))
            if hits >= 2:
                return True
        return False
    except Exception:
        try:
            ImageFont.truetype(str(path), 24)
            return True
        except Exception:
            return False


def _registry_font_names() -> dict[str, str]:
    names: dict[str, str] = {}
    if winreg is None:
        return names
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"),
    ]
    for root, subkey in roots:
        try:
            with winreg.OpenKey(root, subkey) as key:
                index = 0
                while True:
                    try:
                        value_name, value_data, _ = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    if not isinstance(value_data, str):
                        continue
                    display = value_name.replace("(TrueType)", "").replace("(OpenType)", "").strip()
                    names[Path(value_data).name.lower()] = display
        except OSError:
            continue
    return names


def _font_dirs() -> list[Path]:
    dirs = [Path("C:/Windows/Fonts")]
    local_app_data = os.getenv("LOCALAPPDATA")
    if local_app_data:
        dirs.append(Path(local_app_data) / "Microsoft" / "Windows" / "Fonts")
    return dirs


def _font_label(path: Path) -> str:
    try:
        font = ImageFont.truetype(str(path), 24)
        family, style = font.getname()
        label = " ".join(part for part in [family, style] if part).strip()
        return label or path.name
    except Exception:
        return path.name


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in text)


def _clean_label(label: str, path: Path) -> str:
    if "?" in label and _has_cjk(path.stem):
        return path.stem
    return label


def _font_item(name: str, path: Path, source: str, url: str | None = None) -> dict:
    suffix = path.suffix.lower()
    usable = font_supports_cjk(path)
    return {
        "id": _font_id(path),
        "name": name,
        "path": str(path),
        "source": source,
        "url": url or f"/api/fonts/file/{_font_id(path)}",
        "format": suffix.lstrip("."),
        "usable": usable,
        "previewable": usable and suffix in FONT_SUFFIXES,
    }


@router.get("")
def list_fonts():
    fonts = []
    seen_paths = set()
    registry_names = _registry_font_names()
    settings = get_settings()
    for label, name in PROJECT_FONTS:
        path = settings.fonts_dir / name
        if path.exists():
            fonts.append(_font_item(label, path, "project", f"/api/fonts/file/{_font_id(path)}"))
            seen_paths.add(str(path).lower())

    font_dir = Path("C:/Windows/Fonts")
    for name in FONT_CANDIDATES:
        path = font_dir / name
        if path.exists() and str(path).lower() not in seen_paths:
            label = _clean_label(registry_names.get(path.name.lower(), _font_label(path)), path)
            fonts.append(_font_item(label, path, "system"))
            seen_paths.add(str(path).lower())

    for font_dir in _font_dirs():
        if not font_dir.exists():
            continue
        for path in sorted(font_dir.iterdir(), key=lambda item: item.name.lower()):
            if not path.is_file() or path.suffix.lower() not in FONT_SUFFIXES:
                continue
            key = str(path).lower()
            if key in seen_paths:
                continue
            source = "user" if "appdata" in key else "system"
            label = _clean_label(registry_names.get(path.name.lower(), _font_label(path)), path)
            fonts.append(_font_item(label, path, source))
            seen_paths.add(key)
    return sorted(fonts, key=lambda item: (item["source"] != "project", item["source"] != "user", item["name"].lower()))


@router.get("/file/{font_id}")
def font_file(font_id: str):
    path = _resolve_allowed_font(_path_from_font_id(font_id))
    return FileResponse(
        path,
        media_type=FONT_MIME_TYPES.get(path.suffix.lower(), "application/octet-stream"),
        filename=path.name,
        headers={"Cache-Control": "public, max-age=86400"},
    )
