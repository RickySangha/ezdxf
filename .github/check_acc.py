"""Fail unless the installed ezdxf has every C extension setup.py names."""
import importlib
import re
import sys
from pathlib import Path

SETUP = Path(__file__).resolve().parent.parent / "setup.py"
names = re.findall(r'"(ezdxf\.acc\.\w+)"', SETUP.read_text(encoding="utf8"))
if not names:
    sys.exit("no C extensions found in setup.py")
for name in names:
    file = importlib.import_module(name).__file__ or ""
    if not file.endswith((".pyd", ".so")):
        sys.exit(f"{name} is not compiled: {file}")

import ezdxf

if not ezdxf.options.use_c_ext:
    sys.exit("ezdxf does not use its C extensions")
print(f"ezdxf {ezdxf.__version__}: {len(names)} C extensions")
