# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""A pattern line pairs its boundary crossings in order along the line.

Sorted as points (x rounded to 10 digits, then y), the crossings of a vertical
line at drawing-size coordinates are ordered by float noise in x, and pattern
lines are drawn across gaps that lie outside the boundary.
"""
import pytest

from ezdxf.math import Vec2
from ezdxf.render import hatching

X = 8073.3
# a vertical line enters at y=10, leaves at 20, enters at 30, leaves at 40;
# the crossings' x carry float noise as computed intersections do
CROSSINGS = [
    (X + 3e-9, 10.0),
    (X - 2e-9, 20.0),
    (X + 1e-9, 30.0),
    (X - 4e-9, 40.0),
]
UP = Vec2(0, 1)


def intersections():
    return [
        hatching.Intersection(hatching.IntersectionType.REGULAR, Vec2(x, y))
        for x, y in CROSSINGS
    ]


def spans(lines) -> list[tuple[float, float]]:
    return sorted((round(l.start.y, 6), round(l.end.y, 6)) for l in lines)


def test_crossings_pair_in_order_along_the_line():
    lines = list(hatching._line_segments(intersections(), 0.0, UP))
    assert spans(lines) == [(10.0, 20.0), (30.0, 40.0)]


def test_the_point_sort_pairs_across_the_gap():
    # what the fork fixes: x noise decides the order, so the gap 20..30 is
    # drawn and the inside spans are not
    lines = list(hatching._line_segments(intersections(), 0.0, None))
    assert spans(lines) != [(10.0, 20.0), (30.0, 40.0)]


@pytest.fixture
def restore():
    saved = hatching.SORT_ALONG_LINE
    yield
    hatching.SORT_ALONG_LINE = saved


@pytest.mark.parametrize("along", [True, False])
def test_hatch_geometry_follows_the_switch(restore, along):
    hatching.SORT_ALONG_LINE = along
    baseline = hatching.HatchBaseLine(Vec2(X, 0), UP, Vec2(1, 0))

    def crossings(_baseline, _geometry):
        for ip in intersections():
            yield ip, 0.0

    lines = list(hatching._hatch_geometry(baseline, [None], crossings))
    assert (spans(lines) == [(10.0, 20.0), (30.0, 40.0)]) is along
