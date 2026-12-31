Model: Neon
Date: 2026-12-27
Project: `npksvg` (Zero-C, Bomb-Immune Deterministic SVG 2 / `.svgz` Parser, Stroke Expander & Theme-Reactive Vector Compiler in Nitpick)
Target Repository: `https://github.com/shaglama/npksvg` (initial commit `2afffbbc6902ec1535f2c98189442e1ec017eff2`, `Apache-2.0`)
Wave: Nitpick GUI Ecosystem Wave `F1` (Vector Icons, Technical Diagrams & Theme-Parameterized UI Assets)
Companion Repositories: `npkcompress` (`e934f11`), `npkimg` (`91ed846`), `npktext-shape` (`c7bd6c3`), `npkrender-scene` (`c3dab1e`), `npkgui` (`80aed38`)
Mandate: `safety > correctness > performance > all else` (`100% --extra-picky=no-wildx`, zero `libxml2`/`librsvg` C FFI, zero-DTD/zero-XXE/zero-`<use>`-bomb XML engine, deterministic fixed-point geometry with no float type, `currentColor`/`var(--*)` recoloring without re-parsing or re-expanding geometry, renderer-neutral path records (the Slug and sparse-strip encoders belong to the renderers), Z3/`npkprove` + NIKOS `SAFE`)

# `npksvg` Master Architecture & Parallel Implementation Blueprint

## 1. Executive Mandate & Architectural Design

**`shaglama/npksvg`** (`NPKSVG -- SVG Library in Nitpick`, initial commit `2afffbbc6902ec1535f2c98189442e1ec017eff2`, `Apache-2.0`) is Nitpick's **100% pure, zero-C, zero-I/O, deterministic SVG 2 and `.svgz` vector asset compiler**.

