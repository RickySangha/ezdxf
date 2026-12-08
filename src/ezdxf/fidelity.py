# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""Saving a drawing as it was read (civil fork, opt-in).

ezdxf reads a DXF file into its own model and writes that model back, so a
plain load and save rewrites what an application such as AutoCAD wrote: it
fills defaults the file never set, drops codes its loaders skip, re-sorts
lists, adds its own stamp and renumbers the handle seed. This module lets an
application keep what the file held for everything it did not change.

One switch turns it on: :data:`AS_READ`. While it is ``True``:

- the loaders keep what they read and drop, on the entity it belongs to
  (BLOCK/ENDBLK colour, lineweight and linetype scale, BLOCK codes past the
  flags, the BLOCK_RECORD preview icon and BLKREFS list, the order of
  ACAD_REACTORS, the DIMSTYLE table's own tags, LWPOLYLINE vertex
  identifiers, MULTILEADER leader lines as read, clockwise hatch edge angles
  as read, and the layers ezdxf adds on load);
- a drawing marked by :func:`mark_loaded` right after it is read is written
  as read inside :func:`save_as_read`: attributes of the entities it held are
  written as read (a set value even when it equals ezdxf's default), the
  header limits, the handle seed (as read, or one past the highest handle)
  and the layout block flags are kept, ezdxf adds no stamp of its own, MTEXT
  column data carries the attachment point in its 70, ATTRIB/ATTDEF R2018
  tags are written only where the attribute had them, DIMPOST/DIMAPOST stay
  in an R2007+ DIMSTYLE, a CLASS ezdxf adds is kept only when an object
  uses it, the layers ezdxf added are written only when something is drawn
  on them, and the source file's annotative scale copies and MULTILEADERs
  are written with the file's own spelling of their numbers while every
  value is the one ezdxf would write.

What is kept is only written while it still describes the entity (the same
vertex count, the same handles, the same angles...). Entities created after
the load are written by ezdxf's own rules. With :data:`AS_READ` off (the
default) nothing is kept and every save is ezdxf's.

