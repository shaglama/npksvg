#!/usr/bin/env python3
"""WP-19 (AT-SVG-06, 17, 24): small files that would become very large, or never end. References that come back to where they are, of every kind, leave out one element and nothing else. Whatever
doubles and doubles again, through any kind of reference and through drawings in data: URIs, is refused after no more elements, commands and memory than the budget has, and soon."""

from base64 import b64encode
import resource

from compiler import ERRORS, compiled, program, svg
from drawing import KINDS
from suite import spread

R = '<rect width="9" height="9" {}/>'
STOP = '<stop stop-color="red"/>'
uri = lambda document: "data:image/svg+xml;base64," + b64encode(document.encode()).decode()

# --- What comes back to where it is. A second rectangle shows that the rest is drawn
AROUND = {
    "itself": '<use id="a" xlink:href="#a"/>', "its group": '<g id="a"><use xlink:href="#a"/></g>', "two groups": '<g id="a"><use xlink:href="#b"/></g><g id="b"><use xlink:href="#a"/></g>',
    "the document": '<use xlink:href="#root"/>', "a symbol": '<symbol id="a"><use xlink:href="#a"/></symbol><use xlink:href="#a"/>',
    "a clip": '<clipPath id="a" clip-path="url(#a)"><rect width="5" height="5"/></clipPath>' + R.format('clip-path="url(#a)"'),
    "what is in a clip": '<clipPath id="a"><rect width="5" height="5" clip-path="url(#a)"/></clipPath>' + R.format('clip-path="url(#a)"'),
    "two clips": '<clipPath id="a" clip-path="url(#b)"><rect width="5" height="5"/></clipPath><clipPath id="b" clip-path="url(#a)"><rect width="5" height="5"/></clipPath>' + R.format('clip-path="url(#a)"'),
    "a use in a clip": '<clipPath id="a"><use xlink:href="#b"/></clipPath><rect id="b" width="5" height="5" clip-path="url(#a)"/>',
    "a mask": '<mask id="a" mask="url(#a)"><rect width="5" height="5"/></mask>' + R.format('mask="url(#a)"'), "what is in a mask": '<mask id="a"><rect width="5" height="5" mask="url(#a)"/></mask>' + R.format('mask="url(#a)"'),
    "two masks": '<mask id="a"><rect width="5" height="5" mask="url(#b)"/></mask><mask id="b"><rect width="5" height="5" mask="url(#a)"/></mask>' + R.format('mask="url(#a)"'),
    "a marker": '<marker id="a"><path d="M0 0H5" stroke="red" marker-start="url(#a)"/></marker><path d="M0 0H5" stroke="red" marker-start="url(#a)"/>',
    "a marker that takes it from outside": '<marker id="a"><path d="M0 0H5"/></marker><g marker-start="url(#a)"><path d="M0 0H5"/></g>',
    "a gradient": f'<linearGradient id="a" xlink:href="#a"/>{R.format("""fill="url(#a)" """)}', "two gradients": f'<linearGradient id="a" xlink:href="#b"/><linearGradient id="b" xlink:href="#a"/>{R.format("""fill="url(#a)" """)}',
    "a pattern": '<pattern id="a" width="5" height="5" patternUnits="userSpaceOnUse"><rect width="3" height="3" fill="url(#a)"/></pattern>' + R.format('fill="url(#a)"'),
    "a chain of patterns": '<pattern id="a" xlink:href="#b"/><pattern id="b" xlink:href="#a"/>' + R.format('fill="url(#a)"'),
    "a mask with a pattern with it": '<pattern id="p" width="5" height="5" patternUnits="userSpaceOnUse"><rect width="3" height="3" mask="url(#a)"/></pattern><mask id="a"><rect width="9" height="9" fill="url(#p)"/></mask>'
                                     + R.format('mask="url(#a)"'),
    "variables": '<g style="--a:var(--b);--b:var(--a)">' + R.format('fill="var(--a, red)"') + "</g>",
}
assets = compiled([svg(inside + '<rect id="last" x="50" y="50" width="7" height="7" fill="#123456"/>', 'viewBox="0 0 100 100" id="root"') for inside in AROUND.values()], both=True)
for name, a in zip(AROUND, assets):
    assert not isinstance(a, str), (name, a)
    assert KINDS[a.nodes[-1][0] & 15] == "Path" and int(a.slots[a.nodes[-1][3]][1]) & 0xFFFFFFFF == 0xFF123456 and len(a.nodes) <= 32 and a.expanded < 60, (name, len(a.nodes), a.expanded)

