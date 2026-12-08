# civil fork: a copied dictionary says which entries it could not copy
import ezdxf
from ezdxf.entities.copy import CopyNotSupported, default_copy
from ezdxf.entities import DXFObject


class UnknownEntity(DXFObject):
    def copy(self, copy_strategy=default_copy):
        raise CopyNotSupported()


def _line_with_uncopyable_entry(msp):
    line = msp.add_line((0, 0), (10, 0))
    dictionary = line.new_extension_dict().dictionary
    dictionary["LOST"] = UnknownEntity()
    dictionary.add_new_dict("KEPT")
    return line


def test_a_copy_records_the_entries_it_skipped():
    msp = ezdxf.new().modelspace()
    line = _line_with_uncopyable_entry(msp)
    clone = line.copy()
    copied = clone.get_extension_dict().dictionary
    assert "KEPT" in copied and "LOST" not in copied
    assert [key for key, _ in copied.copy_skipped] == ["LOST"]


def test_the_record_does_not_depend_on_the_source():
    """The copy keeps its record when the source changes or goes (lossy_copies
    in the civil engine reads it after a copy-and-delete "move")."""
    msp = ezdxf.new().modelspace()
    line = _line_with_uncopyable_entry(msp)
    clone = line.copy()
    line.get_extension_dict().dictionary.discard("LOST")
    line.get_extension_dict().dictionary.discard("KEPT")
    assert [key for key, _ in clone.get_extension_dict().dictionary.copy_skipped] == ["LOST"]


def test_a_copy_of_a_copy_carries_the_record_on():
    msp = ezdxf.new().modelspace()
    line = _line_with_uncopyable_entry(msp)
    second = line.copy().copy()
    assert [key for key, _ in second.get_extension_dict().dictionary.copy_skipped] == ["LOST"]


def test_a_dictionary_that_lost_nothing_records_nothing():
    msp = ezdxf.new().modelspace()
    line = msp.add_line((0, 0), (1, 0))
    line.new_extension_dict().dictionary.add_new_dict("KEPT")
    assert line.copy().get_extension_dict().dictionary.copy_skipped == ()
    assert line.get_extension_dict().dictionary.copy_skipped == ()
