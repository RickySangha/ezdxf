# civil fork: ezdxf.acc.fastdb gives the answers of the Python code it stands in for
import pytest

import ezdxf
from ezdxf.entities.dxfgfx import DXFGraphic
from ezdxf.entities.dxfns import DXFNamespace
from ezdxf.entitydb import EntityDB, EntitySpace

fastdb = pytest.importorskip("ezdxf.acc.fastdb")
pytestmark = pytest.mark.skipif(not ezdxf.options.use_c_ext, reason="C extensions off")


def test_ezdxf_uses_it():
    assert DXFNamespace.get is fastdb.ns_get
    assert DXFNamespace.hasattr is fastdb.ns_hasattr
    assert DXFNamespace.__setstate__ is fastdb.ns_setstate
    assert DXFGraphic.set_owner is fastdb.set_owner


class Same:
    def __init__(self, v):
        self.v = v

    def __eq__(self, other):
        return isinstance(other, Same) and other.v == self.v


def test_list_remove_is_list_remove():
    a, b, c = object(), object(), object()
    lst = [a, b, c, b]
    fastdb.list_remove(lst, b)
    assert lst == [a, c, b] and lst[2] is b
    x, y = Same(1), Same(1)
    lst = [x, a]
    fastdb.list_remove(lst, y)  # equal, not identical: removed as list.remove does
    assert lst == [a]
    with pytest.raises(ValueError):
        fastdb.list_remove([a, c], b)


def _doc_with_lines(n=5):
    doc = ezdxf.new()
    msp = doc.modelspace()
    lines = [msp.add_line((0, i), (1, i)) for i in range(n)]
    return doc, msp, lines


def test_the_walks_leave_out_deleted_entities():
    doc, msp, lines = _doc_with_lines()
    msp.delete_entity(lines[1])
    dead = lines[3]
    dead.destroy()
    alive = [e for e in msp.entity_space.entities if e.is_alive]
    assert list(msp.entity_space) == alive
    db = doc.entitydb
    expect = [(h, e) for h, e in db._database.items() if e.is_alive]
    assert list(db.items()) == expect
    assert list(db.keys()) == [h for h, _ in expect]
    assert list(db.values()) == [e for _, e in expect]
    db.purge()
    assert all(e.is_alive for e in db._database.values())


def test_entity_space_remove():
    doc, msp, lines = _doc_with_lines()
    space = msp.entity_space
    space.remove(lines[2])
    assert lines[2] not in space.entities and len(space.entities) == 4
    with pytest.raises(ValueError):
        space.remove(lines[2])


def test_namespace_get_hasattr_setstate():
    doc, msp, lines = _doc_with_lines(1)
    dxf = lines[0].dxf
    assert dxf.get("layer") == "0" and dxf.hasattr("layer")
    assert dxf.get("color") is None and dxf.get("color", 7) == 7
    assert not dxf.hasattr("color")
    with pytest.raises(ezdxf.DXFAttributeError):
        dxf.get("no_such_attribute")
    ns = DXFNamespace.__new__(DXFNamespace)
    ns.__setstate__({"a": 1})
    assert ns.__dict__ == {"a": 1}
    with pytest.raises(TypeError, match="invalid state: list"):
        ns.__setstate__([])


def test_set_owner_as_ezdxf_does():
    doc, msp, lines = _doc_with_lines(1)
    e = lines[0]
    e.set_owner("ABC", 1)
    assert e.dxf.owner == "ABC" and e.dxf.paperspace == 1
    e.set_owner(None, 0)
    assert e.dxf.owner is None and not e.dxf.hasattr("paperspace")
    e.set_owner("DEF")
    assert e.dxf.owner == "DEF" and not e.dxf.hasattr("paperspace")


def test_set_owner_goes_through_a_replaced_setattr(monkeypatch):
    doc, msp, lines = _doc_with_lines(1)
    seen = []
    real = DXFNamespace.__setattr__

    def spy(self, key, value):
        seen.append(key)
        real(self, key, value)

    monkeypatch.setattr(DXFNamespace, "__setattr__", spy)
    lines[0].set_owner("XYZ", 1)
    assert seen == ["owner", "paperspace"] and lines[0].dxf.owner == "XYZ"


def test_the_python_methods_stay_reachable():
    from ezdxf.entities import dxfgfx, dxfns

    assert dxfns.python_methods["get"] is not fastdb.ns_get
    assert dxfns.python_methods["get"].__qualname__ == "DXFNamespace.get"
    assert dxfgfx.python_set_owner.__qualname__ == "DXFGraphic.set_owner"