(civil fork)
"""
from __future__ import annotations

import contextlib
from typing import Any, Iterator, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from ezdxf.document import Drawing
    from ezdxf.entities import DXFEntity
    from ezdxf.lldxf.tagwriter import AbstractTagWriter

__all__ = ["AS_READ", "mark_loaded", "loaded_handles", "save_as_read", "saving"]

#: The switch: keep what the loaders read and drop, and let a marked drawing be
#: saved as read inside :func:`save_as_read`. Off by default.
AS_READ = False

# --- what is kept, by attribute name -----------------------------------------
#: Drawing: the handles it held when marked
LOADED = "_fidelity_loaded"
#: Drawing: $HANDSEED when marked
SEED = "_fidelity_seed"
#: Drawing: the file it was read from, when marked
SOURCE = "_fidelity_source"
#: Drawing: handles numbered at or past the seed while loading (placeholders)
PLACEHOLDERS = "_fidelity_placeholders"
#: Drawing: the layers ezdxf added on load
REQUIRED_LAYERS = "_fidelity_required_layers"
#: BLOCK/ENDBLK: AcDbEntity tags past 8/67, as (code, value)
ENTITY_TAGS = "_fidelity_entity_tags"
#: BLOCK: AcDbBlockBegin codes ezdxf skips (an xref's 71)
BEGIN_TAGS = "_fidelity_begin_tags"
#: BLOCK_RECORD: the 310 preview icon, as hex chunks
PREVIEW = "_fidelity_preview"
#: BLOCK_RECORD: the handles of the block's entities when marked
PREVIEW_OF = "_fidelity_preview_of"
#: BLOCK_RECORD: the BLKREFS handles, in order
BLKREFS = "_fidelity_blkrefs"
#: Reactors: the handles, in the order read
ORDER = "_fidelity_order"
#: DIMSTYLE TABLE head: its AcDbDimStyleTable tags past the marker
HEAD = "_fidelity_head"
#: LWPOLYLINE: (vertex count when read, {vertex index: 91 identifier})
VERTEX_IDS = "_fidelity_vertex_ids"
#: MULTILEADER leader line: (its state when read, its tags)
LINE = "_fidelity_line"
#: clockwise hatch edge: ((start, end) when read, (50, 51) as read)
ANGLES = "_fidelity_angles"

#: types whose loader reads every code ezdxf writes: an unset attribute was
#: absent from the file and gets no default either
STRICT_TYPES = frozenset({"DIMSTYLE", "MATERIAL"})
#: attributes ezdxf sets itself on load (``paperspace = 0`` on the SEQEND,
#: ATTRIB and VERTEX it links): ezdxf's export rule stands for them
SET_ON_LOAD = frozenset({"paperspace"})

# --- the save under way (one at a time) --------------------------------------
#: the drawing being saved as read, or None
doc: Optional[Drawing] = None
#: the handles it held when marked, while it is saved as read, else None
loaded: Optional[frozenset] = None
_refs: Optional[dict[str, set[str]]] = None
#: the handles of the layers ezdxf added on load that nothing uses
unused_layers: frozenset = frozenset()
#: {handle: ((code, text), ...)} of the source file's scale copies and MULTILEADERs
spelled: dict[str, tuple] = {}

#: the records written with the source file's own text: the scale copies (by
#: the end of their type, in OBJECTS) and MULTILEADERs (anywhere)
_SCALE_COPY = b"CONTEXTDATA_CLASS"
_MULTILEADER = b"MULTILEADER"


def _hex(h: Any) -> int:
    try:
        return int(h, 16)
    except (TypeError, ValueError):
        return 0


def mark_loaded(drawing: Drawing) -> int:
    """Remember which entities `drawing` holds, right after it is read and
    before anything edits it. Returns their count. A drawing restored from a
    pickle carries its marks; mark it again after every read."""
    handles = frozenset(drawing.entitydb.keys())
    seed = drawing.header.get("$HANDSEED")
    setattr(drawing, LOADED, handles)
    setattr(drawing, SEED, seed)
    setattr(drawing, SOURCE, drawing.filename)
    # numbered at or past the seed while loading: ezdxf's own placeholders (a
    # SEQEND for every INSERT without attributes), never written
    setattr(drawing, PLACEHOLDERS, frozenset(h for h in handles if _hex(h) >= _hex(seed)))
    for record in drawing.block_records:
        if getattr(record, PREVIEW, None) is not None:
            setattr(record, PREVIEW_OF, tuple(e.dxf.handle for e in record.entity_space))
    return len(handles)


def loaded_handles(drawing: Drawing) -> Optional[frozenset]:
    """The handles `drawing` held when marked, or None."""
    return getattr(drawing, LOADED, None)


def saving(drawing: Any) -> bool:
    """`drawing` is the one being saved as read."""
    return doc is not None and drawing is doc


def is_as_read(entity: DXFEntity) -> bool:
    """`entity` was in the drawing when it was marked, and is saved as read."""
    return loaded is not None and entity.dxf.handle in loaded


@contextlib.contextmanager
def save_as_read(drawing: Drawing) -> Iterator[None]:
    """Save `drawing` as read inside this block: a no-op while :data:`AS_READ`
    is off or when the drawing was never marked."""
    global doc, loaded, _refs, unused_layers, spelled
    handles = loaded_handles(drawing)
    if not AS_READ or handles is None:
        yield
        return
    doc, loaded, _refs = drawing, handles, None
    try:
        unused_layers = _unused_required_layers(drawing)
        # before the save opens its file, which may be the one read
        spelled = _spelled_records(getattr(drawing, SOURCE, None))
        yield
    finally:
        doc, loaded, _refs, unused_layers, spelled = None, None, None, frozenset(), {}


# --- helpers of the save -----------------------------------------------------

def inserts_of(name: str) -> set[str]:
    """The live INSERTs of block `name` in the drawing being saved."""
    global _refs
    if _refs is None:
        _refs = {}
        for entity in doc.entitydb.values():  # type: ignore[union-attr]
            if entity.dxftype() == "INSERT" and entity.is_alive:
                _refs.setdefault(entity.dxf.name.upper(), set()).add(entity.dxf.handle)
    return _refs.get(name.upper(), set())


def handle_seed(drawing: Drawing) -> str:
    """The handle seed as read, or one past the highest handle the drawing
    holds when that is larger (ezdxf's placeholders and the unused layers it
    added are never written, so they do not count)."""
    read = _hex(getattr(drawing, SEED, None))
    placeholders = getattr(drawing, PLACEHOLDERS, frozenset())
    db = drawing.entitydb
    top = 0
    for h, entity in db.items():
        n = _hex(h)
        if n <= top:
            continue
        if h in placeholders and _unwritten_seqend(db, entity):
            continue
        if h in unused_layers:
            continue
        top = n
    return f"{max(read, top + 1):X}"


def _unwritten_seqend(db, entity) -> bool:
    """An INSERT's SEQEND is written only when the INSERT has attributes."""
    if entity.dxftype() != "SEQEND":
        return False
    parent = db.get(entity.dxf.get("owner"))
    return parent is not None and parent.dxftype() == "INSERT" and not parent.attribs


