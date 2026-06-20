from __future__ import annotations

from app.shared.models import LayoutOptions
from app.text.service import clean_text


def format_text_lines(text: str, cols: int, options: LayoutOptions) -> list[str]:
    cleaned = clean_text(text, preserve_layout=options.preserve_text_spacing)
    cols = max(1, cols)
    first_indent = options.first_line_indent_cells
    if first_indent is None:
        first_indent = options.indent_cells
    first_indent = min(max(0, first_indent), cols - 1 if cols > 1 else 0)
    continuation_indent = min(max(0, options.continuation_indent_cells), cols - 1 if cols > 1 else 0)

    lines: list[str] = []
    for raw_line in cleaned.split("\n"):
        if raw_line == "":
            lines.append("")
            continue
        remaining = list(raw_line)
        first_segment = True
        while remaining:
            indent = first_indent if first_segment else continuation_indent
            segment_width = cols if options.text_align != "left" else max(1, cols - indent)
            segment = remaining[:segment_width]
            del remaining[:segment_width]
            start = _line_start_col(options.text_align, cols, len(segment), indent)
            lines.append(" " * start + "".join(segment))
            first_segment = False
    return lines


def _line_start_col(text_align: str, cols: int, segment_len: int, indent: int) -> int:
    spare = max(0, cols - segment_len)
    if text_align == "center":
        return spare // 2
    if text_align == "right":
        return spare
    return min(indent, spare)
