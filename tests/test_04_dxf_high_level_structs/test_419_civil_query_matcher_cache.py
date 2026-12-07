# civil fork: the matcher of a query string is parsed once
import ezdxf
from ezdxf import query


def test_the_same_string_gives_the_same_matcher():
    assert query.entity_matcher("LINE[layer=='A']") is query.entity_matcher("LINE[layer=='A']")


def test_a_cached_matcher_answers_as_a_new_one():
    doc = ezdxf.new()
    msp = doc.modelspace()
    msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "A"})
    msp.add_line((0, 0), (1, 0), dxfattribs={"layer": "B"})
    msp.add_circle((0, 0), 1, dxfattribs={"layer": "A"})
    for _ in range(3):
        assert len(msp.query("LINE[layer=='A']")) == 1
        assert len(msp.query("*[layer=='A']")) == 2
        assert len(msp.query("LINE")) == 2
