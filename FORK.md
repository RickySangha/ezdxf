# The civil fork of ezdxf

A fork of [ezdxf](https://github.com/mozman/ezdxf) 1.4.5, kept for an engine
that builds on it. It holds general ezdxf fixes and changes only, each one
commit with its test, and offers every general bug fix back upstream, so it
shrinks over time.

- Branch `civil/1.4.5`, on ezdxf's tag `v1.4.5`.
- Each tag `v1.4.5+civil.N` builds Windows (AMD64) and macOS (Apple Silicon)
  wheels (CPython 3.12–3.14, with ezdxf's own accelerators) through
  `.github/workflows/civil_wheels.yml` and attaches them, with their SHA-256 sums, to the tag's release. Nothing
  goes to PyPI; ezdxf's own deploy workflows are removed on this branch.
- Changes are Python, or Cython beside ezdxf's own accelerators in
  `ezdxf.acc` (built into the wheel, with ezdxf's Python code as the fallback
  where the C extensions are off). Never hand-written C on CPython internals.

ezdxf is © Manfred Moitzi and released under the MIT License (`LICENSE`),
which this fork keeps.
