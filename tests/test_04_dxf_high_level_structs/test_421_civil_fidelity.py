# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""ezdxf.fidelity (civil fork): with its one switch AS_READ on, a drawing
marked right after it is read is saved as read inside save_as_read(); with
the switch off (the default) every save is ezdxf's."""
import io
import re

import pytest

import ezdxf
from ezdxf import fidelity
from ezdxf.math import Vec2
from ezdxf.render.mleader import ConnectionSide


@pytest.fixture
def as_read(monkeypatch):
    monkeypatch.setattr(fidelity, "AS_READ", True)


def _write(doc) -> str:
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue()


def _saved(doc) -> str:
    with fidelity.save_as_read(doc):
        return _write(doc)


def _records(text: str) -> list[list[tuple[int, str]]]:
    lines = text.split("\n")
    recs, cur = [], None
    for i in range(0, len(lines) - 1, 2):
        code, value = int(lines[i]), lines[i + 1]
        if code == 0:
            cur = [(0, value)]
            recs.append(cur)
        elif cur is not None:
            cur.append((code, value))
    return recs


def _record(text: str, handle: str) -> list[tuple[int, str]]:
    return next(r for r in _records(text) if (5, handle) in r or (105, handle) in r)


def _header(text: str, var: str) -> list[str]:
    lines = text.split("\n")
    i = lines.index(var)
    return lines[i + 1:i + 7]


def _read(text: str, tmp_path=None):
    if tmp_path is None:
        doc = ezdxf.read(io.StringIO(text))
    else:
        path = tmp_path / "in.dxf"
        path.write_bytes(text.encode("utf-8"))
        doc = ezdxf.readfile(path)
    fidelity.mark_loaded(doc)
    return doc


def _replace_in_record(text: str, handle: str, old: str, new: str) -> str:
    start = text.index(f"\n  5\n{handle}\n")
    end = text.index("\n  0\n", start)
    record = text[start:end]
    assert old in record, record
    return text[:start] + record.replace(old, new, 1) + text[end:]


# --- the switch ---------------------------------------------------------------

def test_off_by_default_nothing_is_kept_and_saves_are_ezdxfs():
    assert fidelity.AS_READ is False
    doc = ezdxf.new("R2018")
    doc.header["$HANDSEED"] = "FFFF"
    fidelity.mark_loaded(doc)
    with fidelity.save_as_read(doc):
        assert fidelity.doc is None and fidelity.loaded is None
    assert "FFFF" not in _header(_saved(doc), "$HANDSEED")


def test_the_state_lasts_as_long_as_the_block(as_read):
    doc = ezdxf.new("R2018")
    with fidelity.save_as_read(doc):  # never marked: ezdxf's save
        assert fidelity.doc is None
    fidelity.mark_loaded(doc)
    with pytest.raises(RuntimeError):
        with fidelity.save_as_read(doc):
            assert fidelity.doc is doc and fidelity.loaded == fidelity.loaded_handles(doc)
            raise RuntimeError
    assert fidelity.doc is None and fidelity.loaded is None
    assert fidelity.unused_layers == frozenset() and fidelity.spelled == {}


# --- attributes ---------------------------------------------------------------

def test_a_set_attribute_equal_to_its_default_is_written(as_read):
    doc = ezdxf.new("R2018")
    mtext = doc.modelspace().add_mtext("x")
    mtext.dxf.flow_direction = 1  # optional, equal to the default
    handle = mtext.dxf.handle
    assert (72, "1") not in _record(_write(doc), handle)
    fidelity.mark_loaded(doc)
    assert (72, "1") in _record(_saved(doc), handle)
    # an entity made after the mark keeps ezdxf's rule
    new = doc.modelspace().add_mtext("y")
    new.dxf.flow_direction = 1
    assert (72, "1") not in _record(_saved(doc), new.dxf.handle)


def test_strict_types_get_no_default_for_an_unset_attribute(as_read):
    doc = ezdxf.new("R2018")
    handle = doc.dimstyles.get("Standard").dxf.handle
    assert (179, "2") in _record(_write(doc), handle)  # DIMADEC forced
    fidelity.mark_loaded(doc)
    assert not any(code == 179 for code, _ in _record(_saved(doc), handle))


def test_dimpost_stays_in_an_r2007_dimstyle(as_read):
    doc = ezdxf.new("R2018")
    style = doc.dimstyles.get("Standard")
    style.dxf.dimpost = "<>m"
    assert (3, "<>m") not in _record(_write(doc), style.dxf.handle)
    fidelity.mark_loaded(doc)
    assert (3, "<>m") in _record(_saved(doc), style.dxf.handle)