def _unused_required_layers(drawing: Drawing) -> frozenset:
    """The layers ezdxf added on load (never ``0``) that nothing is drawn on."""
    from ezdxf.entities.dxfgfx import DXFGraphic

    db = drawing.entitydb
    names = {}
    for h in getattr(drawing, REQUIRED_LAYERS, ()):
        layer = db.get(h)
        if layer is not None and layer.is_alive and layer.dxf.name != "0":
            names[layer.dxf.name.lower()] = h
    if not names:
        return frozenset()
    for entity in db.values():
        if not isinstance(entity, DXFGraphic):
            continue
        names.pop(entity.dxf.layer.lower(), None)
        if entity.dxftype() == "VIEWPORT":
            for name in entity.frozen_layers:
                names.pop(name.lower(), None)
        if not names:
            break
    return frozenset(names.values())


def _spelled_records(path) -> dict[str, tuple]:
    """The source file's scale copies and MULTILEADERs as (code, text) pairs,
    by handle. The file's bytes are searched for their type, the copies only
    in the OBJECTS section (found from the end: it is the last large
    section), not parsed."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except (OSError, TypeError):
        return {}
    out: dict[str, tuple] = {}
    for nl in (b"\r\n", b"\n"):
        section = data.rfind(b"SECTION" + nl + b"  2" + nl + b"OBJECTS" + nl)
        if section >= 0:
            break
    else:
        return out
    _collect(data, b"\n" + _MULTILEADER + nl, 0, nl, out)
    _collect(data, _SCALE_COPY, section, nl, out)
    return out


def _collect(data: bytes, needle: bytes, start: int, nl: bytes, out: dict) -> None:
    """Each record whose type line holds `needle`, from `start` on."""
    end_of_record, split = b"\n  0" + nl, nl.decode()
    find = data.find
    i = find(needle, start)
    while i >= 0:
        line = data.rfind(b"\n", 0, i + 1 if needle[:1] == b"\n" else i) + 1  # the type's line
        first = data.rfind(b"\n", 0, line - 1) + 1  # its code line
        if data[first:line].strip() != b"0":  # not a record's type
            i = find(needle, i + len(needle))
            continue
        end = find(end_of_record, line)
        if end < 0:
            return
        try:
            # the record less the line end before the next record's code line
            lines = data[first:end + 1 - len(nl)].decode("utf-8").split(split)
            pairs = tuple(zip(map(int, lines[0::2]), lines[1::2]))
        except (UnicodeDecodeError, ValueError):
            pairs = ()
        handle = next((text for code, text in pairs if code == 5), None)
        if handle and len(lines) % 2 == 0:
            out[handle.upper()] = pairs
        i = find(needle, end)


def _same_values(tags, spelled_tags) -> bool:
    """`tags` (an export, one tag per line) carry the values of `spelled_tags`."""
    from ezdxf.lldxf.types import DXFBinaryTag

    if len(tags) != len(spelled_tags):
        return False
    for tag, (code, text) in zip(tags, spelled_tags):
        if tag.code != code:
            return False
        value = tag.value
        try:
            if isinstance(tag, DXFBinaryTag):
                same = bytes(value).hex().upper() == text.strip().upper()
            elif isinstance(value, float):
                same = float(text) == value
            elif isinstance(value, int):
                same = int(text) == value
            else:
                same = value == text
        except ValueError:
            return False
        if not same:
            return False
    return True


def export_as_spelled(entity: DXFEntity, tagwriter: AbstractTagWriter, export) -> bool:
    """Write `entity` with the source file's own text when it is one of the
    spelled records and `export` (its own export, called as
    ``export(tagwriter)``) writes the same values. Returns False when nothing
    was written and the caller exports as usual."""
    from ezdxf.lldxf.tagwriter import TagCollector
    from ezdxf.lldxf.types import DXFTag

    record = spelled.get(entity.dxf.handle)
    if record is None or not is_as_read(entity):
        return False

    class _Collector(TagCollector):
        # the tags as written, without TagCollector's cast of every value (an
        # export's values are typed already)
        def write_tag2(self, code: int, value) -> None:
            self.tags.append(DXFTag(code, value))

    collector = _Collector(dxfversion=tagwriter.dxfversion,
                           write_handles=getattr(tagwriter, "write_handles", True),
                           optional=getattr(tagwriter, "force_optional", True))
    export(collector)
    if _same_values(collector.tags, record):
        tagwriter.write_str("".join(f"{code:3d}\n{text}\n" for code, text in record))
        return True
    return False
