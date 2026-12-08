# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""The civil fork's export and load hooks: the planned attribute export for the
plain text writer writes what ezdxf's per-attribute export writes, and each
hook (PLANNED_EXPORT, VERTEX_TAGS, EXPORT_ENTITIES, BIND_HOOK) is called as
documented and changes nothing while unset."""
import io

import pytest

import ezdxf
from ezdxf import entitydb
from ezdxf.entities import dxfns, lwpolyline
from ezdxf.lldxf import loader
from ezdxf.lldxf.const import DXFAttributeError
from ezdxf.lldxf.tagwriter import TagWriter


class _StockWriter(TagWriter):
    """The plain text writer by another type: ezdxf's own per-attribute path."""


def _drawing():
    doc = ezdxf.new("R2018", setup=True)
    msp = doc.modelspace()
    msp.add_line((0, 0), (1.5, 2.25), dxfattribs={"color": 3, "linetype": "DASHED"})
    msp.add_lwpolyline([(0, 0, 0.5, 0.25, 0.1), (1, 1), (2, 0.1, 0, 0, -0.3)], format="xyseb")
    msp.add_text("text", dxfattribs={"height": 0.35, "rotation": 30})
    msp.add_mtext("mtext\\Pline", dxfattribs={"char_height": 0.5})
    msp.add_circle((3, 4), 2.5).set_xdata("ACAD", [(1000, "x"), (1040, 1.25)])
    hatch = msp.add_hatch(color=2)
    hatch.paths.add_polyline_path([(0, 0), (1, 0), (1, 1)], is_closed=True)
    doc.blocks.new("B").add_attdef("TAG", (0, 0))
    msp.add_blockref("B", (5, 5)).add_auto_attribs({"TAG": "v"})
    msp.add_aligned_dim((0, 0), (3, 0), distance=1).render()
    return doc


def _text(doc, writer=TagWriter) -> str:
    stream = io.StringIO()
    doc.commit_pending_changes()
    tagwriter = writer(stream, write_handles=True, dxfversion=doc.dxfversion)
    doc.export_sections(tagwriter)
    return stream.getvalue()


def test_planned_export_writes_what_the_stock_export_writes():
    doc = _drawing()
    doc.update_all()
    assert _text(doc) == _text(doc, _StockWriter)


def test_an_unknown_attribute_raises_as_the_stock_export_does():
    line = _drawing().modelspace().query("LINE").first
    with pytest.raises(DXFAttributeError) as stock:
        line.dxf.export_dxf_attribs(_StockWriter(io.StringIO()), ["layer", "nope"])
    plain = io.StringIO()
    with pytest.raises(DXFAttributeError) as planned:
        line.dxf.export_dxf_attribs(TagWriter(plain), ["layer", "nope"])
    assert str(planned.value) == str(stock.value)
    assert plain.getvalue() == "  8\n0\n"  # what precedes the bad name is written


def test_planned_export_hook_stands_in_for_the_loop(monkeypatch):
    calls = []
    real = dxfns._export_planned

    def python_loop(ns, values, plan, write, force_optional, version, as_read, strict,
                    asserts, group_codes, tagwriter, point_tags):
        calls.append(len(plan))
        assert values is ns.__dict__ and group_codes is dxfns._export_group_codes
        monkeypatch.setattr(dxfns, "PLANNED_EXPORT", None)
        try:
            real(ns, tagwriter, plan)
        finally:
            monkeypatch.setattr(dxfns, "PLANNED_EXPORT", python_loop)

    doc = _drawing()
    doc.update_all()
    expected = _text(doc)
    monkeypatch.setattr(dxfns, "PLANNED_EXPORT", python_loop)
    assert _text(doc) == expected
    assert calls


def test_vertex_tags_hook_stands_in_for_the_vertex_loop(monkeypatch):
    doc = _drawing()
    pline = doc.modelspace().query("LWPOLYLINE").first
    expected = pline._vertex_tags()
    seen = []

    def vertex_tags(points, vc, swc, ewc, bc, ids):
        seen.append((vc, swc, ewc, bc, ids))
        return "VERTICES"

    monkeypatch.setattr(lwpolyline, "VERTEX_TAGS", vertex_tags)
    stream = io.StringIO()
    pline.export_dxf(TagWriter(stream))
    assert "VERTICES" in stream.getvalue() and seen == [(10, 40, 41, 42, None)]
    monkeypatch.setattr(lwpolyline, "VERTEX_TAGS", None)
    assert pline._vertex_tags() == expected
    assert expected.startswith(" 10\n0.0\n 20\n0.0\n 40\n0.5\n 41\n0.25\n 42\n0.1\n")


def test_export_entities_hook_writes_each_space(monkeypatch):
    doc = _drawing()
    doc.update_all()
    expected = _text(doc)
    spaces = []

    def export(entities, tagwriter):
        entities = list(entities)
        spaces.append(len(entities))
        for entity in entities:
            entity.export_dxf(tagwriter)

    monkeypatch.setattr(entitydb, "EXPORT_ENTITIES", export)
    assert _text(doc) == expected
    assert sum(spaces) > 0


def test_bind_hook_wraps_the_binding(monkeypatch):
    text = _text(_drawing())
    seen = []

    def hook(sections, doc, bind):
        assert bind is loader.load_and_bind_dxf_content
        seen.append(sorted(sections))
        bind(sections, doc)

    monkeypatch.setattr(loader, "BIND_HOOK", hook)
    doc = ezdxf.read(io.StringIO(text))
    assert seen and "ENTITIES" in seen[0]
    assert len(doc.modelspace()) == len(_drawing().modelspace())


def test_hooks_are_off_by_default():
    assert dxfns.PLANNED_EXPORT is None
    assert lwpolyline.VERTEX_TAGS is None
    assert entitydb.EXPORT_ENTITIES is None
    assert loader.BIND_HOOK is None


def test_xdata_option_is_read_once_per_entity(monkeypatch):
    circle = _drawing().modelspace().query("CIRCLE").first
    circle.set_xdata("OTHER", [(1000, "y")])
    reads = []

    class Options:
        @property
        def filter_invalid_xdata_group_codes(self):
            reads.append(1)
            return True

    from ezdxf.entities import xdata

    monkeypatch.setattr(xdata, "options", Options())
    stream = io.StringIO()
    circle.xdata.export_dxf(TagWriter(stream))
    assert len(reads) == 1 and "OTHER" in stream.getvalue()