def test_attrib_r2018_tags_only_where_read(as_read):
    doc = ezdxf.new("R2018")
    doc.blocks.new("B").add_attdef("TAG", (0, 0))
    insert = doc.modelspace().add_blockref("B", (1, 1))
    attrib = insert.add_auto_attribs({"TAG": "v"}).attribs[0]
    attrib.dxf.discard("attribute_type")
    handle = attrib.dxf.handle
    assert (72, "0") in _record(_write(doc), handle)
    fidelity.mark_loaded(doc)
    record = _record(_saved(doc), handle)
    assert (72, "0") not in record and (71, "1") not in record


# --- the drawing --------------------------------------------------------------

def test_header_limits_handle_seed_and_no_ezdxf_stamp(as_read):
    doc = ezdxf.new("R2018")
    doc.header["$LIMMAX"] = (420, 297)
    doc.header["$HANDSEED"] = "FFFF"
    assert "EZDXF" not in doc.appids
    fidelity.mark_loaded(doc)
    text = _saved(doc)
    assert _header(text, "$LIMMAX")[:4] == [" 10", "420.0", " 20", "297.0"]
    assert _header(text, "$HANDSEED")[1] == "FFFF"
    assert "\nEZDXF\n" not in text and "WRITTEN_BY_EZDXF" not in text
    plain = _write(doc)
    assert _header(plain, "$HANDSEED")[1] != "FFFF" and "\nEZDXF\n" in plain


def test_handle_seed_past_the_highest_handle_written(as_read):
    doc = ezdxf.new("R2018")
    doc.header["$HANDSEED"] = "1"
    fidelity.mark_loaded(doc)
    line = doc.modelspace().add_line((0, 0), (1, 1))
    seed = int(_header(_saved(doc), "$HANDSEED")[1], 16)
    assert seed == int(line.dxf.handle, 16) + 1


def test_layout_block_flags_are_kept(as_read):
    doc = ezdxf.new("R2018")
    doc.modelspace().add_attdef("LOOSE", (0, 0))
    handle = doc.modelspace().block_record.block.dxf.handle
    assert (70, "2") in _record(_write(doc), handle)
    doc.modelspace().block_record.block.dxf.flags = 0
    fidelity.mark_loaded(doc)
    assert (70, "0") in _record(_saved(doc), handle)


def test_a_class_ezdxf_adds_is_kept_only_when_used(as_read):
    doc = ezdxf.new("R2018")
    _write(doc)  # ezdxf adds its required classes
    in_use = doc.entitydb.dxf_types_in_use()
    used = [key[0] for key in doc.classes.classes if key[0] in in_use]
    unused = [key[0] for key in doc.classes.classes if key[0] not in in_use]
    assert used and unused
    doc.classes.classes.clear()
    fidelity.mark_loaded(doc)
    text = _saved(doc)
    classes = text[text.index("CLASSES"):text.index("ENDSEC", text.index("CLASSES"))]
    assert all(f"\n{name}\n" in classes for name in used)
    assert not any(f"\n{name}\n" in classes for name in unused)


def test_defpoints_added_on_load_is_written_only_when_used(as_read):
    doc = ezdxf.new("R2018")
    doc.layers.remove("Defpoints")
    text = _write(doc)
    assert "\nDefpoints\n" not in text
    doc = _read(text)
    assert "Defpoints" in doc.layers
    assert "\nDefpoints\n" not in _saved(doc)
    doc.modelspace().add_point((0, 0), dxfattribs={"layer": "Defpoints"})
    assert "\nDefpoints\n" in _saved(doc)


# --- what the loaders keep ------------------------------------------------------

def test_block_entity_tags_and_begin_codes(as_read):
    doc = ezdxf.new("R2018")
    block = doc.blocks.new("B").block
    handle = block.dxf.handle
    text = _replace_in_record(_write(doc), handle, "\n  8\n0\n", "\n  8\n0\n 62\n1\n370\n-3\n")
    text = _replace_in_record(text, handle, "\n 70\n0\n", "\n 70\n0\n 71\n1\n")
    record = _record(_saved(_read(text)), handle)
    assert record[record.index((8, "0")) + 1:record.index((8, "0")) + 3] == [(62, "1"), (370, "-3")]
    assert record[record.index((70, "0")) + 1] == (71, "1")
    fidelity.AS_READ = False  # restored by the fixture
    assert (62, "1") not in _record(_write(ezdxf.read(io.StringIO(text))), handle)


def test_block_record_preview_and_blkrefs(as_read):
    doc = ezdxf.new("R2018")
    blk = doc.blocks.new("B")
    blk.add_line((0, 0), (1, 1))
    insert = doc.modelspace().add_blockref("B", (0, 0))
    record_handle = blk.block_record.dxf.handle
    text = _replace_in_record(
        _write(doc), record_handle, "\n  2\nB\n",
        f"\n  2\nB\n310\nABCDEF\n102\n{{BLKREFS\n331\n{insert.dxf.handle}\n102\n}}\n")
    doc = _read(text)
    record = _record(_saved(doc), record_handle)
    assert (310, "ABCDEF") in record and (331, insert.dxf.handle) in record
    doc.blocks.get("B").add_circle((0, 0), 1)  # the content changed: no icon
    doc.modelspace().add_blockref("B", (2, 2))  # the list changed: AutoCAD rebuilds it
    record = _record(_saved(doc), record_handle)
    assert (310, "ABCDEF") not in record and (102, "{BLKREFS") not in record


