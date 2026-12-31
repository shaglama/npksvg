# npksvg

[![CI](https://github.com/shaglama/npksvg/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/shaglama/npksvg/actions/workflows/ci.yml)

Turns SVG and SVGZ files into a compact row of words: filled outlines, paints, clips and layers in fixed point, which a renderer draws at any size and in the colours of
any theme without looking at the file again. It is the SVG compiler of the [npkgui](https://github.com/shaglama/npkgui) stack, written in
[Nitpick](https://github.com/alternative-intelligence-cp/nitpick) without libc, C libraries or floating point. It draws no pixels itself.

Files are untrusted input: every access is checked, a damaged file never ends the program, work and memory have limits, nothing is loaded from elsewhere, and scripts are
never run. The same file gives the same bytes on every machine.

## What it does

| | |
| :--- | :--- |
| **Shapes** | Paths with all commands and arcs, and all basic shapes. Strokes become outlines ahead of time, with every cap, join and dash, `pathLength` and markers |
| **Paints** | Plain colours, linear and radial gradients with `spreadMethod`, focal points and `fr`, patterns, `context-fill` and `context-stroke`, mixing in linear light |
| **Compositing** | Opacity, clip paths, masks by luminance or alpha, `mix-blend-mode`, `isolation` |
| **Style** | Attributes, `style`, and style sheets with type, class, id and attribute selectors, descendants and children; `!important`, `inherit`, all colour names, `rgb()`, `hsl()` |
| **Themes** | `currentColor` and `var(--any-name, fallback)` stay open: the program that shows the drawing says what they are, and changing them costs less than a microsecond for an icon |
| **Structure** | `use`, `symbol`, nested `svg`, `switch`, `viewBox` with all alignments, transforms as attributes and properties, all units of SVG 1.1 |
| **Pictures and text** | PNG, JPEG, WebP, GIF and SVG in `data:` URIs. Other files, and the outlines of text, come from the caller through a trait; [npktext-shape](https://github.com/shaglama/npktext-shape) makes such outlines |
| **Packs** | Many drawings in one file or one constant of a program, found by name and opened in microseconds |
| **Pointing** | Which element is under a point, by the exact outline and through all clips |

Not drawn: filters (the element is there without them), `textPath`, vertical text, HTML in `foreignObject`, animations (the drawing is as it begins), and variables that the
document defines itself. A feature word in the result says when a file has any of these. Files with entities are refused. Section 3.12 of the
[blueprint](research/NPKSVG-MASTER-BLUEPRINT.md) has the full list.

## Use

Import the one public file by relative path from a sibling checkout. This compiles a drawing whose colours come from the theme of the program, and goes through what a
renderer has to do for it:

```nitpick
use "../../npksvg/src/api/npksvg_api.npk".*;

struct:Theme = { int64:accent; };

impl:Theme:SvgThemeSource = {
    // What var(--accent) is, as 0xAARRGGBB. Every other variable gets its fallback.
    func:colour_of = int64(Theme->:self, fixed uint8[]:name) never fails { pass (is (name.len == 8i64) : self.accent : -1i64); };
};

// Draws a file into a square. How many outlines that were, or -1 for a file that can't be read.
func:draw = int64(fixed uint8[]:file, int64:pixels, Theme->:theme) never fails {
    SvgCompileOptions:options = raw svg_options();
    NoHooks:hooks = raw no_hooks();                                                         // no text, and no other files
    CompiledSvg:r = raw compile_svg_bytes(file, @options, @hooks);
    if (r.status.code != SvgError.None) { pass -1i64; }                                     // r.status.at is the byte where it went wrong
    fixed uint32[]:asset = r.words[0i64...r.words.count];                                   // keep these words: the rest can be done again and again

    ThemeSlotPalette:palette = raw bind_svg_theme(asset, theme, 4279312947u32);             // currentColor is 0xFF112233
    SvgRows:rows = raw svg_rows();                                                          // can be used again, too
    SvgViewport:place = SvgViewport{ x: 0i64, y: 0i64, w: 64i64 * pixels, h: 64i64 * pixels, scale_120: 120i64 };       // in 1/64 of a pixel
    SvgEmitted:e = raw emit_svg(asset, place, palette, SVG_ALL_CAPS, @rows);
    int64:outlines = 0i64;
    int64:i = 0i64;
    while (i < e.records) decreases (e.records - i) {
        SvgRecord:q = rows.records[i];
        pick (q.kind) {
            (SvgRecordKind.Begin) { },          // q.scale_x, q.shift_x, ...: how the coordinates of the asset become pixels
            (SvgRecordKind.Path) {              // fill the outline asset section Outlines [q.from, q.count] with q.color
                if (q.color != 0u32) { outlines = outlines + 1i64; }
            },
            (*) { }                             // clips, layers, masks and pictures
        }
        i = i + 1i64;
    }
    pass outlines;
};
```

| | |
| :--- | :--- |
| Compile | `compile_svg_bytes`, `svg_options`, `SvgHooks` for text and other files, `NoHooks` |
| Emit | `bind_svg_theme`, `emit_svg`, or `svg_emit_sizes` and `emit_compiled_svg_to_scene`, which allocates nothing; `fit_viewport`, `svg_circle_of` |
| Read | `svg_info`, `svg_node`, `svg_gradient`, `svg_stop`, `svg_slot`, `svg_image`, `word_at`, `section_from` |
| Packs | `svg_pack_builder`, `pack_add`, `write_svg_pack`, `open_svg_pack`, `pack_find`, `pack_get`, `pack_name`, `validate_svg_asset` |
| Pointing | `hit_test_svg`, `point_in_asset` |

What to know before relying on it:

- **An outline is a row of words**: `CMD_MOVE x y`, `CMD_LINE x y`, `CMD_QUAD hx hy x y` and `CMD_CLOSE`, in whole numbers. A path is always closed, and none leaves 31 bits.
- **It is exact to 1/16 of a pixel up to a size**, which is `max_render_extent_px`: 4,096 pixels unless you say otherwise. A smaller one makes smaller assets.
- **Outlines don't change with size or theme.** What a renderer has made of one can be kept under the key of the asset and the number of the path. Only strokes with
  `vector-effect: non-scaling-stroke` are made again for each size, into rows of the caller.
- **The renderer has to know** gradients, clips, layers with 17 blend modes, and masks. Where it can't do something, `SvgSinkCaps` says so, and the records are the nearest that it can.
- **An asset or a pack from outside has to pass `validate_svg_asset`**, which `pack_get` does. After that nothing that reads it can fail.

### npksvgc

`tools/npksvgc_cli.npk` puts icons into a pack ahead of time, and with `--emit-npk` into a Nitpick module, so that a program has its icons without any file:

```sh
npksvgc icons/*.svg -o icons.npksvgb --emit-npk icons.npk --mod icons
```

## How it is tested

[resvg](https://github.com/linebender/resvg) 0.51 is the reference for what is drawn. A small renderer in the tests draws the compiled assets, and both pictures are compared pixel by pixel, in colour:

| | |
| :--- | :--- |
| resvg's own tests, without filters and text | 943 of 959 drawings are the same. For the other 16, [the test](tests/wp27_corpus.py) lists why: SVG 2 says otherwise, or nothing |
| Icons of Lucide, Tabler, Codicons and Material Design | 1,000, no pixel off by more than 32 of 255; one is different, because resvg leaves a hole in a dot |
| Diagrams of Matplotlib, Graphviz, Vega, Mermaid, draw.io, Inkscape and Illustrator | 25 |
| XML | 52,000 documents, half of them with errors, are read or refused as by expat |
| Style sheets | 87,000 elements of random documents match the rules that they should |
| Numbers | Two million products, quotients, roots, sines and decimals next to exact ones |
| Spoiled drawings | 50,000 in each run, and more than four million in all: no trap, and every asset that comes out is good |
| Small files that would become very large | 28 kinds, each refused within 64 MiB and a second |
| Packs | 12,000 spoiled assets are refused or can be used |
| Proofs | NIKOS, on 18 harnesses that give any numbers, texts and words to the parsers, the geometry, the arithmetic, and all that reads assets and packs: no fault of memory and no undefined operation |

On one core of a Xeon Gold 6146 from 2017, an icon is compiled in 0.2 ms and a diagram in 1.6 ms, the largest, a file of 120 KB, in 30 ms. A pack of 1,000 icons opens in 8 µs, and 4 µs later one of
them is checked and ready to be drawn; in another theme or size that takes 0.4 µs.

```sh
python3 tests/assets.py                 # fetches icons and resvg's tests into ~/.cache/npksvg
python3 tests/suite.py --references     # installs resvg there
scripts/ci.sh                           # every gate
```

It needs Linux on x86-64, LLVM 20.1.8, Python 3.14, `npkc`, and [npkcompress](https://github.com/shaglama/npkcompress) and [npkimg](https://github.com/shaglama/npkimg) checked out next to this
repository. The proofs need NIKOS; without it `NPKSVG_ALLOW_NO_NIKOS=1` leaves them out.

| | |
| :--- | :--- |
| `src/api` | The file to import |
| `src/xml`, `src/style`, `src/geom` | Text to elements, elements to styles, and everything about curves, strokes and numbers |
| `src/lower` | The compiler, the emitter, packs and hit tests |
| `tools` | npksvgc |
| [Blueprint](research/NPKSVG-MASTER-BLUEPRINT.md) | The design, the interfaces that others rely on, the work packages and their acceptance tests |

## License

Apache-2.0. See [LICENSE](LICENSE). The drawings in `tests/corpus` are made for this repository; those that the tests fetch keep the licences of their projects.
