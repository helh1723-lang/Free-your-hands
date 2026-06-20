from __future__ import annotations

from app.layout.service import LayoutService
from app.shared.models import GridSpec, LayoutRequest, Rect, SizeMm, Template
from app.templates.service import utc_now
from app.text.service import clean_text


def make_template(rows: int = 18, cols: int = 20) -> Template:
    now = utc_now()
    return Template(
        id="test-template",
        name="Test",
        type="grid",
        paper_size_mm=SizeMm(width=210, height=297),
        writing_area=Rect(x=0.1, y=0.2, width=0.8, height=0.7),
        grid=GridSpec(rows=rows, cols=cols, horizontal_lines=[], vertical_lines=[]),
        created_at=now,
        updated_at=now,
    )


def test_clean_text_preserves_paragraphs_and_normalizes_punctuation():
    text = "  第一段, hello!  \r\n\r\n\r\n 第二段? "
    assert clean_text(text) == "第一段， hello！\n\n第二段？"


def test_grid_layout_capacity_and_pagination():
    template = make_template()
    text = "字" * 361
    response = LayoutService().layout(LayoutRequest(template=template, text=text))
    assert response.capacity_per_page == 360
    assert len(response.pages) == 2
    assert response.pages[0].chars[0].row == 0
    assert response.pages[0].chars[0].col == 2


def test_newline_moves_to_next_row_with_indent():
    template = make_template(rows=2, cols=5)
    response = LayoutService().layout(LayoutRequest(template=template, text="甲\n乙"))
    first, second = response.pages[0].chars
    assert (first.row, first.col) == (0, 2)
    assert (second.row, second.col) == (1, 2)


def test_layout_can_write_from_first_cell():
    template = make_template(rows=1, cols=5)
    response = LayoutService().layout(
        LayoutRequest(template=template, text="ABC", options={"first_line_indent_cells": 0})
    )
    assert [char.col for char in response.pages[0].chars] == [0, 1, 2]


def test_layout_can_center_and_right_align_lines():
    template = make_template(rows=2, cols=6)
    centered = LayoutService().layout(
        LayoutRequest(template=template, text="AB", options={"text_align": "center", "first_line_indent_cells": 0})
    )
    right = LayoutService().layout(
        LayoutRequest(template=template, text="CD", options={"text_align": "right", "first_line_indent_cells": 0})
    )
    assert [char.col for char in centered.pages[0].chars] == [2, 3]
    assert [char.col for char in right.pages[0].chars] == [4, 5]


def test_layout_preserves_manual_spaces_when_enabled():
    template = make_template(rows=1, cols=8)
    response = LayoutService().layout(
        LayoutRequest(
            template=template,
            text="  AB",
            options={"first_line_indent_cells": 0, "preserve_text_spacing": True},
        )
    )
    assert [char.col for char in response.pages[0].chars] == [2, 3]


def test_wrapped_line_uses_continuation_indent():
    template = make_template(rows=2, cols=5)
    response = LayoutService().layout(
        LayoutRequest(
            template=template,
            text="ABCDEFG",
            options={"first_line_indent_cells": 1, "continuation_indent_cells": 2},
        )
    )
    first_row = [char.col for char in response.pages[0].chars if char.row == 0]
    second_row = [char.col for char in response.pages[0].chars if char.row == 1]
    assert first_row == [1, 2, 3, 4]
    assert second_row == [2, 3, 4]


def test_manual_grid_lines_control_character_cell_position():
    template = make_template(rows=1, cols=3)
    template.grid.horizontal_lines = [0, 1]
    template.grid.vertical_lines = [0, 0.5, 0.75, 1]
    response = LayoutService().layout(LayoutRequest(template=template, text="甲", options={"indent_cells": 0}))
    placed = response.pages[0].chars[0]
    assert round(placed.width, 3) == round(0.8 * 0.5 * 0.72, 3)


def test_paperhand_punctuation_is_small_and_lower_left():
    template = make_template(rows=1, cols=2)
    response = LayoutService().layout(
        LayoutRequest(template=template, text="，", options={"first_line_indent_cells": 0})
    )
    placed = response.pages[0].chars[0]
    cell_width = template.writing_area.width / 2
    cell_height = template.writing_area.height
    assert placed.width < cell_width * 0.35
    assert placed.height < cell_height * 0.35
    assert placed.x < template.writing_area.x + cell_width * 0.18
    assert placed.y > template.writing_area.y + cell_height * 0.55


def test_double_grid_uses_row_bands_for_cell_height():
    template = make_template(rows=2, cols=2)
    template.type = "double_grid"
    template.grid.horizontal_lines = [0, 0.5, 1]
    template.grid.vertical_lines = [0, 0.5, 1]
    template.grid.row_bands = [[0.05, 0.25], [0.55, 0.75]]
    response = LayoutService().layout(LayoutRequest(template=template, text="x", options={"indent_cells": 0}))
    placed = response.pages[0].chars[0]
    assert placed.y < template.writing_area.y + template.writing_area.height * 0.3
    assert placed.height < template.writing_area.height * 0.25


def test_simulation_method_changes_character_variation():
    template = make_template(rows=1, cols=8)
    base = LayoutService().layout(LayoutRequest(template=template, text="abcdef", options={"indent_cells": 0}))
    alt = LayoutService().layout(
        LayoutRequest(
            template=template,
            text="abcdef",
            options={"indent_cells": 0, "font": {"simulation_method": "handwritten_js"}},
        )
    )
    base_first = base.pages[0].chars[0]
    alt_first = alt.pages[0].chars[0]
    assert (round(base_first.x, 5), round(base_first.rotation, 5)) != (
        round(alt_first.x, 5),
        round(alt_first.rotation, 5),
    )
