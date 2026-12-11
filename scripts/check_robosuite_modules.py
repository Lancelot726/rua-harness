"""Report robosuite submodules referenced by a package that no longer import."""

import importlib
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
mods = set()
for path in root.rglob("*.py"):
    text = path.read_text(errors="ignore")
    mods.update(re.findall(r"(?:from|import)\s+(robosuite[\w\.]*)", text))

bad = []
for name in sorted(mods):
    try:
        importlib.import_module(name)
    except Exception as exc:
        bad.append((name, type(exc).__name__, str(exc)[:90]))

for name, kind, msg in bad:
    print(f"{name} | {kind} | {msg}")
print(f"checked={len(mods)} bad={len(bad)}")
