#!/usr/bin/env python3
"""WP-26: the example of the README compiles and draws the drawing that it says, and every function that the README names is in the file that others import."""

import os
from pathlib import Path
import re
import subprocess
import tempfile

from suite import ROOT, SCRIPTS

TEXT = (ROOT / "README.md").read_text()
FAILSAFE = (ROOT / "tests/wp16_compile.npk").read_text()
FAILSAFE = FAILSAFE[FAILSAFE.index("func:failsafe"):]
IMPORT = 'use "../../npksvg/src/api/npksvg_api.npk".*;'

example = re.search(r"```nitpick\n(.*?)```", TEXT, re.S)[1]
assert example.startswith(IMPORT)
with tempfile.TemporaryDirectory(prefix="npksvg-readme-") as folder:
    here = os.path.relpath(ROOT, folder)
    (Path(folder) / "example.npk").write_text(f"""mod:example;
use "{here}/src/api/npksvg_api.npk".*;
use "{here}/tools/files.npk".*;
{example[len(IMPORT):]}
func:main = int32(cstring[]:argv) {{
    FileBytes:f = raw load_file(raw arg(argv, 1i64));
    Theme:t = Theme{{ accent: 4278190335i64 }};
    int64:n = raw draw(f.bytes[0i64...f.bytes.len], 24i64, @t);
    exit (is (n < 0i64) : 80i32 : n =>! int32);
}};
{FAILSAFE}""")
    subprocess.run([SCRIPTS / "build.sh", "-o", folder, f"{folder}/example.npk"], check=True, stdout=subprocess.DEVNULL)
    for file, status in (ROOT / "tests/corpus/theme.svg", 4), (ROOT / "README.md", 80):
        for level in "O0", "O2":
            assert subprocess.run([f"{folder}/example.{level}", file]).returncode == status, (file, level)

api = (ROOT / "src/api/npksvg_api.npk").read_text()
named = {n for row in re.findall(r"^\| (?:Compile|Emit|Read|Packs|Pointing) \|(.*)", TEXT, re.M) for n in re.findall(r"`(\w+)`", row)}
assert len(named) > 20
for name in named:
    modules = [p for p in (ROOT / "src").rglob("*.npk") if re.search(rf"^pub (?:func|trait|struct):{name}\b", p.read_text(), re.M)]
    assert any(re.search(rf'{p.stem}\.npk"\.(\*|{{[^}}]*\b{name}\b)', api) for p in modules), f"{name} is not in the API"
print(f"WP-26 PASS: the example of the README draws its icon, and the {len(named)} names of its tables are there")