# --- What doubles
double = lambda levels, first, step, last: first + "".join(step(i) for i in range(1, levels)) + last(levels - 1)
pair = lambda what: lambda i: what.format(i=i, j=i - 1)
use = lambda i: f'<use xlink:href="#u{i}"/>'
nested = R.format("")
for _ in range(4):
    nested = "".join(f'<image width="9" height="9" xlink:href="{uri(svg(nested * 4))}"/>' for _ in range(2))
IMAGE = lambda level: f'<image id="i" width="9" height="9" xlink:href="{uri(svg(level))}"/>'
group = lambda n, inside: "<defs>" + "".join(f'<g id="u{i}">{inside if i == 0 else use(i - 1) * 2}</g>' for i in range(n)) + "</defs>"
BOMBS = {
    "30 levels of use": svg(group(30, R.format("")) + use(29)),
    "30 levels of use backwards": svg(use(29) + "".join(f'<g id="u{i}">{use(i - 1) * 2 if i else R.format("")}</g>' for i in range(29, -1, -1))),
    "symbols": svg("".join(f'<symbol id="u{i}">{use(i - 1) * 2 if i else R.format("")}</symbol>' for i in range(30)) + use(29)),
    "empty groups": svg(group(30, "") + use(29)),
    "clips": svg(double(30, '<clipPath id="u0"><rect width="9" height="9"/></clipPath>', pair('<clipPath id="u{i}"><rect width="9" height="9" clip-path="url(#u{j})"/><rect width="8" height="8" clip-path="url(#u{j})"/></clipPath>'),
                             lambda i: R.format(f'clip-path="url(#u{i})"'))),
    "masks": svg(double(30, '<mask id="u0"><rect width="9" height="9"/></mask>', pair('<mask id="u{i}"><rect width="9" height="9" mask="url(#u{j})"/><rect width="8" height="8" mask="url(#u{j})"/></mask>'),
                             lambda i: R.format(f'mask="url(#u{i})"'))),
    "markers": svg(double(30, '<marker id="u0"><rect width="9" height="9"/></marker>', pair('<marker id="u{i}"><path d="M0 0H9" marker-start="url(#u{j})" marker-end="url(#u{j})"/></marker>'),
                               lambda i: f'<path d="M0 0H9" marker-start="url(#u{i})"/>')),
    "patterns": svg(double(30, '<pattern id="u0" width="9" height="9" patternUnits="userSpaceOnUse"><rect width="5" height="9"/></pattern>',
                                pair('<pattern id="u{i}" width="9" height="9" patternUnits="userSpaceOnUse"><rect width="4" height="9" fill="url(#u{j})"/><rect x="4" width="4" height="9" fill="url(#u{j})"/></pattern>'),
                                lambda i: '<rect width="99" height="99" fill="url(#u{})"/>'.format(i))),
    "a drawing in a drawing, 4 deep": svg(group(14, nested) + use(13)),
    "use of a drawing with uses, 2 deep": svg(group(12, IMAGE(group(12, R.format("")) + use(11))) + use(11)),
    "use of a drawing with uses, 4 deep": svg(group(8, IMAGE(group(8, IMAGE(group(8, IMAGE(group(8, R.format("")) + use(7))) + use(7))) + use(7))) + use(7)),
    "a marker at 100000 corners": svg('<marker id="m"><rect width="5" height="5"/></marker><path marker-mid="url(#m)" d="M0 0' + "h1v1" * 50000 + '"/>'),
    "dashes": svg('<path d="M0 0H100000" stroke="red" stroke-dasharray="0.001"/>'),
    "round dashes": svg('<circle r="50000" stroke="red" stroke-width="2" stroke-linecap="round" stroke-dasharray="0 0.01"/>'),
    "a long path many times": svg(f'<defs><path id="u0" d="M0 0{"q1 1 2 0" * 20000}" stroke="red" stroke-width="3"/></defs>' + use(0) * 3000),
    "a gradient with 20000 stops many times": svg(f'<linearGradient id="g">{"".join(f"""<stop offset="{i / 20000}" stop-color="#{i:06x}"/>""" for i in range(20000))}</linearGradient><defs><rect id="u0" width="9" height="9" fill="url(#g)"/></defs>'
                                                  + use(0) * 5000),
    "a stroke with 20000 dashes many times": svg(f'<defs><path id="u0" d="M0 0H9" stroke="red" stroke-dasharray="{"1 " * 20000}"/></defs>' + use(0) * 5000),
    "a fixed stroke with 20000 dashes many times": svg(f'<defs><path id="u0" d="M0 0H9" stroke="red" vector-effect="non-scaling-stroke" stroke-dasharray="{"1 " * 20000}"/></defs>' + use(0) * 5000),
    "boxes of boxes": svg('<clipPath id="c" clipPathUnits="objectBoundingBox"><rect width="1" height="1"/></clipPath>' + '<g clip-path="url(#c)">' * 120 + f'<path d="M0 0{"h1v1" * 5000}"/>' * 100 + "</g>" * 120),
    "a clip of 20000 shapes many times": svg(f'<clipPath id="c">{R.format("") * 20000}</clipPath><defs><g id="u0">{R.format("""clip-path="url(#c)" """)}</g></defs>' + use(0) * 1000),
    "a marker of empty groups": svg(f'<marker id="m">{"<g/>" * 30000}</marker><path marker-mid="url(#m)" d="M0 0{"h1v1" * 50000}"/>'),
    "a pattern of clipped squares": svg(f'<pattern id="p" width="0.1" height="0.1" patternUnits="userSpaceOnUse"><g opacity="0.5">{R.format("") * 50}</g></pattern>' + '<rect width="100" height="100" fill="url(#p) red"/>' * 50),
    "arcs of many pieces": svg(f'<path d="M0 0{"a9 9 0 1 1 1 0" * 200000}" stroke="red"/>'),
    "a chain of 5000 gradients": svg('<linearGradient id="u0"/>' + "".join(f'<linearGradient id="u{i}" xlink:href="#u{i - 1}"/>' for i in range(1, 5000)) + R.format('fill="url(#u4999)"') * 5000),
    "switches in switches": svg(f'<defs><switch id="u0">{"<rect requiredExtensions='x'/>" * 20000}</switch></defs>' + use(0) * 5000),
    "titles many times": svg(f'<defs><g id="u0">{"<title/>" * 100000}</g></defs>' + use(0) * 60000),
    "what is hidden many times": svg(f'<defs><g id="u0">{"<g display='none'/>" * 100000}</g></defs>' + use(0) * 60000),
    "a long text many times": svg(f'<defs><text id="u0">{"x" * 60000}</text></defs>' + use(0) * 3000),
}


def tried(job: tuple[str, str]) -> tuple:
    begin = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    [(code, _, expanded, memory, _)] = program.batch([], [(0, 2, job[1].encode())])
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return job[0], ERRORS[code], expanded, memory, used.ru_utime - begin, used.ru_maxrss


rows = spread(tried, list(BOMBS.items()), jobs=4)
for name, error, expanded, memory, seconds, resident in rows:
    print(f"{name}: {len(BOMBS[name])} bytes, {error} after {expanded} elements, {memory >> 10} KiB and {seconds:.2f} s")
    # Tiles that nobody could tell apart are left out, and all the rest of a drawing is there
    assert error == ("None" if name == "a pattern of clipped squares" else "BudgetExceeded"), name
    assert expanded <= 65536 and memory <= (64 << 20) + 65536 and seconds < 4 and resident < 700 << 10, (name, expanded, memory, seconds, resident)
print(f"WP-19 PASS: {len(AROUND)} kinds of references that come back to themselves leave out no more than one element, and {len(BOMBS)} bombs end after no more than {max(r[2] for r in rows)} elements, "
      f"{max(r[3] for r in rows) >> 20} MiB in lists, {max(r[5] for r in rows) >> 10} MiB of the system and {max(r[4] for r in rows):.2f} s")