Following the proven two-stage separation pioneered by **`usvg` / `resvg` (`0.51`, Dec 2026)** ([linebender/resvg](https://github.com/linebender/resvg)), **Linebender `vello_svg` (`0.12`, Dec 2026)** ([linebender/vello_svg](https://github.com/linebender/vello_svg)), and **ThorVG `1.1` (Jul 2026)** ([ThorVG v1.1](https://www.thorvg.org/post/thorvg-v1-1-rising-the-standard)), `npksvg` does **not** rasterize pixels itself and does **not** expose a mutable general-purpose XML DOM. Instead, `npksvg` compiles untrusted `.svg` or `.svgz` bytes once into an immutable, pointer-free, pre-normalized asset, one row of 32-bit words (`CompiledSvgAsset` in the plans of the stack), containing:

1. **Closed Filled Vector Contours (`SvgContourCmd[]`, fixed point)**: Every `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`, `<path>` (including W3C Appendix B.2.4 elliptical arcs `A/a`), and every stroked contour (expanded ahead of time with `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins, and `stroke-dasharray` dashing) lowers into closed outlines of `MoveTo`, `LineTo`, `QuadTo` and `Close` in one asset coordinate space (section 3 item 5). `npksvg` stops there. It does not build Slug curve-and-band blobs or sparse strips: those encoders belong to `npkrender-scene` and `npkrender-fb`, which are built after `npksvg` and cache their own artifact per path. What `npksvg` hands over is the record stream of `PORT-SVG-10`, in which a path record refers to its contour commands by offset, so that:
   - a renderer can key its cached path artifact on `(asset key, path index)` and reuse it for every theme, and at every scale its own encoding allows, and
   - the replay layer in `npkgui` (`WP-F1I-06`) is the one place that maps asset coordinates to `npkrender-scene` `PathSegQ6`.
2. **Parameterized Theme Color Slots (`SvgPaintSlot`)**: Every paint, gradient stop and `color` value that is `currentColor` or `var(--name, fallback)` compiles into an entry of the asset's slot table instead of a color.
   - `SvgPaintSlot { kind, rgba, var_index, fallback }`, with `kind` one of `Literal` (`0`, uses `rgba`), `CurrentColor` (`1`), `ThemeVar` (`2`) or `None` (`3`, paints nothing). The first three numbers are the ones the `npkgui` Wave `F1` seed uses. `var_index` points into the asset's table of interned variable names, at most `64` per asset. `fallback` is the index of an earlier slot, used when the host leaves the variable unbound; because it always points to a lower index a chain cannot loop, and a chain longer than `8` is refused at compile time.
   - Any custom property name is accepted, not only `--npk-fg` and `--npk-accent`. The host binds names to colors once per theme with `bind_svg_theme` (`PORT-SVG-10`), which fills a `ThemeSlotPalette`: `current_color`, plus one color and one bound bit per variable index. A pack built by `npksvgc` shares one name table, so a thousand icons bind once.
   - `currentColor` is a slot only where it would inherit from outside the document. A `color` property set inside the document resolves at compile time, to a literal or to another slot.
   - A variable with no binding and no fallback behaves as CSS says for a value that is invalid at computed-value time: the property takes its inherited value, or its initial value if it does not inherit. The compiler stores that value as the fallback slot.
   - A custom property declared inside the document (`--x: red`) is not evaluated: `var(--x)` always asks the host, so such a document gets its fallbacks, and the asset's feature word says so (section 3 item 12).
   - Changing the theme parses no XML, expands no stroke and allocates nothing: the host rebinds the palette and calls `emit_compiled_svg_to_scene` again, which writes one record per draw node. The path records carry the same contour offsets as before, so renderer path caches stay valid. This is what the earlier wording `O(1)` stood for; the cost is linear in the draw nodes of the icons that are redrawn and does not depend on the size of their source or of their geometry.

---

## 2. Hardened Security Model: Seven Real XML/SVG CVEs Neutralized by Design

SVG parsers historically represent one of the highest-CVE attack surfaces in desktop and browser stacks because linking `libxml2` or allowing unbounded `<use>` graphs turns tiny 1 KB icons into multi-gigabyte bombs or arbitrary file readers:

| CVE / Incident | Affected Engine | Root Cause & Attack Payload | How `npksvg` Eliminates It by Construction |
| :--- | :--- | :--- | :--- |
| **`CVE-2026-96889`** *(RUSTSEC-2026-0305, unverified id)* & **`CVE-2026-114111`** | `librsvg` / `sharp` (`libxml2`) | Heap Use-After-Free (`CWE-416`) when nested `<xi:include>` elements redeclare duplicate XML entities ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-96889/)). | Zero C `libxml2`; `<!ENTITY>` and `<xi:include>` are unconditionally rejected at token level (`ForbiddenXml`). |
| **`CVE-2026-92987`** *(CVSS 8.7)* | `roxmltree <= 0.21.1` | Quadratic $O(N^2)$ attribute/namespace duplicate scan with no per-element attribute cap ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-92987)). | `npksvg` enforces `max_attrs_per_elem <= 128` (`check_svg_security_budget`, proven `SAFE` in Section 7!) and compares the element's at most `128` `(namespace, local name)` pairs with each other: the work for one attribute is bounded by a constant, whatever the file. |
| **`CVE-2026-29074`** & **`CVE-2013-1664`** | `svgo` / XML DTD parsers | 811-byte SVG recursive `<!DOCTYPE [ <!ENTITY ...> ]>` Billion Laughs OOM crash ([GHSA-xpqw-6gx7-v673](https://github.com/advisories/GHSA-xpqw-6gx7-v673), unverified id). | `npksvg` allows **only** the 5 built-in XML entities (`&lt;`, `&gt;`, `&amp;`, `&apos;`, `&quot;`) and validated Unicode scalar references (`&#...;` / `&#x...;`). A `<!DOCTYPE>` without an internal subset is skipped and its external DTD is never fetched; one with an internal subset is rejected (`ForbiddenXml`). |
| **`CVE-2026-45729`** | ThorVG `< 1.0.5` | Null-pointer dereference (`CWE-476`) on 6-byte truncated/malformed SVG input ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-45729/)). | Zero nullable raw pointers (`--extra-picky=no-wildx` arena indices + typed `Result` errors on truncated inputs). |
| **`CVE-2023-38633`** | `librsvg` | URL parser disagreement (`canonicalize` vs `Gio`) allowing `/etc/passwd` local file exfiltration ([Canva Engineering](https://www.canva.dev/blog/engineering/when-url-parsers-disagree-cve-2023-38633/)). | **Strict Sans-I/O Isolation**: `npksvg` performs **zero filesystem or network I/O**! External `href="file://..."` / `http://...` references are rejected unless resolved explicitly by `resolve_href` of the caller's hooks. |
| **ThorVG `#4244` & `vectorcraft#3564` *(unverified id)* (`<use>` DAG Bombs & Cycles)** | Pure-SVG `<use>` / `<image>` expanders | 30 levels of doubled `<use href="#gN"/>` ask for $2^{30}$ nodes without any `<!ENTITY>`; a cyclic `<use>` looped forever in ThorVG; and where caps are counted per document, `<use>` copies of base64 `data:image/svg+xml` `<image>` tags nested two deep multiply past every one of them (the class the unverified report describes; `WP-SVG-19` writes its own reproducer). | **Single Global `SvgBudget`** shared across `<use>`, `<symbol>`, `<marker>`, `<clipPath>`, `<mask>` and nested `data:` `<image>` sub-documents: `max_use_depth <= 32`, cycle rejection on the stack of ids being expanded, and `max_expanded_nodes <= 65,536` / `max_contour_cmds <= 1,048,576`! |
| **`.svgz` Gzip Bomb & `stroke-dasharray="0 0"` Hang** | SVGZ loaders & dashers | 10 KB `.svgz` inflating to 4 GB; zero-sum `dasharray="0 0"` causing `offset % 0` or infinite `0`-advance loop. | `npkcompress::gzip_decompress` gated by `max_input_bytes <= 16 MiB` of output and `max_ratio <= 100:1` (tested once `64 KiB` has been produced, the rule `npkcompress` uses); `normalize_dash_offset` returns `-1` (`none`) whenever `sum <= 0`! |

Of the identifiers above, `CVE-2026-96889`, `CVE-2026-114111`, `CVE-2026-92987`, `CVE-2026-29074`, `CVE-2026-45729` and `thorvg/thorvg#4244` were checked against their public records on 2026-12-27 and say what the table says; `CVE-2023-38633` and `CVE-2013-1664` are long published. `RUSTSEC-2026-0305`, `GHSA-xpqw-6gx7-v673` and `vectorcraft#3564` could not be confirmed and are marked. No requirement rests on an identifier: each gate of section 6 names the class of fault and the input the team writes to reproduce it.

`SvgBudget` is one object, created per `compile_svg_bytes` call and passed to every stage, including the compile of a nested `data:image/svg+xml` document. Exceeding a limit ends the compile with `BudgetExceeded` and the byte offset reached; nothing partial is returned.

| Limit | Default | What is charged |
| :--- | :--- | :--- |
| `max_input_bytes` | `16 MiB` | The UTF-8 text, after gunzip. |
| `max_xml_depth` | `128` | Open elements. |
| `max_attrs_per_elem` | `128` | Attributes of one element. |
| `max_xml_nodes` | `262,144` | Elements and text nodes kept in the arena. |
| `max_use_depth` | `32` | Nested references of every kind: `use`, `clip-path`, `mask`, `marker`, gradient `href`, nested SVG image. |
| `max_expanded_nodes` | `65,536` | Nodes of the resolved tree, counted after `use` and `symbol` instantiation, and the nodes of a clip, mask, marker or pattern tile again each time that it is shown. |
| `max_contour_cmds` | `1,048,576` | Contour commands of the asset, including arc pieces, dash pieces, joins, caps and glyph outlines. |
| `max_style_ops` | `16,777,216` | One per (element, compound selector) test of the cascade, one per element that `use` or `switch` looks at, and one per 16 bytes of an attribute that a selector looks into. A stylesheet may hold at most `4,096` rules. |
| `max_layer_depth` | `32` | Nested layers (group opacity, masks, general clips). |
| `max_image_pixels` | `16,777,216` | Sum of `width x height` of embedded raster images, as `npkimg::probe_image` reports them, before any decode. |
| `max_arena_bytes` | `64 MiB` | What the lists of the compile hold. Every list whose length the file decides stops growing there, and `SvgCompileStats.arena_bytes` says how much it was. |

Every reference, whatever its kind, goes through one resolver that keeps the stack of ids being expanded (at most `max_use_depth` entries). A reference to an id on that stack is a cycle, and the referencing element is not rendered, which is what SVG prescribes for an invalid reference. Ids are looked up in a table sorted by id, not in a hash map, so no input can choose colliding keys. Work that the input size does not bound is bounded by a counter: the cascade by `max_style_ops`, instantiation by `max_expanded_nodes`, dashing and stroking by `max_contour_cmds`. An error in a drawing inside of a drawing leaves out that picture, and nothing of it behind.

---

## 3. Exact W3C SVG 2 Mathematical & Normalization Specifications

1. **Compact Path Data State Machine (SVG 2 §9.3 & §9.5)**:
   - Supports all 20 command letters (`M/m, L/l, H/h, V/v, C/c, S/s, Q/q, T/t, A/a, Z/z`), implicit `L`/`l` continuation after `M`/`m`, sign/second-dot token splitting (`"10-20.5.3"` -> `10.0, -20.5, 0.3`), and separator-free single-char `'0'`/`'1'` arc boolean flags (`"a25,25-30 0150,-25"` -> `rx=25, ry=25, rot=-30, large_arc=0, sweep=1, dx=50, dy=-25`!).
   - A command letter followed by more than one argument group repeats: every command repeats itself, except that further pairs after `M`/`m` are `L`/`l`. `Z`/`z` takes no arguments, and a number directly after it is an error. Path data must start with `M` or `m`, and a leading `m` is absolute.
   - A number is an optional sign, then digits with an optional fraction or a fraction alone (`5`, `5.`, `.5`, `5.5`), then an optional exponent (`1e-3`, `2E+2`). An `e` that no digit or signed digit follows is an error. A flag is exactly one character, `0` or `1`. Separators are white space and at most one comma between two arguments.
   - `S`/`T` reflect the previous control point only when the previous command was `C`/`S` (respectively `Q`/`T`); otherwise the control point is the current point. After `Z` the current point is the start of the subpath, and a drawing command that follows `Z` without an `M` starts a new subpath there.
   - Error rule (SVG 2 §9.5.4): on the first error the path is everything before the command that contains the error, and the element is still rendered. An empty `d` or `d="none"` renders nothing. `polyline` and `polygon` with an odd number of coordinates drop the last one; a basic shape with a zero or negative size renders nothing.
2. **Elliptical Arc (`A rx ry phi fA fS x2 y2`) -> Cubic/Quadratic Bézier Lowering (W3C Appendix B.2.4 & B.2.5)**:
   - Degeneracy rules first: `(x1, y1) == (x2, y2)` -> no-op; `rx == 0 || ry == 0` -> straight `LineTo(x2, y2)`.
   - Take `rx = |rx|, ry = |ry|`, rotate half-chord `(x1 - x2)/2, (y1 - y2)/2` by `-phi` into `(x1', y1')`, compute $\Lambda = \frac{x_1'^2}{r_x^2} + \frac{y_1'^2}{r_y^2}$, and if $\Lambda > 1$, scale $(r_x, r_y) \leftarrow \sqrt{\Lambda}(r_x, r_y)$ so center radicand $\ge 0$ identically!
   - Solve center `(cx, cy)` and angular span $(\theta_1, \Delta\theta)$, split into $n = \lceil |\Delta\theta| / (\pi/4) \rceil \in [1, 8]$ sub-arcs of angle $\delta = \Delta\theta / n$, and emit cubic segments using $k = \frac{4}{3}\tan(\delta / 4)$. A cubic that spans at most 45 degrees leaves the ellipse by at most $4.3 \cdot 10^{-6}$ of the larger radius. If that is more than half the local tolerance of item 5 (an arc much larger than the view box), every piece is halved, which divides the error by `64`, until it is not. How exact it has to be is known only when an element is drawn, so a parsed path keeps its arcs. The split at 90 degrees this section used to prescribe is off by $2.7 \cdot 10^{-4}$ of the radius, `0.28 px` on a circle of radius `1,024 px`, with no bound stated. The cubics are reduced to quadratics with all other cubics (item 5).
   - All of it is integer arithmetic from `PORT-SVG-14`: `sin` and `cos` of $\phi$ and of the piece angles and `atan2` for $\theta_1$ and $\Delta\theta$ by CORDIC on `int64` (`60` fractional bits inside, `40` iterations, results with `30` fractional bits and an error below $2^{-29}$; angles are parts of a turn, so that right angles are exact), square roots by integer Newton iteration, products in `int128`.
3. **Deterministic Closed-Contour Stroke Expansion (fixed point)**:
   - Applies dashing first in local user space (resetting phase per subpath, duplicating odd-length `dasharray` lists per SVG 2 §13.5.6, bypassing when `normalize_dash_offset == -1`), then builds the two offset borders at $\pm w/2$, joins (`bevel`, `round` arc, `miter` falling back to `bevel` when $1 / \sin(\theta/2) > \text{miterlimit}$ clamped to `[1, 64]`, and `miter-clip`), and caps (`butt`, `square`, `round`). A `miterlimit` below `1` is invalid and the default `4` applies; the upper clamp at `64` is a stated deviation, since SVG sets no upper limit. `stroke-linejoin: arcs` falls back to `miter`, as SVG 2 allows.
   - Method. `kurbo`'s offset fitting is written for `f64` and does not carry over to a library without floats. The expander follows the structure of FreeType's `ftstroke.c`, which has always been all-integer: each curve is subdivided until its turning angle is at most 30 degrees and the estimate below holds; the end points of a piece move along their unit normals and its control point moves to the intersection of the two offset tangents; round joins and caps are arcs built as in item 2; the left and right borders are emitted as closed contours that the renderer fills `NonZero`. Where the outline overlaps itself at a tight curve the `NonZero` rule covers it; nothing is removed geometrically. One case would leave a hole in what is covered: a closed shape that turns one way only and is no wider or no higher than the line, like a dot of radius `0.5` with a stroke of `2`. Its inner border is turned inside out, and is left out; resvg and Skia leave the hole.
   - Error. For a piece with turning angle $\theta$ the offset border leaves the true parallel curve by about $\frac{w}{2} \cdot \frac{(\theta/2)^4}{8}$; the expander doesn't rely on that estimate: it measures each piece at a quarter and at three quarters of its parameter, on both borders, across the direction of the curve there, and halves it until both are within the tolerance. (Measured in the middle alone, a piece before a cusp was off by thirty times as much.)
   - Arc length for dashing is 5-point Gauss-Legendre applied to the same 30-degree pieces, and a dash boundary inside a piece is found by bisection on the parameter. `pathLength` rescales the dash array and the offset. A closed shape that begins in a dash and ends in one has no caps there, as in Skia and the browsers that use it: the last dash goes on into the first. Every dash piece is charged to `max_contour_cmds`, on a curve as often as its degree, which is what stops a `0.001`-unit dash on a long path. A curve that is as good as straight is stroked as a line, as in Skia, so that a cusp at its end gets the caps and corners of one. The dasher works with the `24` fractional bits of local space; `normalize_dash_offset` states its rule (a zero or negative sum means no dashing, offsets wrap into `[0, sum)`) on `Q26.6` values and stays the tested contract of that rule.
   - The stroke is expanded in the element's user space and the outline is then mapped by the CTM, so a skewed or non-uniformly scaled stroke is correct. `vector-effect="non-scaling-stroke"` is the exception: its width is in viewport pixels, so it cannot be expanded at compile time. The asset stores the centre line and the stroke style, and `emit_compiled_svg_to_scene` expands it for the scale of that call into the caller's scratch buffer (`ScratchFull` when the buffer is too small). Such a path record is marked scale-dependent, so a renderer does not reuse its artifact at another scale.
4. **`viewBox`, Gradients, `<clipPath>`, Group Opacity & `<mask>`**:
   - The view-box matrix is an exact `none` or `xMin|xMid|xMax` $\times$ `YMin|YMid|YMax` $\times$ `meet|slice` map in the `36` fractional bits of `Affine`. A `viewBox` that needs an entry beyond $2^{26}$ draws nothing, and so does one with a zero or negative width or height, or whose shorter side is nothing next to the longer one. The same function places nested `<svg>`, `<symbol>` and `<marker>` viewports; each clips to its viewport unless `overflow` is `visible`.
   - `<linearGradient>` and `<radialGradient>`: `gradientUnits` (`objectBoundingBox` composes `[bb_w, 0, 0, bb_h, bb_x, bb_y] * gradientTransform`; a box with zero width or height makes the paint invalid, so its fallback color or `none` applies), `spreadMethod` (`pad`, `reflect`, `repeat`), stops with `stop-color` (which may be a paint slot) and `stop-opacity`, offsets clamped to `[0, 1]` and then made monotonic (`stop[i] = max(stop[i], stop[i-1])`), and single-inheritance `href="#gradBase"` chains with cycle detection that inherit attributes and, when the referencing gradient has none, stops. No stops paints nothing; one stop, coincident end points or `r = 0` paint the last stop's color.
   - A linear gradient under any affine transform is still a linear gradient, so `SvgGradientDef` stores its two end points already in asset space, the second one corrected so that the color lines keep their direction under skew. A radial gradient under a non-uniform transform is an ellipse, so `SvgGradientDef` stores `cx, cy, r, fx, fy` in gradient space together with the gradient-to-asset affine. A focal point outside the circle stays there, as SVG 2 and HTML canvas have it: the colours form a cone. `fr` is the radius of the first circle. Stops are sRGB and not premultiplied, which is how SVG interpolates them; for `color-interpolation: linearRGB` each step gets `15` stops more, where the mixture in linear light is worked out. The caller maps `SvgGradientDef` to `npkrender-scene::PaintSpec`.
   - `clip-path` lowers to the cheapest form that is exact. A rectangle that stays axis-aligned becomes a clip-rectangle record. Children that all use `clip-rule: nonzero` and whose boxes don't overlap are concatenated into one path filled `NonZero`. (Where two outlines that go round in different directions overlap, their windings cancel, so that this isn't their union.) A single child keeps its own rule. Anything else (several children with mixed rules or that overlap, a `clip-path` on the `<clipPath>` or on one of its children) becomes an alpha mask. `clipPathUnits="objectBoundingBox"` uses the bounding-box matrix above. Strokes of clip children are ignored, as SVG requires.
   - `opacity` on an element that paints exactly one thing (one fill or one stroke, no children) multiplies that paint's alpha. Everything else gets an isolated layer with that opacity, so overlapping children are not blended twice. `fill-opacity` and `stroke-opacity` always multiply the paint.
   - `<mask>` converts RGB+A mask layers to alpha: unpremultiply, take the RGB values in the mask's `color-interpolation` space (sRGB-encoded as they are by default, linearised only for `linearRGB`), then multiply the mask alpha by the Rec. 709-weighted luminance $L = (13933 \cdot R + 46871 \cdot G + 4732 \cdot B) \gg 16$ (`0.2126, 0.7152, 0.0722` in `Q16.16`!). `npksvg` rasterizes nothing, so this formula is a contract for whoever composites: the record stream carries a mask marked `Luminance` or `Alpha` (`mask-type`), and for `linearRGB` a bit that says so, and the renderer multiplies the content layer by it. The weights are linear, so the luminance of the premultiplied channels already equals luminance times alpha, and the default sRGB case needs no unpremultiply. `maskUnits`, `maskContentUnits` and the mask's `x, y, width, height` (default `-10%, -10%, 120%, 120%` of the bounding box) become a clip rectangle on the mask.
   - A `pattern` becomes a clip with the shape and the tiles behind it. When a tile has only outlines with plain colours, those of all tiles are put together into one outline for each paint, cut at the borders of the tiles, so that nothing shines through where tiles meet. Other tiles are drawn one after another. More tiles than a quarter of the budget that is left pays for are not drawn: the fallback colour stands in, and a feature bit says so.
   - `mix-blend-mode` (all `16` modes and `plus-lighter`) and `isolation` become layers with a blend mode. An element with a clip and a blend mode is a layer inside of the clip: a clip is no group for whoever replays the records, so the layer sees what is behind the clip too. A clipped group with something blended inside, and a picture that is a drawing with something blended, get a layer of their own, because CSS sets them apart.
   - The box of a group is the union of the boxes of its children in its own units, as in browsers.
5. **Fixed-Point Coordinate Model**:
   - No `flt32` or `flt64` appears under `src/`. Numbers go from decimal text to fixed point by integer arithmetic: up to `18` significant digits are kept in an `int64` mantissa with a decimal exponent (clamped to `+-9999` while parsing), and the result is `round(m * 10^e * 2^24)` computed in `int128`. With `18` digits or fewer this is the correctly rounded value.
   - Local space. An element's own coordinates and lengths are `int64` with `24` fractional bits (the first plan said `16`, which is a pixel and a half in a drawing whose elements are scaled by `100,000`). Magnitudes up to $2^{31}$ user units are accepted, which covers drawings that use coordinates in the tens of thousands (traced bitmaps) as well as sub-unit icon grids. A larger number is an error in its attribute: for path data the error rule of item 1 applies, any other attribute is ignored.
   - Compile-time transforms are `Affine`: the linear part is four `int64` with `36` fractional bits, the shift two lengths with `24`. They are composed and applied through `int128` products that are rounded once. `Q16.16` is too coarse here: `scale(0.01)` is off by `5.5e-4`, half a pixel across a `1,000 px` drawing. `rotate`, `skewX` and `skewY` take `sin`, `cos` and `tan` from `PORT-SVG-14`. A matrix with a zero determinant, or with an entry beyond $2^{26}$ (for a shift, $2^{31}$), disables rendering of its element, as SVG prescribes for a non-invertible transform.
   - Asset space. Every transform (`transform` attributes, nested viewports, `use` offsets) is applied at compile time. The asset stores `int32` coordinates relative to the minimum corner of the root view box, scaled by a power of two `2^shift` (signed, in the header) chosen so that the larger side of the view box spans between $2^{25}$ and $2^{26}$ units. Precision is therefore the same for a `24`-unit icon and a `20,000`-unit drawing, and the scaling is exact.
   - Guard box. Geometry is clipped at compile time to the view box grown by `15` times its larger side in every direction, which is what `int32` holds. Contours are clipped as closed polygons (Sutherland-Hodgman, which preserves winding numbers inside the box); the curves of a contour that crosses the box are flattened first, and the other contours stay as they are. A `meet` viewport more than `31` times wider than tall, or the reverse, would show the cut; nothing else can.
   - Tolerance. `SvgCompileOptions.max_render_extent_px` (default `4,096`) is the largest size in pixels at which the larger view-box side will be drawn. The asset tolerance is `1/16 px` at that size, `512` asset units or more at the default. The local tolerance of an element is the asset tolerance divided by an upper bound of its CTM's scale. Arc pieces, stroke offsets, dash boundaries and the cubic-to-quadratic reduction each stay within half of it.
   - Cubic-to-quadratic reduction. A cubic is cut into `n` equal parameter pieces, and each piece becomes the quadratic with the same end points whose control point is $(3P_1 + 3P_2 - P_0 - P_3)/4$ of the piece. The error is at most $\frac{\sqrt{3}}{36\,n^3}\,|P_3 - 3P_2 + 3P_1 - P_0|$ (the maximum of $|t(t - \frac{1}{2})(t - 1)|$ is $\sqrt{3}/36$), and `n` is the smallest value that puts it within half the tolerance, found by an integer comparison.
   - Emit. `emit_compiled_svg_to_scene` computes the view-box matrix of item 4 for the caller's viewport with the view box expressed in normalised units (asset units divided by $2^{17}$, so its larger side is between `256` and `512`) and passes it with the records. Mapping an asset coordinate to `Q26.6` pixels is one `int64` multiply by the scale, a rounding shift by `27` and an add. Every asset is thereby inside the range for which `AT-SVG-11` bounds the matrix error at `2/64 px`, whatever unit its document uses.
6. **Units & Percentages**:
   - `px` is one user unit; `in` is `96`, `cm` is `96/2.54`, `mm` is `96/25.4`, `pt` is `4/3`, `pc` is `16`, `em` is the computed `font-size` (initially `16`), `ex` is half an `em`. Other units (`rem`, `vw`, `vh`, `ch`) make the value invalid.
   - A percentage refers to the nearest viewport: its width for `x`, `width`, `cx`, `rx` and their like, its height for the `y` family, and $\sqrt{(w^2 + h^2)/2}$ for `r` and `stroke-width`.
   - The root element's `width` and `height` give the intrinsic size. One that is missing or a percentage comes from the view box; a missing view box is `0 0 width height`; with all three missing the viewport is `300 x 150`. The asset exposes the intrinsic size, the view box and `preserveAspectRatio`, which is what `npkgui::Icon` needs for layout.
7. **Styling: the CSS That Is Supported**:
   - Sources, in cascade order: presentation attributes (specificity `0`), the rules of every `<style>` element (`type` absent or `text/css`) by specificity and then by position, and the `style` attribute. `!important` is honoured. Inheritance follows the SVG property table.
   - Selectors: type, universal, class, id and attribute selectors (`[a]`, `[a=b]`, `~=`, `|=`, `^=`, `$=`, `*=`, with `i` for letters of any size), compounds of them (`rect.a.b#c[data-d]`), the descendant and child combinators, and comma lists. The scoped stylesheets that diagram tools write (`#d [data-look="neo"].node rect { ... }`) need exactly this much. A complex selector that uses anything else (sibling combinators, pseudo-classes, pseudo-elements) matches nothing, and the other selectors of its list still apply. `@`-rules are skipped as blocks, and `@import` is never fetched. Rules are indexed by the id, class or type of their last compound, and a candidate is matched by filling a table over (compound, ancestor), so matching never backtracks.
   - Properties: `color`, `display`, `visibility`, `opacity`, `fill`, `fill-opacity`, `fill-rule`, `stroke`, `stroke-width`, `stroke-linecap`, `stroke-linejoin`, `stroke-miterlimit`, `stroke-dasharray`, `stroke-dashoffset`, `stroke-opacity`, `paint-order`, `vector-effect`, `clip-path`, `clip-rule`, `mask`, `mask-type`, `marker`, `marker-start`, `marker-mid`, `marker-end`, `stop-color`, `stop-opacity`, `overflow`, `font-family`, `font-size`, `font-weight`, `font-style`, `text-anchor`, `letter-spacing`, `word-spacing`, `baseline-shift`, `mix-blend-mode`, `isolation`, `color-interpolation`, `transform` and `transform-origin`. A paint is `none`, a color, `currentColor`, `var(--name[, fallback])`, or `url(#id)` with an optional fallback. An unknown property or an invalid value is ignored, one declaration at a time, also when it is the fallback behind a `url()`.
   - Colors: the 148 named colors, `transparent`, `#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`, and `rgb()`/`rgba()` and `hsl()`/`hsla()` in the comma and the space syntax with numbers or percentages. `color()`, `lab()`, `oklch()`, `color-mix()` and system colors are invalid values.
   - `var()` is accepted where a color or a paint is expected and must be the whole value.
8. **XML: What Is Read, Skipped and Refused**:
   - Encodings: UTF-8 with or without a byte-order mark; `encoding="ISO-8859-1"` is transcoded, since some older exporters declare it (as Windows-1252, which is what every browser reads under that name); a text with only ASCII is read whatever its declaration says; UTF-16, UTF-32 and anything else is `UnsupportedEncoding`. Invalid UTF-8, a NUL, or a control character that XML 1.0 forbids is `MalformedXml`.
   - Skipped: the XML declaration, comments, processing instructions (an `xml-stylesheet` is never fetched), and a `<!DOCTYPE>` without an internal subset, which many exporters still write. `CDATA` sections are text; stylesheets are often wrapped in one. Line ends and attribute white space are normalised as XML 1.0 requires.
   - Refused with `ForbiddenXml`: an internal DTD subset, any `<!ENTITY>`, and `<xi:include>`. A file that defines entities in its internal subset (some Adobe Illustrator exports do) is therefore refused, not rendered wrongly.
   - Well-formedness is enforced with no recovery: mismatched or unclosed tags, unquoted or duplicate attributes, an unbound namespace prefix, or content after the root element is `MalformedXml` with a byte offset.
   - Namespaces are resolved. The root must be `svg` in `http://www.w3.org/2000/svg` (`NotSvg` otherwise). Elements in other namespaces (editor data such as `sodipodi:namedview`, RDF metadata) are skipped with their subtrees. Attributes are read without a prefix, those with names that mean nothing here among them, because a selector may ask for them, plus `xlink:href` (`href` wins when both are present), `xml:space` and `xml:lang`.
9. **Structure, References & Conditional Content**:
   - `svg` (also nested), `g`, `defs`, `symbol`, `use`, `a` (as a group) and `switch`. `title`, `desc` and `metadata` are skipped.
   - `use` instantiates its target as if the target were the child of a group that carries the `use` element's transform followed by `translate(x, y)`; properties inherit from the `use`, not from the target's own parent. `width` and `height` on the `use` size a `symbol` or nested `svg` target. Only same-document references (`#id`) resolve: `use href="other.svg#id"` is never fetched and renders nothing.
   - A reference to an element that is open (one around the reference, or one that is being expanded) is a cycle. Every element that is looked at is charged to `max_style_ops`, so that a thousand references to a group of invisible elements end too.
   - `transform` is also read as a property of a style sheet, with its units, and `transform-origin` as an attribute and a property.
   - `switch` renders its first direct child whose tests pass: `requiredExtensions` with any value fails, and `systemLanguage` is compared with `SvgCompileOptions.lang` (default `en`). An export that pairs a `foreignObject` with a plain `text` fallback therefore shows the fallback.
   - `display: none` removes an element and its subtree from rendering but not from being referenced. `visibility: hidden` suppresses the painting of the element itself.
   - `SvgCompileOptions.root_id` compiles the subtree of one element only. OpenType `SVG ` glyph documents need this (`npkrender-scene` colour glyphs); their `var(--colorN)` palette references are ordinary theme variables. `em_square` is what such a document stands in: without a size of its own it is as large as the em square of the font.
10. **Markers (`WP-SVG-28`)**:
   - `marker-start`, `marker-mid`, `marker-end` and the `marker` shorthand on every basic shape (SVG 2). A marker is instantiated at each vertex like a `use`, with `refX`, `refY`, `markerWidth` and `markerHeight` (default `3`), `markerUnits` (`strokeWidth` or `userSpaceOnUse`), `viewBox` with `preserveAspectRatio`, `orient` (`auto`, `auto-start-reverse`, or an angle), and a clip to the marker viewport unless `overflow` is `visible`.
   - Directions come from the segment tangents. `auto` at an interior vertex uses the bisector of the incoming and outgoing directions, computed from normalised vectors, so no angle is formed.
   - Each instance is charged to `max_expanded_nodes`, which bounds a marker on a path with a hundred thousand vertices. Arrowheads in diagrams are the reason markers are in the first release.
11. **Text & Images (the Hooks of `PORT-SVG-11`)**:
   - `text`, `tspan` and `a` with lists of `x`, `y`, `dx` and `dy`, `text-anchor` for each piece between two given places, `letter-spacing`, `word-spacing`, `baseline-shift`, `direction`, the font properties of item 7, and `xml:space`. `npksvg` collapses white space, splits the content into runs of one style, and asks the hook for the outline and the advance of each run; it positions the runs, applies `text-anchor`, and treats the returned contours like any path (fill, stroke, clip). The hooks are a type of the caller with the trait `SvgHooks` (`text_outline` and `resolve_href`), and the compile a generic function over it; `npkgui` implements it over `npktext-shape`. Without a hook (`NoHooks`), text is not rendered and the feature word says so. `textPath`, vertical writing, `rotate` and `textLength` are not supported.
   - `image` with a `data:` URI: `npksvg` decodes the base64, calls `npkimg::probe_image` for the format and the size, charges `max_image_pixels`, and stores the encoded bytes in the asset. The consumer decodes the pixels when it draws, so a compiled icon pack carries no decoded bitmap. PNG, JPEG, WebP and GIF are accepted. A `data:image/svg+xml` image is compiled by a nested call that shares the budget and counts one level of `max_use_depth`; its draw nodes are placed in the image's viewport under a clip.
   - Any other `href` of the outermost document goes to `resolve_href` of the hooks; what is inside of a picture gets nothing from outside. The default hook resolves nothing, and `npksvg` itself opens no file and no socket.
12. **Not Rendered, and What Happens Instead**:
   - The compile does not fail because of anything in this item. It sets a bit in the feature word of the asset (`SVG_HAS_*`), so a caller can warn or hand the file to another viewer.
   - `filter`: the element is drawn without the filter. A drop shadow disappears; the shape stays.
   - A `pattern` with more tiles than the budget pays for, or on a stroke with `non-scaling-stroke`: the paint's fallback color if it has one, else `none`.
   - `foreignObject`: skipped. A diagram tool that puts its labels in HTML loses them; the same tools can be told to emit `text`.
   - Animation elements (`animate`, `set`, `animateTransform`, `animateMotion`) and `script`: skipped; the static document is rendered.
   - Custom properties declared in the document, SVG fonts and `textPath`: ignored as their items say.

---

## 4. Repository Layout & Frozen 14-Port Contract (`PORT-SVG-01..14`)

Aligning directly with `research/`, `roadmap/`, and `src/` in `shaglama/npksvg` (`2afffbb`):

```
npksvg/
├── LICENSE                                  # Apache-2.0
├── README.md                                # What the library does, how to use it, what it leaves out, and its measurements
├── nitpick.toml                             # Pure Nitpick (--extra-picky=no-wildx); needs npkcompress and npkimg next to it
├── research/
│   └── NPKSVG-MASTER-BLUEPRINT.md           # This master blueprint
├── roadmap/
│   └── PHASE0-CHECKLIST.md                  # Where the work began
├── scripts/
│   ├── ci.sh                                # Every gate, in parts that several machines can share
│   ├── build.sh                             # npkc --extra-picky=no-wildx static builder, at -O0 and -O2
│   ├── verify_seed.sh                       # Phase-0 seed -O0/-O2 parity + NIKOS SAFE gate
│   ├── verify_nikos.sh                      # Proves one entry of a program with NIKOS
│   └── nikos_gate.py                        # Prepares the IR for it and gives the verdict
├── src/
│   ├── api/
│   │   └── npksvg_api.npk                   # The one file that other repositories import
│   ├── contracts/
│   │   ├── svg_types.npk                    # PORT-SVG-01: SvgBudget, SvgCompileOptions, Affine, Box, SvgError
│   │   ├── compiled_ir.npk                  # PORT-SVG-02: the words of an asset, and how they are read
│   │   └── ext_ports.npk                    # The only file that knows npkcompress and npkimg
│   ├── xml/
│   │   ├── svgz_inflate.npk                 # PORT-SVG-03: .svgz under a limit of size and ratio, byte-order mark, ISO-8859-1, UTF-8 check
│   │   ├── names.npk                        # The names of elements, attributes, properties and colours. Made by tools/gen_names.py
│   │   └── xml_tokenizer.npk                # PORT-SVG-04: XML without DTD subsets, entities and inclusions, without recursion
│   ├── style/
│   │   ├── css_color_vars.npk               # PORT-SVG-05: colours, lengths and units, currentColor and var()
│   │   ├── css_rules.npk                    # PORT-SVG-06: style sheets, selectors, and which rules an element matches
│   │   └── cascade_defs.npk                 # PORT-SVG-06: computed style, the table of ids, use, symbol, switch and nested documents
│   ├── geom/
│   │   ├── fixed_math.npk                   # PORT-SVG-14: decimals, sines and angles by CORDIC, square roots, products with 128 bits
│   │   ├── affine.npk                       # Maps of the plane
│   │   ├── path_arc_parser.npk              # PORT-SVG-07: path data, basic shapes, arcs as cubic curves
│   │   ├── viewbox_affine.npk               # PORT-SVG-08: transform lists, viewBox and preserveAspectRatio
│   │   ├── curve_math.npk                   # Points, directions, lengths and bounds of a curve in 64 bits
│   │   ├── dash_stepper.npk                 # PORT-SVG-09: dashes by the length of curves
│   │   └── stroke_dash_expand.npk           # PORT-SVG-09: strokes as closed outlines
│   ├── lower/
│   │   ├── compile_svg.npk                  # WP-SVG-16: compile_svg_bytes: goes through the tree once, and makes the words of the asset
│   │   ├── gradient_clip_mask.npk           # Paints: gradients in asset space, chains of references, boxes
│   │   ├── pattern_fill.npk                 # The tiles of a pattern, and which of them are needed
│   │   ├── marker_expand.npk                # WP-SVG-28: markers at the vertices of paths
│   │   ├── asset_space.npk                  # WP-SVG-16: from the units of an element to whole numbers in asset space, inside of the guard box, without cubic curves
│   │   ├── scene_emitter.npk                # PORT-SVG-10: bind_svg_theme, emit_compiled_svg_to_scene
│   │   ├── binary_svg_cache.npk             # PORT-SVG-12: packs of assets, and what makes an asset good
│   │   ├── hit_test_svg.npk                 # PORT-SVG-13: what is under a point
│   │   └── text_image_hooks.npk             # PORT-SVG-11: text through a hook of the caller, and pictures in data: URIs
│   └── seed/
│       └── npksvg_seed.npk                  # Phase-0 executable contract & NIKOS proof harness (Section 7)
├── tools/
│   ├── files.npk                            # Files and arguments for the command line and the test programs
│   ├── gen_names.py                         # Writes src/xml/names.npk
│   └── npksvgc_cli.npk                      # npksvgc: drawings into a pack, or a Nitpick module that holds one
└── tests/                                   # wpNN_*.py runs wpNN_*.npk, or a program of tools/, and compares; what each checks is written at its top
    ├── assets.lock                          # The drawings from elsewhere, with their licences: resvg's tests, and four sets of icons
    ├── corpus/                              # Diagrams of Graphviz, Matplotlib, Vega, Mermaid, draw.io, Inkscape and Illustrator
    ├── compiler.py                          # Compiles, emits, packs and searches through wp16_compile.npk, for the suites from wp14 on
    ├── coverage.py                          # What an outline covers, exactly
    └── drawing.py                           # A small renderer for whole assets, so that drawings are compared with those of resvg without the renderers of the stack
```

| Port ID | Module Path | Key Exported Contracts | Consumers |
| :--- | :--- | :--- | :--- |
| **`PORT-SVG-01`** | `src/contracts/svg_types.npk` | `SvgBudget`, `SvgCompileOptions`, `Affine`, `Point`, `Box`, `SvgError`, `SvgStatus` | All `npksvg` tracks, `npkrender-scene`, `npkgui` |
| **`PORT-SVG-02`** | `src/contracts/compiled_ir.npk` | the words of an asset and what reads them (`svg_info`, `svg_node`, `svg_gradient`, ...), `SvgDrawNode`, `SvgGradientDef`, `SvgBlend`, the feature bits `SVG_HAS_*`, format version | `PORT-SVG-10`, `PORT-SVG-12`, `PORT-SVG-13`, `npkgui`, `npkrender-scene` (colour glyphs) |
| **`PORT-SVG-03`** | `src/xml/svgz_inflate.npk` | `unwrap_svg_or_svgz_utf8` (byte-order mark, encodings, and gzip through npkcompress up to `100:1`) | `PORT-SVG-04`, `PORT-SVG-10` |
| **`PORT-SVG-04`** | `src/xml/xml_tokenizer.npk` | `XmlTree`, `parse_hardened_svg_xml`, `attribute_of` | `PORT-SVG-06` |
| **`PORT-SVG-05`** | `src/style/css_color_vars.npk` | `parse_svg_color_or_slot`, `parse_plain_colour`, `parse_svg_length`, `PaintSlots` | `PORT-SVG-06` |
| **`PORT-SVG-06`** | `src/style/css_rules.npk`, `src/style/cascade_defs.npk` | `parse_style_sheet`, `parse_inline_style_decls`, `match_element`, `open_document`, `style_of`, `resolve_svg_tree_and_expand_use` (cycle stack + global `65,536` expanded-node budget), `expand_detached` | `PORT-SVG-10` |
| **`PORT-SVG-07`** | `src/geom/path_arc_parser.npk` | `parse_svg_path_d`, `points_to_path_cmds`, `rect_to_path_cmds`, `ellipse_to_path_cmds`, `arc_of`, `arc_piece` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-08`** | `src/geom/viewbox_affine.npk` | `parse_transform_list`, `parse_view_box`, `parse_aspect`, `view_box_map` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-09`** | `src/geom/dash_stepper.npk`, `src/geom/stroke_dash_expand.npk` | `normalize_dash_offset`, `dash_start`, `next_dash`, `expand_stroke_to_filled_contours` | `PORT-SVG-10` |
| **`PORT-SVG-10`** | `src/lower/compile_svg.npk`, `src/lower/scene_emitter.npk` | `compile_svg_bytes`, `bind_svg_theme`, `svg_emit_sizes`, `emit_compiled_svg_to_scene`, `SvgRecord`, `SvgSinkCaps`, `SvgViewport` (`npksvg`'s own record types: `npkrender-scene` is built after `npksvg`, so it is never imported here) | `npkgui::Icon` / `SvgDiagram` (replay in `WP-F1I-06`), `npkdocview`, `npkrender-scene` (colour glyphs) |
| **`PORT-SVG-11`** | `src/lower/text_image_hooks.npk` | the trait `SvgHooks` (`text_outline` for runs of text, `resolve_href` for everything that is no `data:` URI), `NoHooks`, base64 `data:` decoding | `PORT-SVG-10` |
| **`PORT-SVG-12`** | `src/lower/binary_svg_cache.npk` | `svg_pack_builder`, `pack_add`, `write_svg_pack`, `open_svg_pack`, `pack_find`, `pack_get`, `pack_name`, `validate_svg_asset` | `npksvgc`, `npkforge` (icon pack), `npkgui` (asset cache) |
| **`PORT-SVG-13`** | `src/lower/hit_test_svg.npk` | `hit_test_svg`, `point_in_asset`, `SvgHit` | `npkgui::SvgDiagram`, `npkdocview` |
| **`PORT-SVG-14`** | `src/geom/fixed_math.npk` | `parse_decimal_fixed`, `cordic_sin_cos_q30`, `cordic_atan2`, `isqrt_floor`, `mul_div_round`, `divided` | `PORT-SVG-05`, `PORT-SVG-07`, `PORT-SVG-08`, `PORT-SVG-09`, `PORT-SVG-10` |

What a consumer codes against:

- **`PORT-SVG-10`, compile**: `compile_svg_bytes<H: SvgHooks>(fixed uint8[]:bytes, SvgCompileOptions->:options, H->:hooks)` gives a `CompiledSvg`: an `SvgStatus` (an `SvgError` and the byte that it is about), the words of the asset, and `SvgCompileStats`. `SvgCompileOptions` carries the `SvgBudget`, `max_render_extent_px`, `lang`, `keep_ids`, `root_id` and `em_square`. `svg_info` reads the intrinsic size, view box, `preserveAspectRatio`, the feature word and the key (the `XXH64` of its words) of an asset.
- **`PORT-SVG-10`, emit**: `emit_compiled_svg_to_scene(asset, SvgViewport:v, ThemeSlotPalette:palette, SvgSinkCaps:caps, SvgRecord[]:records, uint32[]:colours, int64[]:lines, int64[]:numbers, uint32[]:outlines)`. The viewport is a rectangle in `Q26.6` pixels. The function writes into the caller's rows only: `svg_emit_sizes` says how long the first two have to be, and the last three are for strokes whose width doesn't change with the size. `SinkFull` and `ScratchFull` say that one of them is too short. The records are:
  - `Begin` (asset key, the view-box map of section 3 item 5) and `End`;
  - `Path` (path index, contour offset and count, fill rule, paint, and whether the contours are in the asset or in the caller's row, because they depend on the size). A paint is a color or a gradient index with the place of its stop colors;
  - `ClipRect`, `ClipPath` (contour offset and count, rule) and `PopClip`;
  - `Layer` (opacity and blend mode) and `PopLayer`;
  - `Mask` (alpha or luminance, and whether that is of linear light) and `EndMask`, placed inside the layer they mask: at `EndMask` the content drawn since `Mask` multiplies what the enclosing layer held before it;
  - `Image` (image index, placement).
  `SvgSinkCaps` tells the emitter what the replay target can do: luminance masks, blend modes, radial gradients that are no circles, and the layer depth. Where a capability is missing the emitter writes the nearest record (a luminance mask as an alpha mask, an elliptical gradient as a circle of the mean radius) and says so in its result, so the caller knows the frame is degraded.
- **`PORT-SVG-10`, themes**: `bind_svg_theme<T: SvgThemeSource>(asset, T->:source, current_color)` fills a `ThemeSlotPalette` for the variable names of an asset; `pack_name` gives those of a pack.
- **`PORT-SVG-12`, `NPKSVGB1`**: an asset is one row of 32-bit words, with a head of `48`: magic, version, key, size, view box, and where each of its ten sections is. A `.npksvgb` file is little-endian: a head of `16` words (the magic `NPKSVGB1`, a format version, flags that are `0`, the total word count, the `XXH64` of every word that follows it, from `npkcompress` `PORT-CMP-03`), a directory sorted by name for binary search, one shared table of variable names in their order, the bytes of all names, and the assets. All accessors take `fixed uint32[]`, which a compiled-in constant and a heap buffer both satisfy.
  - `open_svg_pack(words, verify_checksum)` checks the head and the directory. `pack_get(pack, p, entry)` validates the one asset it returns, in time linear in that asset: every offset, count and index is range-checked, contours start with a move and are closed, no coordinate is beyond `2^30`, a fallback index is lower than its own slot, pushes and pops balance. After that everything that reads the asset ends and stays inside.
  - The checksum detects corruption. It does not make a blob trustworthy: a blob with a correct checksum and hostile contents must fail validation or load and emit safely (`AT-SVG-20`).
  - A pack compiled into the binary is opened with `verify_checksum = false`; a pack or cache file read from disk with `true`, after one pass that turns its bytes into words.
- **`PORT-SVG-13`**: `hit_test_svg(asset, x, y, fit, scale_120)` takes a point in asset coordinates (`point_in_asset` makes one of a point of the viewport) and returns the topmost draw node whose fill (by its rule) or expanded stroke contains it, honouring clip rectangles and clip paths and ignoring masks and opacity, as SVG's default `pointer-events` does. With `keep_ids` the `SvgHit` also names the `id` of the nearest element that has one, or of the `use` that instantiated it. The test is exact on the stored contours (signs of integer expressions); a stroke of a fixed width is tested against `16` lines for each curve, and as if it had no dashes.
- **`npksvgc`**: `npksvgc <files> -o pack.npksvgb [--emit-npk pack.npk --mod <name>] [--max-render-extent N] [--keep-ids]`. `--emit-npk` writes a Nitpick module that holds the pack as `pub fixed uint32[N]`. Nitpick cannot embed a file, so this is the only way to put a pack in `.rodata`. An array literal costs the current compiler about `22 us` per element (`65,536` words in `1.5 s`, measured 2026-12-27), so a `2 MiB` pack adds about `12 s` to a clean build. The output does not depend on the order of the arguments (entries are sorted by name) and is byte-identical at `-O0` and `-O2`.

---

## 5. Parallel Zero-Collision Work-Package Breakdown (`30` WPs Across 5 Tracks)

After Phase 0 (`WP-SVG-01..02`), **5 parallel worker seats (`Track A..E`)** execute concurrently with zero overlapping writable files. `WP-SVG-30` (the fixed-point kernel) and the first half of `WP-SVG-27` (the reference rasterizer and the corpus) come first, because the geometry tracks and their tests use them. Everything is checkable at Tier 0 except `WP-SVG-18`: its test program imports the renderers, which are built after `npksvg`, so its `[[test]]` table is added to `nitpick.toml` then and `AT-SVG-19` stays open until that point:

| WP ID | Track | Exclusive Writable File Path(s) | Exact Deliverable & Technical Invariants | Depends On | Gate(s) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`WP-SVG-01`** | **Phase 0** | `nitpick.toml`, `src/contracts/svg_types.npk`, `src/contracts/compiled_ir.npk`, `src/geom/affine.npk`, `tests/wp01_contracts.{npk,py}` | `SvgBudget` (the limits of section 2: `max_xml_depth=128`, `max_attrs=128`, `max_use_depth=32`, `max_expanded_nodes=65536`, ...), `SvgCompileOptions`, `SvgCompileStats`, `SvgPaintSlot`, `Affine`, the word layout of the pointer-free `CompiledSvgAsset` with its accessors and format version, `SvgError` with byte offsets, zero `DEF-235` banned words. | — | `AT-SVG-01` |
| **`WP-SVG-02`** | **Phase 0** | `scripts/build.sh`, `scripts/verify_seed.sh`, `scripts/verify_nikos.sh`, `scripts/nikos_gate.py`, `scripts/ci.sh`, `src/seed/npksvg_seed.npk` | Out-of-tree `--extra-picky=no-wildx` builder + Phase-0 `-O0 == -O2` static ELF & NIKOS `SAFE` verification runner. | `WP-SVG-01` | `AT-SVG-02` |
| **`WP-SVG-03`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/svgz_inflate.npk`, `src/contracts/ext_ports.npk` | Leading `0x1F 0x8B 0x08` `.svgz` detector streaming through `npkcompress::PORT-CMP-06` with incremental `16 MiB` output & `100:1` ratio abort (tested once `64 KiB` is out) + `0xEF 0xBB 0xBF` UTF-8 BOM stripper. One gzip member, `CRC32` and `ISIZE` checked, trailing bytes refused. Encoding detection and the `ISO-8859-1` transcode of section 3 item 8. | `WP-SVG-01` | `AT-SVG-03` |
| **`WP-SVG-04`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/xml_tokenizer.npk`, `src/xml/names.npk`, `tools/gen_names.py` | Non-recursive slice-indexed `XmlTree`: rejects internal DTD subsets, `<!ENTITY>` & `<xi:include>` unconditionally, skips a `<!DOCTYPE>` without a subset, comments and processing instructions, reads `CDATA`, resolves namespaces, decodes 5 predefined entities + validated `&#...;`/`&#x...;` scalar refs, enforces `depth <= 128`, `attrs <= 128`, `256` name spaces in force and `max_xml_nodes`, and compares each attribute with the at most `127` before it (the quadratic class of `CVE-2026-92987`: the cost per byte is bounded, and small because a number made of the name is compared first). | `WP-SVG-03` | `AT-SVG-04`, `AT-SVG-05` |
| **`WP-SVG-05`** | **Track A** *(Hardened XML & SVGZ)* | `tests/wp05_xml.{npk,py}` | Security regression suite of reproducers the team writes, one per class of section 2: nested `xi:include` with duplicate entities, quadratic attribute validation, billion laughs, 0..8 byte truncated inputs (the class of `CVE-2026-45729`), external and parser-disagreement URIs (`CVE-2023-38633`), and 1000:1 `.svgz` gzip bombs. | `WP-SVG-04` | `AT-SVG-03..05` |
| **`WP-SVG-06`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/css_color_vars.npk` | Binary-searched 148 W3C SVG color keywords, `#rgb`/`#rgba`/`#rrggbb`/`#rrggbbaa`, `rgb()`/`hsl()` in both syntaxes, length unit resolver (`px`, `pt`, `pc`, `mm`, `cm`, `in`, `%`, `em`, `ex`) on `parse_decimal_fixed`, and `currentColor` + `var(--name, fallback)` `SvgPaintSlot` compiler with interned variable names and fallback chains. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-07` |
| **`WP-SVG-07`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/css_rules.npk`, `src/style/cascade_defs.npk`, `tests/wp07_cascade.{npk,py}` | Specificity-ordered style cascade (`presentation attr < <style> rules < inline style=""`, `!important`, the selectors of section 3 item 7 matched without backtracking and charged to `max_style_ops`), `<defs>` ID table sorted for binary search, `switch`, `display`/`visibility`, and the one reference resolver with its global-budget `<use>`/`<symbol>` expander (cycle stack + `65,536` node cap!). | `WP-SVG-04`, `WP-SVG-06` | `AT-SVG-06`, `AT-SVG-08` |
| **`WP-SVG-08`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/path_arc_parser.npk` | SVG 2 §9.3 compact path lexer (`10-20.5.3`, single-char `'0'`/`'1'` arc flags, implicit repetition of every command, implicit `M->L` / `m->l`, `S/s` & `T/t` reflection, the number forms and the error rule of section 3 item 1), basic-shape -> path normalizer (`<rect rx ry>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`), and Appendix B.2.4 elliptical arc -> cubic Bézier converter in 45-degree pieces ($\Lambda > 1$ radius scale-up!) on the CORDIC of `PORT-SVG-14`. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-09`, `AT-SVG-10` |
| **`WP-SVG-09`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/viewbox_affine.npk` | `transform` list parser (`matrix`, `translate`, `scale`, `rotate(a [cx cy])`, `skewX`, `skewY`) into `Affine` with `int128` composition + full `viewBox` & `preserveAspectRatio` (`none`, `9` alignments $\times$ `meet\|slice`) maps. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-11` |
| **`WP-SVG-10`** | **Track C** *(Path, Arc & ViewBox)* | `tests/wp10_paths.{npk,py}` | W3C SVG 2 path & arc torture suite testing compact numbers, `rx=0`/`p1==p2` degeneracies, $\Lambda = 4.2$ under-sized radii, and all 19 `preserveAspectRatio` modes. | `WP-SVG-08`, `WP-SVG-09` | `AT-SVG-09..11` |
| **`WP-SVG-11`** | **Track D** *(Dashing & Stroking)* | `src/geom/dash_stepper.npk` | Per-subpath arc-length Bézier dasher using Gauss-Legendre 5-point arc-length quadrature on pieces of at most 30 degrees of turning, dash boundaries by Newton's method between bounds, `pathLength`, odd-length `dasharray` doubling, `normalize_dash_offset` (`"0 0"` -> `none` bypass!), and every dash piece charged to `max_contour_cmds`. | `WP-SVG-08`, `WP-SVG-30` | `AT-SVG-12` |
| **`WP-SVG-12`** | **Track D** *(Dashing & Stroking)* | `src/geom/stroke_dash_expand.npk`, `src/geom/curve_math.npk` | Fixed-point closed-contour stroke expander with the structure of FreeType's `ftstroke.c` (section 3 item 3): subdivision by turning angle and by the offset-error estimate, offset borders within the local tolerance, `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins (`miterlimit` clamped `[1, 64]`), and `vector-effect="non-scaling-stroke"` through an entry point that `emit_compiled_svg_to_scene` calls with a caller buffer. | `WP-SVG-09`, `WP-SVG-11` | `AT-SVG-13`, `AT-SVG-14` |
| **`WP-SVG-13`** | **Track D** *(Dashing & Stroking)* | `tests/wp13_strokes.{npk,py}` | Verifies closed winding-consistent stroke contours across sharp $3^\circ$ miter spikes, `"0 0"` & negative dasharrays, self-intersecting cusps, and anisotropic `non-scaling-stroke` viewports, by the distance checks of `AT-SVG-13` and by coverage from the reference rasterizer. | `WP-SVG-12`, `WP-SVG-27` | `AT-SVG-12..14` |
| **`WP-SVG-14`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/gradient_clip_mask.npk`, `src/lower/pattern_fill.npk`, `tests/wp14_lowering.py`, `tests/wp14_groups.py` | Lowers `objectBoundingBox` & `userSpaceOnUse` `<linearGradient>`/`<radialGradient>` (`href` chains, `pad`/`reflect`/`repeat`, monotonic stops, focal point, `fr`, linear light, the degenerate cases and the `SvgGradientDef` forms of section 3 item 4) and the geometry of `<pattern>` tiles. `<clipPath>` (`clipPathUnits`, the four lowered forms), `<g opacity>` (folded into the paint or an isolated layer), blend modes and `<mask>` (`mask-type`, units, region) are put into the asset by `compile_svg.npk`. | `WP-SVG-01`, `WP-SVG-09` | `AT-SVG-15`, `AT-SVG-16` |
| **`WP-SVG-15`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/text_image_hooks.npk`, `tests/wp15_text.py` | Zero-I/O `<text>`/`<tspan>` (lists of `x`, `y`, `dx`, `dy`, spacing, baseline shifts, `text-anchor: start\|middle\|end`) run splitter and positioner over the trait `SvgHooks` that reaches `npktext-shape` outlines + inline `data:image/{png,webp,jpeg,gif};base64` decoding with `npkimg::probe_image` and `max_image_pixels`, the encoded bytes kept in the asset; `resolve_href` of the hooks for every other `href` (nested `data:image/svg+xml` documents are compiled by `WP-SVG-16` against the **parent `SvgBudget`**). | `WP-SVG-01` | `AT-SVG-17` |
| **`WP-SVG-16`** | **Integration** | `src/lower/compile_svg.npk`, `src/lower/scene_emitter.npk`, `src/lower/asset_space.npk`, `src/api/npksvg_api.npk`, `tests/wp16_compile.npk` | Unified `compile_svg_bytes` + `bind_svg_theme` + `emit_compiled_svg_to_scene`: the pipeline driver without recursion (also for nested SVG images), the `Affine` mapping into `int32` asset space with the guard-box clip, the cubic-to-quadratic reducer, the record stream of section 4 with `SvgSinkCaps`, emit-time expansion of non-scaling strokes into the caller's rows, and the `ThemeSlotPalette` runtime color resolver. It builds no renderer artifact. The test program serves all suites from `wp14` on. | `WP-SVG-07`, `WP-SVG-12`, `WP-SVG-14`, `WP-SVG-15`, `WP-SVG-28` | `AT-SVG-16`, `AT-SVG-18`, `AT-SVG-23` |
| **`WP-SVG-17`** | **Integration** | `src/lower/binary_svg_cache.npk`, `tests/wp17_pack.{npk,py}` | `NPKSVGB1` pack writer, `open_svg_pack`, `pack_get` and `validate_svg_asset` (`PORT-SVG-12`, format in section 4; `XXH64` from `npkcompress` `PORT-CMP-03`), so `npkforge` can compile pre-compiled `CompiledSvgAsset` icon packs into `.rodata` and start without parsing XML. Opening costs the header and the directory; each asset is validated when it is first fetched. | `WP-SVG-16` | `AT-SVG-20` |
| **`WP-SVG-18`** | **Integration** | `tests/wp18_renderers.{npk,py}` | Late: needs `npkrender-scene`, `npkrender-fb` and `npkrender-gpu` (with `npkvulkan` and a `lavapipe` ICD), and prints a skip line without them. Compiles 250 UI icons (Lucide, Tabler, Codicons) + complex multi-gradient/clipped technical diagrams -> replays the records on both `npkrender-gpu` (`lavapipe`) and `npkrender-fb`, verifying `PSNR >= 42 dB` parity between them and against the full-color `resvg` goldens. | `WP-SVG-16`, `WP-SVG-17`, `WP-SVG-27` | `AT-SVG-19` |
| **`WP-SVG-19`** | **Polish & Proof** | `tests/wp19_bombs.py` | Explicitly tests 30-level and cyclic `<use>` graphs, cycles through every other reference kind, plus 2-level and 4-level nested base64 `data:image/svg+xml` `<image>` + `<use>` amplification (the team's own reproducer of the class attributed to `vectorcraft#3564`, unverified id) -> proves global `SvgBudget` halts cleanly at `65,536` nodes with the arena below `max_arena_bytes`. | `WP-SVG-15`, `WP-SVG-16` | `AT-SVG-06`, `AT-SVG-17` |
| **`WP-SVG-20`** | **Polish & Proof** | `tests/wp20_zoom.py` | Emits compiled `CompiledSvgAsset` icons at `16 px`, `32 px`, `128 px`, and `512 px` (`scale_120 = 120..360`) -> verifies the path records carry the same contour offsets at every size (only the matrix changes, and only non-scaling strokes are re-expanded), outlines are as near to the curves as they have to be and have no more pieces than that takes, and nothing is re-parsed (emit takes no source bytes). | `WP-SVG-16`, `WP-SVG-27` | `AT-SVG-14`, `AT-SVG-23` |
| **`WP-SVG-21`** | **Polish & Proof** | `tests/wp21_fuzz.py` | `50,000`-input deterministic byte/grammar fuzzer (fixed seed) mutating XML tags, path `d` strings, transforms, gradients and drawings in drawings (`0` traps, `0` OOB, `0` infinite loops). The mutated `NPKSVGB1` blobs of `AT-SVG-20` are in `wp17_pack.py`. | `WP-SVG-16`, `WP-SVG-17` | `AT-SVG-20`, `AT-SVG-22` |
| **`WP-SVG-22`** | **Polish & Proof** | `src/lower/hit_test_svg.npk`, `tests/wp22_hits.py` | Exact point-in-fill (winding/even-odd ray cast against lines and quadratics, in integers) and point-in-expanded-stroke hit-tester (`PORT-SVG-13`) honouring clips, with element ids under `keep_ids`, so interactive SVG diagrams/charts in `npkgui` support per-path hover and click events! | `WP-SVG-16` | `AT-SVG-21` |
| **`WP-SVG-23`** | **Polish & Proof** | `tools/npksvgc_cli.npk`, `tools/files.npk` | Standalone AOT CLI compiler (`npksvgc icons/*.svg -o icons_pack.npksvgb`) packing an entire IDE icon directory into a single `XXH64`-verified binary bundle, and with `--emit-npk` into a Nitpick module that holds it as a `pub fixed uint32[N]` constant. The only code of the repository that does I/O. | `WP-SVG-17` | `AT-SVG-20` |
| **`WP-SVG-24`** | **Polish & Proof** | `tests/nikos_gate.py` | Runs `SROA -> ikos-pp -> ikos-analyzer` across harnesses in `npksvg_seed.npk` and the test programs of `wp01`, `wp05`, `wp07`, `wp10`, `wp13`, `wp17` and `wp30`: names, bytes, declarations, paths, arcs, transforms, view boxes, colours, curves, dashes, the reading and checking of assets and packs, hit tests and all arithmetic, for any content (`0` unsafe, `0` warnings). What it proves is that no memory fault or undefined operation can happen; that the checks of Nitpick itself don't end a program is what the fuzzers look at. | `WP-SVG-04`, `WP-SVG-09`, `WP-SVG-30` | `AT-SVG-02` |
| **`WP-SVG-25`** | **Polish & Proof** | `tests/check_npksvg_plan.py` | Complete 30-WP, 14-Port, 26-Gate signoff (`AT-SVG-19` listed as open until the renderers exist), CVE defense matrix & `resvg` parity ledger. | `WP-SVG-18..24`, `WP-SVG-27..30` | `AT-SVG-01..26` |
| **`WP-SVG-26`** | **Polish & Proof** | `README.md`, `tests/wp26_readme.py` | Developer documentation for `compile_svg_bytes`, `ThemeSlotPalette` `currentColor`/`var(--*)` theming, `npksvgc` AOT icon bundles, interactive SVG hit-testing, and the list of what is not rendered (section 3 item 12). Its example is `tests/corpus/theme.svg`, so it is compiled by the test of `AT-SVG-23`, and the code that draws it by `wp26_readme.py`. | `WP-SVG-25` | `AT-SVG-23` |
| **`WP-SVG-27`** | **Integration** | `tests/coverage.py`, `tests/drawing.py`, `tests/compiler.py`, `tests/assets.lock`, `tests/corpus/`, `tests/wp27_corpus.py` | Test-only exact-area coverage rasterizer and, on it, a renderer for whole assets (paints, gradients, clips, layers, blend modes, masks, pictures), the corpus (the tests of `resvg`, `1,000` icons under their ISC, MIT, Apache-2.0 and CC-BY-4.0 notices, and at least `20` diagrams), compared in colour with what the pinned `resvg` makes of the same file in the same run. | `WP-SVG-01`, `WP-SVG-16` | `AT-SVG-23` |
| **`WP-SVG-28`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/marker_expand.npk` | `<marker>` instantiation at path vertices (section 3 item 10): vertex and tangent extraction from parsed path commands, `orient`, `markerUnits`, marker `viewBox` and clip, each instance charged to the budget. Checked by `tests/wp14_lowering.py`. | `WP-SVG-01`, `WP-SVG-08`, `WP-SVG-09` | `AT-SVG-24` |
| **`WP-SVG-29`** | **Polish & Proof** | `tests/wp29_speed.{npk,py}` | Benchmarks compile, pack open, `pack_get` and theme re-emit. The README has the figures. | `WP-SVG-16`, `WP-SVG-17`, `WP-SVG-27` | `AT-SVG-18`, `AT-SVG-25` |
| **`WP-SVG-30`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/fixed_math.npk`, `tests/wp30_math.{npk,py}` | The fixed-point kernel every geometry and style module shares (`PORT-SVG-14`): exact decimal-to-fixed conversion, CORDIC `sin`/`cos`/`atan2`, integer square root, `int128` multiply-divide with rounding. No operation can trap for any input. The vectors are generated once with exact rational arithmetic and checked in. | `WP-SVG-01` | `AT-SVG-26` |

---

## 6. Machine-Checkable Acceptance Gates (`AT-SVG-01..26`)

1. **`AT-SVG-01` (100% Pure Nitpick & Zero-Wildx)**: Entire repository compiles under `npkc --extra-picky=no-wildx` with `0` C dependencies and `0` `DEF-235` banned identifiers, and a scan in `scripts/build.sh` finds no `flt32`, no `flt64` and no file or socket import under `src/` (`tools/npksvgc_cli.npk` is the only code that does I/O).
2. **`AT-SVG-02` (NIKOS Formal Soundness `SAFE`)**: Security budget, dash normalizer, and `viewBox` fixed-point modules pass `SROA -> ikos-pp -> ikos-analyzer` with `0` errors and `0` warnings (`SAFE`).
3. **`AT-SVG-03` (`.svgz` Bomb Protection & Encoding Handling)**: Valid `.svgz` files inflate transparently via `npkcompress` and compile to the same asset words as their uncompressed form. Two bombs the team writes are refused with `CompressionBomb` without more than `max_input_bytes` being produced: a `1000:1` stream of zeros, and a stream that stays under `100:1` and passes `16 MiB`. A `300`-byte file that inflates to `40 KiB` is accepted, because the ratio is tested only once `64 KiB` is out. A truncated stream, a wrong `CRC32` and bytes after the gzip member are errors. A UTF-8 byte-order mark is stripped, an `ISO-8859-1` document compiles to the same asset as its UTF-8 transcription, and a UTF-16 document is `UnsupportedEncoding`.
4. **`AT-SVG-04` (Entity, DTD-Subset & `<xi:include>` Quarantine)**: Inputs the team writes, one per class, are each refused with `ForbiddenXml` at the offset of the construct: nested entity definitions that expand exponentially (billion laughs, the class of `CVE-2013-1664` and `CVE-2026-29074`), an external entity that names a local file (XXE), a parameter entity, an internal subset with one harmless entity, and `xi:include` with and without duplicate entity declarations (the class of `CVE-2026-96889`). A `<!DOCTYPE svg PUBLIC ...>` without an internal subset compiles. An `image` or `use` whose `href` is a `file:`, `http:` or relative URL, including the parser-disagreement forms of `CVE-2023-38633` (`.?../../etc/passwd`, percent-encoded dots), reaches only the caller's hook, and with the default hook renders nothing.
5. **`AT-SVG-05` (Attribute & Depth Bounds, the Class of `CVE-2026-92987`)**: An element with `129` attributes and one with `1,000,000` are both refused with `BudgetExceeded` at the offset of the 129th attribute; nesting `129` deep and `1,000,000` deep are both refused at the 129th open tag, without recursion. An element whose 128th attribute repeats its first is `MalformedXml`. Doubling an input made of `128`-attribute elements from `8 MiB` to `16 MiB` multiplies the compile time by at most `2.5`.
6. **`AT-SVG-06` (Global Reference & Nested Data-URI Budget)**: A `use` that references its own ancestor, and cycles through `use`, `clip-path`, `mask`, `marker`, `pattern` and gradient `href`, compile with the offending element not rendered (the endless-loop class of ThorVG `#4244`). Thirty levels of doubled `use` ($2^{30}$ leaves), clips, masks, markers and patterns, `use` copies of nested `data:image/svg+xml` images two and four levels deep (the class attributed to `vectorcraft#3564`, unverified id), and single long attributes that thousands of elements read again each end with `BudgetExceeded` after at most `65,536` expanded nodes, with `SvgCompileStats.arena_bytes` within `max_arena_bytes`, in less than `1 s` at `-O2` on a machine of 2020 (the test allows `4 s`).
7. **`AT-SVG-07` (`currentColor` & `var(--*)` Theme-Slot Compilation)**: All 148 W3C named colors, a table of `64` hex, `rgb()` and `hsl()` values against hand-computed RGBA, `currentColor` and `var(--any-name, fallback)` parse deterministically into the expected `SvgPaintSlot` records: a name is interned once, a fallback chain of `8` resolves and a ninth level is refused, an unbound variable without a fallback yields the inherited or initial value, and the 65th distinct variable is `BudgetExceeded`.
8. **`AT-SVG-08` (CSS Cascade Specificity Parity)**: Inline `style=""` overrides `<style>` rules, which override presentation attributes, matching W3C SVG 2 cascade precedence. For a table of at least `40` (document, element, property) cases the computed value equals the hand-written expectation: specificity before order, `!important`, inheritance, each supported selector form including the descendant and child combinators, and one case per unsupported form showing that it matches nothing while the rest of its list applies. A stylesheet of `4,096` rules against `60,000` elements either completes or ends in `BudgetExceeded`, in both cases within `max_style_ops`.
9. **`AT-SVG-09` (Compact Path Grammar Completeness)**: Dense separator-free path strings (`"M10-20.5.3-4a25,25-30 0150,-25z"`) tokenize to checked-in expected values written by hand from the grammar. The string this gate used to quote, `"M10-20.5.3a25,25-30 0150,-25z"`, has an odd number of coordinates after `M`; it is now one of the error cases. The table has at least `60` strings and covers implicit repetition of every command, `M` followed by implicit `L`, `1e-3`, `2E+2`, `5.`, `.5.5`, flags with and without separators, `S`/`T` after an unrelated command, a number after `Z`, a path that does not start with `M`, and for each error the exact prefix that is still rendered.
10. **`AT-SVG-10` (Appendix B.2.4 Elliptical Arc Exactness)**: Degenerate (`rx=0`, `p1==p2`) and under-sized-radius ($\Lambda > 1$) arcs convert as section 3 item 2 says. For `200` arcs (fixed seed; radii from `0.01` to `100,000` units, all four flag combinations, rotations in steps of `7` degrees) every emitted curve, sampled at `16` parameters, satisfies the ellipse equation within the asset tolerance. The test does this check in `int128`.
11. **`AT-SVG-11` (`viewBox` & 19-Mode `preserveAspectRatio` Exactness)**: All `meet`, `slice`, and `none` viewport matrices match exact rational references within `<= 2/64 px` (`2 Q26.6` LSB) for `viewBox` extents and origins up to `512` user units; beyond that the error grows in proportion, because the scale carries `16` fractional bits.
12. **`AT-SVG-12` (`stroke-dasharray="0 0"` & Negative Offset Safety)**: Zero-sum dash patterns return `-1` (`none`, zero loops/divisions by zero), odd dash arrays double per spec, and negative `dashoffset` wraps cleanly into `[0, sum)`. On a circle, a quadratic with unevenly spaced control points, an S-shaped cubic and a cubic with a cusp, every dash boundary lies within the asset tolerance of the boundary found on a `4,096`-segment polyline of the same curve. A `0.001`-unit dash on a `100,000`-unit path ends in `BudgetExceeded`.
13. **`AT-SVG-13` (Closed-Contour Stroke Expansion Quality)**: For at least `30` stroked shapes (every cap and join, miter angles from `3` to `177` degrees on both sides of the limit, a cubic with a cusp, a self-intersecting path, widths from `0.01` to `500` units): every outline contour is closed; every sampled point of an offset border lies at distance `w/2` from the centre line within the asset tolerance (distance by brute force over a fine polyline, in the test); no outline point lies farther from the centre line than `miterlimit * w/2` plus the tolerance; and the coverage the reference rasterizer (`WP-SVG-27`) produces at `256 x 256` differs from that of `resvg` by at most `32/255` in any pixel and `2/255` on average. Closed shapes under lines that are as wide as they are, where `resvg` leaves holes, are compared with the distance from a fine polyline.
14. **`AT-SVG-14` (`vector-effect="non-scaling-stroke"` Invariance)**: A non-scaling stroke of width `2` emitted for viewports of `100 x 100`, `1000 x 100` and `100 x 1000` has in each an outline whose sampled points lie `1 px` from the mapped centre line within `1/16 px`. The path record is marked scale-dependent, and a scratch buffer one command too small returns `ScratchFull`.
15. **`AT-SVG-15` (Gradient Lowering)**: Out-of-order gradient stops clamp monotonically. `objectBoundingBox` and `userSpaceOnUse` gradients under a `gradientTransform` with rotation and skew produce the hand-computed `SvgGradientDef` (end points for linear, affine for radial) within `2` asset units. `href` chains inherit attributes and stops, and a cyclic chain renders the fallback. No stops, one stop, coincident end points, `r = 0`, `fr` and a bounding box of zero size each give the result section 3 item 4 names, and each `spreadMethod` is carried through.
16. **`AT-SVG-16` (`<clipPath>`, Isolated `<g opacity>` & Rec. 709 `<mask>`)**: Checked on the record stream, without a renderer. A group with `opacity` and two overlapping children emits a layer (never double-blending overlapping children); a single filled path with `opacity` emits none and carries the alpha in its paint. A `clipPath` of one rectangle emits a clip rectangle, of three `nonzero` paths beside each other one clip path, of mixed rules an alpha mask. A `mask` emits a mask of the kind `mask-type` names, clipped to the mask region. Pushes and pops balance and stay within `max_layer_depth`. `1,200` random drawings of groups inside of each other (clips, opacity, masks, blend modes, `isolation`, pictures that are drawings) look as `resvg` makes them. The luminance weights are exported as the constants `13933`, `46871`, `4732` for the renderers, and they sum to `65,536`.
17. **`AT-SVG-17` (`<text>` & Embedded Raster Hook Integration)**: With a stub text hook that returns a fixed box per character, `text` with `tspan`, `dx`/`dy` and each `text-anchor` produces contours at the hand-computed positions; without a hook, text is skipped and flagged. A base64 PNG, JPEG, WebP and GIF `<image>` is stored encoded with the size `npkimg::probe_image` reports under the shared `SvgBudget`; an image over `max_image_pixels` ends in `BudgetExceeded`, and one with a truncated base64 payload is not rendered. Shaping with real fonts is checked where `npktext-shape` is wired in (`WP-F1I-06` in `npkgui`).
18. **`AT-SVG-18` (Theme Recoloring Without Re-Parse)**: `250` corpus icons are compiled once. Re-emitting all of them with a second `ThemeSlotPalette` into rows of exactly the needed size writes records that differ from the first emit only in their color fields, takes no source bytes and no allocator (the signature has neither), returns `SinkFull` when a row is one record short, and takes less than `1 us` for an icon at `-O2`. (The first plan said `50 us` for all `250`; measured are `90 us`, `0.37 us` for one.)
19. **`AT-SVG-19` (`npkrender-gpu` <-> `npkrender-fb` Parity, Checked Late)**: Needs `npkrender-scene`, `npkrender-fb` and `npkrender-gpu` (with `npkvulkan` and a `lavapipe` ICD), all built after `npksvg`; a runner without them prints a skip line and the gate stays open until `WP-SVG-18` can run. Compiled 250-icon + diagram corpus renders within `PSNR >= 42.0 dB` across the GPU and the CPU backend and against the full-color `resvg` goldens, and `-O0 == -O2` SHA-256 bit-exact per backend. Crispness at fractional scales is `AT-F1I-09` in `npkgui`.
20. **`AT-SVG-20` (`NPKSVGB1` Bundle Integrity)**: `npksvgc` output is byte-identical at `-O0` and `-O2` and for any order of its arguments. A pack round-trips: every asset read back emits the same records as the freshly compiled one. With `verify_checksum` set a flipped bit is refused; a truncated blob is always refused. `10,000` blobs mutated after their checksum was recomputed (fixed seed: offsets, counts, indices, verbs, pushes without pops) are each refused by validation, or load and emit without reaching `failsafe`. A pack made of an asset with variables names those of the pack, and does not depend on the order in which the assets came. Opening a pack with `verify_checksum = false` reads the header and the directory only. The `--emit-npk` module compiles under `npkc --extra-picky=no-wildx`.
21. **`AT-SVG-21` (Vector Hit-Test Accuracy)**: `hit_test_svg` returns the topmost draw node for: points `1/64` unit inside and outside every edge of rectangles and integer-vertex polygons under `NonZero` and `EvenOdd`; the hole and the ring of a stroked circle at `r +- w/2`, displaced by twice the asset tolerance either way; a point inside a shape and outside its clip path (no hit); a point on a shape under a mask (hit); and with `keep_ids` the id of the element or of the `use` that instantiated it. At the pixel centres of a `256 x 256` grid its answer agrees with the reference rasterizer wherever coverage is `0` or full. A viewport or a point with any numbers, up to the largest of `64` bits, ends in an answer.
22. **`AT-SVG-22` (`50,000`-Input Fuzzer Resilience)**: 50k mutated `.svg`/`.svgz` inputs (fixed seed) each end in an asset that passes `validate_svg_asset`, emits and can be searched, or in an error. None reaches `failsafe` (`IntOverflow`, `DivByZero`, `OutOfBounds`, ...), none exceeds `max_arena_bytes`, and none takes longer than `2 s` at `-O2` on the reference machine.
23. **`AT-SVG-23` (Corpus Next to `resvg`)**: Every test drawing of the pinned `resvg` without filters and text, `1,000` icons at `64` and `256` pixels, and the diagrams of `tests/corpus/` without their texts are compiled and drawn by the renderer of `tests/drawing.py`, in colour, and compared with what `resvg` draws of the same file. Icons: at most `32/255` in any pixel and `2/255` on average; the others: a mean below `2/255` and at most `30` pixels, or one in a thousand of a diagram, that are off by more than `40/255`. A drawing that differs on purpose is listed with the reason, and the test fails when one of them no longer differs. Emits at `16`, `32`, `128` and `512 px` carry the same contour offsets.
24. **`AT-SVG-24` (Markers)**: For a polyline with `marker-start`, `marker-mid` and `marker-end`, a closed path, a path with a zero-length segment, and each `orient` and `markerUnits` value, the instantiated marker contours lie at the hand-computed positions. A marker is clipped to its viewport unless `overflow` is `visible`, a marker that references itself is not rendered, and a marker on a `100,000`-vertex path ends in `BudgetExceeded`.
25. **`AT-SVG-25` (Compile and Load Cost, Measured)**: At `-O2` on one core: icons compile at `>= 2,000` icons/s; the largest diagram of the corpus compiles in `< 100 ms`; no corpus file needs more than `8 MiB` of arena; opening a `1,000`-icon pack takes `< 100 us` without the checksum and `< 10 ms` with it; `pack_get` plus emit of one icon takes `< 5 us`. The README has what was measured; the test allows a slower machine as much as these limits, which are at least twice as long.
26. **`AT-SVG-26` (Fixed-Point Kernel Accuracy)**: On the checked-in vectors (`4,096` per function): `sin`, `cos` and `atan2` are within $2^{-29}$; the integer square root is the exact floor; decimal-to-fixed conversion is the correctly rounded value for mantissas of up to `18` digits and within one unit in the last place beyond, including exponents of `+-40` and the forms `5.`, `.5` and `1e-3`; `mul_div_round` equals the exactly rounded quotient. A sweep of `2^20` inputs per function never reaches `failsafe`, and all results are identical at `-O0` and `-O2`.

---

## 7. Live-Verified Phase-0 Nitpick Seed (`npkc --extra-picky=no-wildx` + NIKOS `SAFE`)

Compiled and formally verified live on **2026-12-27**:
- **`npkc --extra-picky=no-wildx`** (`3f8b455` and `2ab8d2c`) -> static zero-libc `-O0` and `-O2` ELFs both exited with **`0`**.
- **NIKOS (`opt SROA` -> `ikos-pp -opt=basic` -> `ikos-analyzer -d=var-pack-dbm-congruence -a=boa -a=dbz -a=nullity -a=prover`)** -> **`116` checks: `73` ok, `43` unreachable, `0` errors, `0` warnings**. This covers the calls the harness makes with fixed arguments, not every input, and NIKOS does not model Nitpick traps such as `IntOverflow`; discharge `npkc --obligations` for those.

```nitpick
// Phase-0 Executable Seed & NIKOS Formal Soundness Harness for npksvg (shaglama/npksvg).
mod:npksvg_seed;

pub fixed int64:SVG_MAX_XML_DEPTH        = 128i64;
pub fixed int64:SVG_MAX_ATTRS_PER_ELEM   = 128i64;   // Defeats CVE-2026-92987 quadratic attribute validation DoS
pub fixed int64:SVG_MAX_EXPANDED_NODES   = 65536i64; // Global <use> DAG expansion cap (defeats vectorcraft#3564 bomb)

// 1. Hardened Zero-DTD, Zero-XInclude, Bounded-Attribute & Global `<use>` Budget Gate.
pub func:check_svg_security_budget = bool(int64:xml_depth, int64:attr_cnt, bool:saw_entity_decl, bool:saw_xi_include, int64:expanded_nodes, int64:svgz_ratio) pure never fails {
    if (saw_entity_decl || saw_xi_include) { pass false; }
    if ((xml_depth < 0i64) || (xml_depth > 128i64)) { pass false; }
    if ((attr_cnt < 0i64) || (attr_cnt > 128i64)) { pass false; }
    if ((expanded_nodes < 0i64) || (expanded_nodes > 65536i64)) { pass false; }
    // `.svgz` gzip bomb cap: reject compression ratios > 100:1
    if ((svgz_ratio < 0i64) || (svgz_ratio > 100i64)) { pass false; }
    pass true;
};

// 2. W3C SVG 2 `stroke-dasharray` / `stroke-dashoffset` Safe Modulo Normalizer.
// Returns `-1` when `pattern_sum_q6 <= 0` (e.g. `stroke-dasharray="0 0"` -> spec mandates treating as `none`, preventing div-by-zero / infinite dash loop!).
pub func:normalize_dash_offset_q6 = int64(int64:pattern_sum_q6, int64:raw_offset_q6, bool:has_negative_entry) pure never fails {
    if (has_negative_entry) { pass (0i64 - 1i64); }
    if (pattern_sum_q6 <= 0i64) { pass (0i64 - 1i64); }
    int64:psum = is (pattern_sum_q6 > 67108864i64) : 67108864i64 : pattern_sum_q6;
    int64:roff = is (raw_offset_q6 < (0i64 - 67108864i64)) : (0i64 - 67108864i64) : (is (raw_offset_q6 > 67108864i64) : 67108864i64 : raw_offset_q6);
    if (roff >= 0i64) {
        pass (roff % psum);
    }
    int64:neg_mag = 0i64 - roff;
    int64:rem = neg_mag % psum;
    if (rem == 0i64) { pass 0i64; }
    pass (psum - rem);
};

// 3. Deterministic Zero-Float `viewBox` `xMidYMid meet` Uniform Scale (`Q16.16`) & Centered Offset (`Q26.6`) Synthesizer.
#[derive(Copy)]
pub struct:ViewBoxMeetQ16 = {
    bool:valid;
    int64:scale_q16;
    int64:tx_q6;
    int64:ty_q6;
};

pub func:compute_viewbox_xmid_ymid_meet = ViewBoxMeetQ16(int64:min_x_q6, int64:min_y_q6, int64:vb_w_q6, int64:vb_h_q6, int64:vp_w_q6, int64:vp_h_q6) pure never fails {
    if (vb_w_q6 <= 0i64) {
        pass ViewBoxMeetQ16{ valid: false, scale_q16: 0i64, tx_q6: 0i64, ty_q6: 0i64 };
    }
    if (vb_h_q6 <= 0i64) {
        pass ViewBoxMeetQ16{ valid: false, scale_q16: 0i64, tx_q6: 0i64, ty_q6: 0i64 };
    }
    if ((vp_w_q6 <= 0i64) || (vp_h_q6 <= 0i64)) {
        pass ViewBoxMeetQ16{ valid: false, scale_q16: 0i64, tx_q6: 0i64, ty_q6: 0i64 };
    }
    int64:bw = is (vb_w_q6 > 16777216i64) : 16777216i64 : vb_w_q6;
    int64:bh = is (vb_h_q6 > 16777216i64) : 16777216i64 : vb_h_q6;
    int64:pw = is (vp_w_q6 > 16777216i64) : 16777216i64 : vp_w_q6;
    int64:ph = is (vp_h_q6 > 16777216i64) : 16777216i64 : vp_h_q6;
    int64:mx = is (min_x_q6 < (0i64 - 16777216i64)) : (0i64 - 16777216i64) : (is (min_x_q6 > 16777216i64) : 16777216i64 : min_x_q6);
    int64:my = is (min_y_q6 < (0i64 - 16777216i64)) : (0i64 - 16777216i64) : (is (min_y_q6 > 16777216i64) : 16777216i64 : min_y_q6);

    int64:sx_q16 = (pw * 65536i64) / bw;
    int64:sy_q16 = (ph * 65536i64) / bh;
    int64:s_q16 = is (sx_q16 < sy_q16) : sx_q16 : sy_q16;
    // A sliver of a viewBox (`1/64 px` wide under a huge viewport) asks for a scale near 2^40, and `min_x * scale` would overflow.
    // Beyond 65536x (`2^32` in Q16) the element is not renderable: report it invalid, which draws nothing.
    if (s_q16 > 4294967296i64) {
        pass ViewBoxMeetQ16{ valid: false, scale_q16: 0i64, tx_q6: 0i64, ty_q6: 0i64 };
    }

    int64:scaled_w_q6 = (bw * s_q16) >> 16i64;
    int64:scaled_h_q6 = (bh * s_q16) >> 16i64;
    int64:min_x_scaled = (mx * s_q16) >> 16i64;
    int64:min_y_scaled = (my * s_q16) >> 16i64;

    int64:tx = ((pw - scaled_w_q6) / 2i64) - min_x_scaled;
    int64:ty = ((ph - scaled_h_q6) / 2i64) - min_y_scaled;
    pass ViewBoxMeetQ16{ valid: true, scale_q16: s_q16, tx_q6: tx, ty_q6: ty };
};

pub func:nikos_proof_harness = int32() never fails {
    // 1. Security budget accepts clean icon, rejects `<!ENTITY>`, `<xi:include>`, >128 attrs, and >65536 `<use>` nodes
    if (!(raw check_svg_security_budget(12i64, 8i64, false, false, 120i64, 4i64))) { pass 1i32; }
    if (raw check_svg_security_budget(12i64, 8i64, true, false, 120i64, 4i64)) { pass 2i32; }
    if (raw check_svg_security_budget(12i64, 200i64, false, false, 120i64, 4i64)) { pass 3i32; }
    if (raw check_svg_security_budget(12i64, 8i64, false, false, 70000i64, 4i64)) { pass 4i32; }

    // 2. Dash normalizer: `dasharray="0 0"` -> `-1` (none); negative `-25` mod `100` -> `+75`
    if ((raw normalize_dash_offset_q6(0i64, 10i64, false)) != (0i64 - 1i64)) { pass 5i32; }
    if ((raw normalize_dash_offset_q6(100i64, 0i64 - 25i64, false)) != 75i64) { pass 6i32; }

    // 3. 24x24 (`1536x1536 Q26.6`) icon fitted into 48x96 (`3072x6144 Q26.6`) viewport -> scale = 2.0 (`131072 Q16.16`), tx = 0, ty = 24px (`1536 Q26.6`)
    ViewBoxMeetQ16:vb = raw compute_viewbox_xmid_ymid_meet(0i64, 0i64, 1536i64, 1536i64, 3072i64, 6144i64);
    if ((!vb.valid) || (vb.scale_q16 != 131072i64) || (vb.tx_q6 != 0i64) || (vb.ty_q6 != 1536i64)) { pass 7i32; }
    // Hostile sliver viewBox at a far origin answers `valid: false` instead of trapping
    ViewBoxMeetQ16:sliver = raw compute_viewbox_xmid_ymid_meet(16777216i64, 16777216i64, 1i64, 1i64, 16777216i64, 16777216i64);
    if (sliver.valid) { pass 8i32; }

    pass 0i32;
};

func:main = int32(cstring[]:argv) {
    if (argv.len < 0i64) { exit 2i32; }
    exit (raw nikos_proof_harness());
};

// Exit codes: nitpick-libs/PLAYBOOK.md section 3 (DriverLeak = 103 is this stack's own; the PLAYBOOK assigns none).
func:failsafe = int32(Error:e) {
    pick (e) {
        (OutOfBounds)       { exit 94i32; },
        (IntOverflow)       { exit 93i32; },
        (DivByZero)         { exit 97i32; },
        (DivOverflow)       { exit 98i32; },
        (ShiftRange)        { exit 115i32; },
        (LimitViolated)     { exit 109i32; },
        (DecreasesViolated) { exit 108i32; },
        (HeapOom)           { exit 92i32; },
        (HeapBadRequest)    { exit 91i32; },
        (StackExhausted)    { exit 106i32; },
        (MachineFault)      { exit 107i32; },
        (Unreachable)       { exit 95i32; },
        (WildLeak)          { exit 96i32; },
        (DriverLeak)        { exit 103i32; },
        (*)                 { exit 99i32; }
    }
    exit 9i32;
};
```
