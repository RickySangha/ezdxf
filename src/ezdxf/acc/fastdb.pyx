# cython: language_level=3
# Copyright (c) 2026, the civil fork of ezdxf
# License: MIT License
"""Faster versions of the hottest ezdxf internals, each giving exactly the
answer of the Python code it stands in for. ezdxf uses them where
``ezdxf.acc.USE_C_EXT`` holds (see ``setup()`` below); with the C extensions
disabled, ezdxf runs its own Python code.

- ``list_remove``: ``list.remove`` for an entity space. The search skips the
  rich comparison only where it cannot matter: an element and an entity whose
  types both compare as ``object`` does, where equal means identical.
- ``alive``, ``alive_item``: ``entity.is_alive`` for the walks that leave out
  deleted entities (``EntitySpace.__iter__``, ``EntityDB.items`` and friends).
- ``ns_hasattr``, ``ns_get``, ``ns_setstate``: ``DXFNamespace.hasattr``,
  ``.get`` and ``.__setstate__``, reading or setting the namespace's own
  dictionary and handing every other case to ezdxf's Python method.
- ``set_owner``: ``DXFGraphic.set_owner``, storing the owner handle and the
  paperspace flag straight into the namespace's dictionary where
  ``DXFNamespace.__setattr__`` would store them unchanged.
"""
from cpython.object cimport PyObject, PyTypeObject, Py_TYPE, richcmpfunc

cdef extern from "Python.h":
    PyTypeObject PyBaseObject_Type
    object PyObject_GenericGetDict(object o, void *context)
    int PyObject_GenericSetAttr(object o, object name, object value) except -1

cdef object _MISSING = object()

# set by setup(): ezdxf's own classes and Python methods
cdef object _ENTITY_IS_ALIVE = None     # DXFEntity.is_alive (the property)
cdef object _NS_TYPE = None             # DXFNamespace
cdef object _NS_SETATTR = None          # DXFNamespace.__setattr__, ezdxf's own
cdef object _PY_HASATTR = None
cdef object _PY_GET = None
cdef object _PY_SET_OWNER = None
cdef object _OWNER_FITS = None
cdef dict _ALIVE_BY_TYPE = {}           # type -> its is_alive is DXFEntity's
cdef dict _PLAIN_NS = {}                # namespace type -> its hasattr is ns_hasattr
cdef dict _FITS = {}                    # DXFATTRIBS -> owner/paperspace as ezdxf's


def setup_alive(entity_is_alive) -> None:
    """``DXFEntity.is_alive``, the property ``alive`` tests in C."""
    global _ENTITY_IS_ALIVE
    _ENTITY_IS_ALIVE = entity_is_alive
    _ALIVE_BY_TYPE.clear()


def setup_ns(ns_type, ns_setattr, py_hasattr, py_get) -> None:
    """``DXFNamespace`` with ezdxf's own ``__setattr__``, ``hasattr`` and ``get``."""
    global _NS_TYPE, _NS_SETATTR, _PY_HASATTR, _PY_GET
    _NS_TYPE = ns_type
    _NS_SETATTR = ns_setattr
    _PY_HASATTR = py_hasattr
    _PY_GET = py_get
    _PLAIN_NS.clear()


def setup_owner(py_set_owner, owner_fits) -> None:
    """ezdxf's ``DXFGraphic.set_owner``, and the test that an entity's owner and
    paperspace attributes are defined as ezdxf defines them on DXFGraphic."""
    global _PY_SET_OWNER, _OWNER_FITS
    _PY_SET_OWNER = py_set_owner
    _OWNER_FITS = owner_fits
    _FITS.clear()


def list_remove(list lst, object obj) -> None:
    """``lst.remove(obj)``: the same element removed, the same error."""
    cdef richcmpfunc plain = PyBaseObject_Type.tp_richcompare
    cdef bint obj_plain = Py_TYPE(obj).tp_richcompare == plain
    cdef Py_ssize_t i = 0
    cdef object item
    while i < len(lst):
        item = lst[i]
        if item is obj:
            del lst[i]
            return
        if not (obj_plain and Py_TYPE(item).tp_richcompare == plain):
            if item == obj:
                del lst[i]
                return
        i += 1
    raise ValueError("list.remove(x): x not in list")


