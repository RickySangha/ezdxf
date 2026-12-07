# civil fork: format_point answers "xy", "xyb" and "xyseb" directly
import pytest
from ezdxf.entities.lwpolyline import format_point

POINT = (1.0, 2.0, 0.5, 0.25, 0.75)


def _general(point, format):
    x, y, s, e, b = point
    v = (x, y)
    names = dict(x=x, y=y, s=s, e=e, b=b, v=v)
    return tuple(names[c] for c in format.lower() if c in names)


@pytest.mark.parametrize("fmt", ["xy", "xyb", "xyseb", "XY", "bx", "v", "xyv", "", "seb"])
def test_every_format_gives_the_general_answer(fmt):
    assert format_point(POINT, fmt) == _general(POINT, fmt)


def test_the_fast_formats_return_tuples():
    for fmt in ("xy", "xyb", "xyseb"):
        assert type(format_point(POINT, fmt)) is tuple
