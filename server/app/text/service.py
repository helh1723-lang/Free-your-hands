from __future__ import annotations

import re


PUNCT_MAP = str.maketrans(
    {
        ",": "，",
        ".": "。",
        "?": "？",
        "!": "！",
        ":": "：",
        ";": "；",
        "(": "（",
        ")": "）",
    }
)


def clean_text(text: str, preserve_layout: bool = False) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\t", "  ").replace("\u3000", "  ")
    text = text.translate(PUNCT_MAP)
    if preserve_layout:
        text = re.sub(r"[\f\v]+", " ", text)
    else:
        text = re.sub(r"[ \f\v]+", " ", text)
    lines = [line.rstrip() for line in text.split("\n")]
    collapsed: list[str] = []
    blank_count = 0
    for line in lines:
        if line.strip():
            blank_count = 0
            collapsed.append(line if preserve_layout else line.strip())
        else:
            blank_count += 1
            if blank_count <= 1:
                collapsed.append("")
    result = "\n".join(collapsed)
    return result.strip("\n") if preserve_layout else result.strip()
