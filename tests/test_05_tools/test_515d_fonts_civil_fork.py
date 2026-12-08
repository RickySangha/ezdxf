# Copyright (c) 2026, civil fork of ezdxf
# License: MIT License
"""The civil fork's font fixes: a scan forgets stale family matches, a shape
font ignores glyphs a stand-in filed under its name, and SHX names can
resolve as AutoCAD resolves them."""
import pathlib

import pytest

from ezdxf.fonts import fonts, shapefile

STROKE_FONTS = pathlib.Path(__file__).parents[2] / "fonts" / "strokefonts"
SHX = "iso3098.shx"


@pytest.fixture(scope="module", autouse=True)
def stroke_fonts():
    if not (STROKE_FONTS / SHX).exists():
        pytest.skip(reason="the repository's stroke fonts are not available")
    fonts.font_manager.scan_folder(STROKE_FONTS)


@pytest.fixture
def options():
    saved = fonts.SHAPE_FILES, fonts.SHX_SUBSTITUTE
    yield
    fonts.SHAPE_FILES, fonts.SHX_SUBSTITUTE = saved


def test_a_scan_forgets_the_family_matches_made_before_it(tmp_path):
    manager = fonts.font_manager
    manager._match_cache[12345] = None  # a miss remembered before the scan
    manager.scan_folder(tmp_path)
    assert 12345 not in manager._match_cache


def test_a_shape_font_ignores_glyphs_a_stand_in_filed_under_its_name():
    caches = fonts.ShapeFileFont._glyph_caches
    saved = caches.get(SHX)
    caches[SHX] = object()  # not a shape file's glyphs
    try:
        glyphs = fonts.ShapeFileFont(SHX, 1.0).glyph_cache
        assert isinstance(glyphs, shapefile.GlyphCache)
        assert caches[SHX] is glyphs
    finally:
        if saved is None:
            caches.pop(SHX, None)
        else:
            caches[SHX] = saved


def test_by_default_shx_names_resolve_as_ezdxf_does(options):
    fonts.SHAPE_FILES = None
    assert fonts.resolve_font_face(SHX, order="s").filename.lower() == SHX


def test_autocad_order_finds_the_shape_file_for_a_bare_name(options):
    fonts.SHAPE_FILES = True
    assert fonts.resolve_font_face("iso3098").filename.lower() == SHX


def test_autocad_order_substitutes_an_unknown_shape_file(options):
    fonts.SHAPE_FILES, fonts.SHX_SUBSTITUTE = True, SHX
    assert fonts.resolve_font_face("NO-SUCH-FONT.SHX").filename.lower() == SHX


def test_without_shape_files_an_shx_name_never_gets_one(options):
    fonts.SHAPE_FILES = False
    face = fonts.resolve_font_face(SHX)
    assert not face.filename.lower().endswith((".shx", ".shp"))