def test_reactors_in_the_order_read(as_read):
    doc = ezdxf.new("R2018")
    line = doc.modelspace().add_line((0, 0), (1, 1))
    line.set_reactors(["1F", "A0"])
    handle = line.dxf.handle
    text = _replace_in_record(_write(doc), handle, "330\n1F\n330\nA0\n", "330\nA0\n330\n1F\n")
    doc = _read(text)
    record = _record(_saved(doc), handle)
    i = record.index((102, "{ACAD_REACTORS"))
    assert record[i + 1:i + 3] == [(330, "A0"), (330, "1F")]
    doc.entitydb[handle].reactors.add("B0")  # not the handles read: ezdxf's order
    record = _record(_saved(doc), handle)
    i = record.index((102, "{ACAD_REACTORS"))
    assert record[i + 1:i + 4] == [(330, "1F"), (330, "A0"), (330, "B0")]


def test_dimstyle_table_head_tags(as_read):
    doc = ezdxf.new("R2018")
    style = doc.dimstyles.get("Standard").dxf.handle
    head = doc.dimstyles.head.dxf.handle
    text = _replace_in_record(_write(doc), head, "AcDbDimStyleTable",
                              f"AcDbDimStyleTable\n 71\n1\n340\n{style}")
    record = _record(_saved(_read(text)), head)
    assert record[-2:] == [(71, "1"), (340, style)]


def test_lwpolyline_vertex_identifiers(as_read):
    doc = ezdxf.new("R2018")
    pline = doc.modelspace().add_lwpolyline([(0, 0), (1, 0), (1, 1)])
    handle = pline.dxf.handle
    text = _replace_in_record(_write(doc), handle, " 20\n0.0\n 10\n1.0\n",
                              " 20\n0.0\n 91\n7\n 10\n1.0\n")
    doc = _read(text)
    record = _record(_saved(doc), handle)
    assert record[record.index((91, "7")) - 2:record.index((91, "7"))] == [(10, "0.0"), (20, "0.0")]
    doc.entitydb[handle].append((2, 2))  # another vertex count: no identifiers
    assert (91, "7") not in _record(_saved(doc), handle)


def test_clockwise_arc_edge_angles_as_read(as_read):
    doc = ezdxf.new("R2018")
    hatch = doc.modelspace().add_hatch()
    path = hatch.paths.add_edge_path()
    path.add_arc((0, 0), 1, 0.1, 90, ccw=False)
    path.add_line((0, 1), (0, 0))
    handle = hatch.dxf.handle
    text = _replace_in_record(_write(doc), handle, " 50\n270.0\n", " 50\n10.123456789012344\n")
    plain = _record(_write(ezdxf.read(io.StringIO(text))), handle)
    assert (50, "10.123456789012323") in plain  # moved in the last digits
    doc = _read(text)
    assert (50, "10.123456789012344") in _record(_saved(doc), handle)
    edge = doc.entitydb[handle].paths[0].edges[0]
    edge.end_angle = 45.0  # another angle: ezdxf's own
    assert (50, "315.0") in _record(_saved(doc), handle)


def _mleader_doc():
    doc = ezdxf.new("R2018", setup=True)
    builder = doc.modelspace().add_multileader_mtext("Standard")
    builder.set_content("leader")
    builder.add_leader_line(ConnectionSide.left, [(0, 0), (2, 2)])
    builder.build(insert=Vec2(5, 5))
    return doc, builder.multileader.dxf.handle


def test_leader_lines_as_read(as_read):
    doc, handle = _mleader_doc()
    text = _write(doc)
    # AutoCAD writes no 92 colour on a leader line
    text = _replace_in_record(text, handle, " 91\n0\n 92\n-1056964608\n", " 91\n0\n")
    doc = _read(text)
    assert not re.search(r"\n 92\n-1056964608\n 305\n", _saved(doc))
    fidelity.AS_READ = False  # restored by the fixture
    assert re.search(r"\n 92\n-1056964608\n", _write(ezdxf.read(io.StringIO(text))))


def test_multileader_written_with_the_source_files_spelling(as_read, tmp_path):
    doc, handle = _mleader_doc()
    text = _replace_in_record(_write(doc), handle, "\n 40\n1.0\n", "\n 40\n1.000\n")
    out = _saved(_read(text, tmp_path))
    assert "\n 40\n1.000\n" in out
    doc = _read(text, tmp_path)
    doc.entitydb[handle].dxf.scale = 2.0  # another value: ezdxf's own spelling
    assert "\n 40\n1.000\n" not in _saved(doc)
