#!/usr/bin/env python3
"""The blueprint against itself and against the code: every file of the library is in the file tree and belongs to a work package, no file has two of
them, each gate belongs to one, and nothing under src/ works with floating point, files or sockets."""

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "research/NPKSVG-MASTER-BLUEPRINT.md").read_text()


def rows(prefix: str, count: int) -> dict[str, list[str]]:
    """The cells of a table whose first one is `PREFIXnn`"""
    found = {}
    for line in TEXT.splitlines():
        if m := re.match(rf"\| \*\*`({prefix}\d\d)`\*\* \|", line):
            assert m[1] not in found, f"{m[1]} is there twice"
            found[m[1]] = [cell.strip() for cell in line.split(" | ")]
    want = {f"{prefix}{n:02}" for n in range(1, count + 1)}
    assert set(found) == want, f"rows of {prefix}: {sorted(want ^ set(found))}"
    return found


def spelled(name: str) -> list[str]:
    """a.{b,c} is a.b and a.c"""
    m = re.fullmatch(r"(.*)\{(.*)\}", name)
    return [m[1] + end for end in m[2].split(",")] if m else [name]


# --- Work packages, their files and gates
owner, gated = {}, set()
for wp, cells in rows("WP-SVG-", 30).items():
    for name in re.findall(r"`([^`]+)`", cells[2]):
        for path in spelled(name):
            assert path not in owner, f"{path} belongs to {owner[path]} and {wp}"
            owner[path] = wp
    gates = {f"AT-SVG-{n:02}" for a, b in re.findall(r"`AT-SVG-(\d\d)(?:\.\.(\d\d))?`", cells[-1]) for n in range(int(a), int(b or a) + 1)}
    assert gates, f"{wp} names no gate"
    gated |= gates
gates = set(re.findall(r"^\d+\. \*\*`(AT-SVG-\d\d)`", TEXT, re.M))
assert gates == gated and len(gates) == 26, sorted(gates ^ gated)
rows("PORT-SVG-", 14)

# --- The file tree
start = TEXT.index("```\nnpksvg/")
tree, folders = set(), []
for line in TEXT[start:TEXT.index("\n```", start + 5)].splitlines():
    if m := re.match(r"((?:│   |    )*)[├└]── ([\w./-]+)(?:\s+#.*)?$", line):
        folders[len(m[1]) // 4:] = [m[2].strip("/")]
        if not m[2].endswith("/"):
            tree.add("/".join(folders))
there = {str(p.relative_to(ROOT)) for folder in ("src", "tools", "scripts") for p in (ROOT / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts}
assert there <= tree, f"not in the file tree: {sorted(there - tree)}"
assert there <= set(owner), f"without a work package: {sorted(there - set(owner))}"
suites = {f"tests/{p.name}" for p in (ROOT / "tests").glob("wp*")}
assert suites <= set(owner), f"without a work package: {sorted(suites - set(owner))}"

# --- What the library may not have
for path in (ROOT / "src").rglob("*.npk"):
    text = re.sub(r"//.*", "", path.read_text())
    assert not re.search(r"\bflt(32|64)\b", text), f"{path} has floating point"
    assert not re.search(r"\bsys\(", text), f"{path} calls the system"
unknown = set(re.findall(r"AT-SVG-\d\d", (ROOT / "scripts/ci.sh").read_text())) - gates
assert not unknown, f"scripts/ci.sh names {sorted(unknown)}"
print(f"plan PASS: 30 work packages, 14 ports and 26 gates fit together; {len(there)} of {len([p for p in tree if p.startswith(('src/', 'tools/', 'scripts/'))])} files are there, "
      "without floating point and without calls of the system")