cdef inline bint _alive(object e) except -1:
    cls = type(e)
    own = _ALIVE_BY_TYPE.get(cls)
    if own is None:
        own = getattr(cls, "is_alive", None) is _ENTITY_IS_ALIVE
        _ALIVE_BY_TYPE[cls] = own
    if own:
        return hasattr(e, "dxf")
    return bool(e.is_alive)


def alive(e) -> bool:
    """``e.is_alive``"""
    return _alive(e)


def alive_item(tuple pair) -> bool:
    """``pair[1].is_alive``, for a dict's (handle, entity) items"""
    if len(pair) != 2:
        raise TypeError("alive_item: a (key, value) pair")
    return _alive(pair[1])


def ns_hasattr(self, key) -> bool:
    """``DXFNamespace.hasattr``: ``key in self.__dict__``"""
    d = PyObject_GenericGetDict(self, NULL)
    if type(d) is dict:
        return key in <dict>d
    return _PY_HASATTR(self, key)


def ns_get(self, key, default=None):
    """``DXFNamespace.get``: the namespace's own value where it holds `key`,
    else ezdxf's method (callbacks, defaults and DXFAttributeError)."""
    cls = type(self)
    plain = _PLAIN_NS.get(cls)
    if plain is None:
        plain = getattr(cls, "hasattr", None) is ns_hasattr
        _PLAIN_NS[cls] = plain
    if plain:
        d = PyObject_GenericGetDict(self, NULL)
        if type(d) is dict:
            v = (<dict>d).get(key, _MISSING)
            if v is not _MISSING:
                return v
    return _PY_GET(self, key, default)


def ns_setstate(self, state) -> None:
    """``DXFNamespace.__setstate__``"""
    if not isinstance(state, dict):
        raise TypeError(f"invalid state: {type(state).__name__}")
    PyObject_GenericSetAttr(self, "__dict__", state)


cdef int _owner_store(object ent, object owner, object paperspace) except -1:
    """1 stored, 0 not this call's to store (ezdxf's method decides)"""
    if owner is not None and type(owner) is not str:
        return 0
    if type(paperspace) is not int or not (paperspace == 0 or paperspace == 1):
        return 0
    try:
        edict = PyObject_GenericGetDict(ent, NULL)
    except (AttributeError, TypeError):
        return 0
    if type(edict) is not dict or "DXFATTRIBS" in <dict>edict:
        return 0
    ns = (<dict>edict).get("dxf")
    if ns is None or type(ns) is not _NS_TYPE or getattr(_NS_TYPE, "__setattr__") is not _NS_SETATTR:
        return 0
    try:
        d = PyObject_GenericGetDict(ns, NULL)
    except (AttributeError, TypeError):
        return 0
    if type(d) is not dict or (<dict>d).get("_entity") is not ent:
        return 0
    attribs = getattr(type(ent), "DXFATTRIBS", None)
    if attribs is None or hasattr(type(attribs), "__get__"):
        return 0
    try:
        fits = _FITS.get(attribs)
    except TypeError:  # unhashable: ezdxf's method
        return 0
    if fits is None:
        fits = bool(_OWNER_FITS(attribs))
        _FITS[attribs] = fits
    if not fits:
        return 0
    (<dict>d)["owner"] = owner
    if paperspace:
        (<dict>d)["paperspace"] = paperspace
    else:
        (<dict>d).pop("paperspace", None)
    return 1


def set_owner(self, owner, paperspace=0) -> None:
    """``DXFGraphic.set_owner``"""
    if _OWNER_FITS is not None and _NS_TYPE is not None and _owner_store(self, owner, paperspace):
        return
    _PY_SET_OWNER(self, owner, paperspace)
