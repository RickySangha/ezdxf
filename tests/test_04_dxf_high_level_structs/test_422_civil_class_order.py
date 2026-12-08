# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""The CLASS entries ezdxf adds on save for the object types a drawing uses
come in a stable order: the same drawing saved under two PYTHONHASHSEED
values gives the same bytes (civil-platform issue 0170)."""
import os
import subprocess
import sys

import pytest

_SAVE = r"""
import io, sys
import ezdxf
from ezdxf.math import Vec2
ezdxf.options.write_fixed_meta_data_for_testing = True
doc = ezdxf.new("R2018")
msp = doc.modelspace()
ml = msp.add_multileader_mtext("Standard")
ml.set_content("x")
ml.build(insert=Vec2(0, 0))
msp.add_mpolygon().paths.add_polyline_path([(0, 0), (1, 0), (1, 1)])
msp.add_helix(1, 1, 2)
msp.add_wipeout([(0, 0), (1, 0), (1, 1)])
msp.add_arc_dim_cra((0, 0), 1, 0, 90, 1.5).render()
msp.add_image(doc.add_image_def("a.png", (10, 10)), (0, 0), (1, 1))
msp.add_underlay(doc.add_underlay_def("a.pdf", "pdf"), (0, 0))
msp.add_underlay(doc.add_underlay_def("a.dwf", "dwf"), (0, 0))
msp.add_underlay(doc.add_underlay_def("a.dgn", "dgn"), (0, 0))
doc.objects.add_geodata(msp.dxf.handle)
stream = io.StringIO()
doc.write(stream)
sys.stdout.buffer.write(stream.getvalue().encode("utf8"))
"""


def _saved(seed: str) -> bytes:
    env = dict(os.environ, PYTHONHASHSEED=seed)
    return subprocess.run(
        [sys.executable, "-c", _SAVE], env=env, capture_output=True, check=True
    ).stdout


def _classes(dxf: bytes) -> list[str]:
    lines = dxf.decode("utf8").splitlines()
    start = lines.index("CLASSES")
    end = lines.index("ENDSEC", start)
    return [lines[i + 2] for i in range(start, end) if lines[i] == "CLASS"]


@pytest.mark.parametrize("seed", ["1", "2", "3"])
def test_same_bytes_under_two_hash_seeds(seed):
    base = _saved("0")
    other = _saved(seed)
    assert _classes(base) == _classes(other)
    assert base == other


def test_the_drawing_adds_classes_beyond_the_required_ones():
    names = _classes(_saved("0"))
    for name in ("ARC_DIMENSION", "MPOLYGON", "HELIX", "WIPEOUT", "GEODATA"):
        assert name in names
