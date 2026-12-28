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

Following the proven two-stage separation pioneered by **`usvg` / `resvg` (`0.51`, Dec 2026)** ([linebender/resvg](https://github.com/linebender/resvg)), **Linebender `vello_svg` (`0.12`, Dec 2026)** ([linebender/vello_svg](https://github.com/linebender/vello_svg)), and **ThorVG `1.1` (Jul 2026)** ([ThorVG v1.1](https://www.thorvg.org/post/thorvg-v1-1-rising-the-standard)), `npksvg` does **not** rasterize pixels itself and does **not** expose a mutable general-purpose XML DOM. Instead, `npksvg` compiles untrusted `.svg` or `.svgz` bytes once into an immutable, pointer-free, pre-normalized **`CompiledSvgAsset`** arena containing:

1. **Closed Filled Vector Contours (`SvgContourCmd[]`, fixed point)**: Every `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`, `<path>` (including W3C Appendix B.2.4 elliptical arcs `A/a`), and every stroked contour (expanded ahead of time with `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins, and `stroke-dasharray` dashing) lowers into closed outlines of `MoveTo`, `LineTo`, `QuadTo` and `Close` in one asset coordinate space (section 3 item 5). `npksvg` stops there. It does not build Slug curve-and-band blobs or sparse strips: those encoders belong to `npkrender-scene` and `npkrender-fb`, which are built after `npksvg` and cache their own artifact per path. What `npksvg` hands over is the record stream of `PORT-SVG-10`, in which a path record refers to its contour commands by offset, so that:
   - a renderer can key its cached path artifact on `(asset key, path index)` and reuse it for every theme, and at every scale its own encoding allows, and
   - the replay layer in `npkgui` (`WP-F1I-06`) is the one place that maps asset coordinates to `npkrender-scene` `PathSegQ6`.
2. **Parameterized Theme Color Slots (`SvgPaintSlot`)**: Every paint, gradient stop and `color` value that is `currentColor` or `var(--name, fallback)` compiles into an entry of the asset's slot table instead of a color.
   - `SvgPaintSlot { kind, rgba, var_index, fallback }`, with `kind` one of `Literal` (`0`, uses `rgba`), `CurrentColor` (`1`), `ThemeVar` (`2`) or `None` (`3`, paints nothing). The first three numbers are the ones the `npkgui` Wave `F1` seed uses. `var_index` points into the asset's table of interned variable names, at most `64` per asset. `fallback` is the index of an earlier slot, used when the host leaves the variable unbound; because it always points to a lower index a chain cannot loop, and a chain longer than `8` is refused at compile time.
   - Any custom property name is accepted, not only `--npk-fg` and `--npk-accent`. The host binds names to colors once per theme with `bind_svg_theme` (`PORT-SVG-10`), which fills a `ThemeSlotPalette`: `current_color`, plus one color and one bound bit per variable index. A pack built by `npksvgc` shares one name table, so a thousand icons bind once.
   - `currentColor` is a slot only where it would inherit from outside the document. A `color` property set inside the document resolves at compile time, to a literal or to another slot.
   - A variable with no binding and no fallback behaves as CSS says for a value that is invalid at computed-value time: the property takes its inherited value, or its initial value if it does not inherit. The compiler stores that value as the fallback slot.
   - A custom property declared inside the document (`--x: red`) is not evaluated in the first release: `var(--x)` always asks the host, so such a document gets its fallbacks, and the asset's feature word says so (section 3 item 12).
   - Changing the theme parses no XML, expands no stroke and allocates nothing: the host rebinds the palette and calls `emit_compiled_svg_to_scene` again, which writes one record per draw node. The path records carry the same contour offsets as before, so renderer path caches stay valid. This is what the earlier wording `O(1)` stood for; the cost is linear in the draw nodes of the icons that are redrawn and does not depend on the size of their source or of their geometry.

---

## 2. Hardened Security Model: Seven Real XML/SVG CVEs Neutralized by Design

SVG parsers historically represent one of the highest-CVE attack surfaces in desktop and browser stacks because linking `libxml2` or allowing unbounded `<use>` graphs turns tiny 1 KB icons into multi-gigabyte bombs or arbitrary file readers:

| CVE / Incident | Affected Engine | Root Cause & Attack Payload | How `npksvg` Eliminates It by Construction |
| :--- | :--- | :--- | :--- |
| **`CVE-2026-96889`** *(RUSTSEC-2026-0305, unverified id)* & **`CVE-2026-114111`** | `librsvg` / `sharp` (`libxml2`) | Heap Use-After-Free (`CWE-416`) when nested `<xi:include>` elements redeclare duplicate XML entities ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-96889/)). | Zero C `libxml2`; `<!ENTITY>` and `<xi:include>` are unconditionally rejected at token level (`ESvgForbiddenXmlConstruct`). |
| **`CVE-2026-92987`** *(CVSS 8.7)* | `roxmltree <= 0.21.1` | Quadratic $O(N^2)$ attribute/namespace duplicate scan with no per-element attribute cap ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-92987)). | `npksvg` enforces `max_attrs_per_elem <= 128` (`check_svg_security_budget`, proven `SAFE` in Section 7!) and finds duplicate attributes by sorting the element's at most `128` `(namespace, local name)` pairs: `O(n log n)` per element, with no hash and no seed, so the result is deterministic. |
| **`CVE-2026-29074`** & **`CVE-2013-1664`** | `svgo` / XML DTD parsers | 811-byte SVG recursive `<!DOCTYPE [ <!ENTITY ...> ]>` Billion Laughs OOM crash ([GHSA-xpqw-6gx7-v673](https://github.com/advisories/GHSA-xpqw-6gx7-v673), unverified id). | `npksvg` allows **only** the 5 built-in XML entities (`&lt;`, `&gt;`, `&amp;`, `&apos;`, `&quot;`) and validated Unicode scalar references (`&#...;` / `&#x...;`). A `<!DOCTYPE>` without an internal subset is skipped and its external DTD is never fetched; one with an internal subset is rejected (`ESvgForbiddenXmlConstruct`). |
| **`CVE-2026-45729`** | ThorVG `< 1.0.5` | Null-pointer dereference (`CWE-476`) on 6-byte truncated/malformed SVG input ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-45729/)). | Zero nullable raw pointers (`--extra-picky=no-wildx` arena indices + typed `Result` errors on truncated inputs). |
| **`CVE-2023-38633`** | `librsvg` | URL parser disagreement (`canonicalize` vs `Gio`) allowing `/etc/passwd` local file exfiltration ([Canva Engineering](https://www.canva.dev/blog/engineering/when-url-parsers-disagree-cve-2023-38633/)). | **Strict Sans-I/O Isolation**: `npksvg` performs **zero filesystem or network I/O**! External `href="file://..."` / `http://...` references are rejected unless resolved explicitly by a caller-supplied `AssetResolver` callback. |
| **ThorVG `#4244` & `vectorcraft#3564` *(unverified id)* (`<use>` DAG Bombs & Cycles)** | Pure-SVG `<use>` / `<image>` expanders | 30 levels of doubled `<use href="#gN"/>` ask for $2^{30}$ nodes without any `<!ENTITY>`; a cyclic `<use>` looped forever in ThorVG; and where caps are counted per document, `<use>` copies of base64 `data:image/svg+xml` `<image>` tags nested two deep multiply past every one of them (the class the unverified report describes; `WP-SVG-19` writes its own reproducer). | **Single Global `SvgBudget`** shared across `<use>`, `<symbol>`, `<marker>`, `<clipPath>`, `<mask>` and nested `data:` `<image>` sub-documents: `max_use_depth <= 32`, cycle rejection on the stack of ids being expanded, and `max_expanded_nodes <= 65,536` / `max_contour_cmds <= 262,144`! |
| **`.svgz` Gzip Bomb & `stroke-dasharray="0 0"` Hang** | SVGZ loaders & dashers | 10 KB `.svgz` inflating to 4 GB; zero-sum `dasharray="0 0"` causing `offset % 0` or infinite `0`-advance loop. | `npkcompress::gzip_decompress` gated by `max_input_bytes <= 16 MiB` of output and `max_ratio <= 100:1` (tested once `64 KiB` has been produced, the rule `npkcompress` uses); `normalize_dash_offset_q6` returns `-1` (`none`) whenever `sum <= 0`! |

Of the identifiers above, `CVE-2026-96889`, `CVE-2026-114111`, `CVE-2026-92987`, `CVE-2026-29074`, `CVE-2026-45729` and `thorvg/thorvg#4244` were checked against their public records on 2026-12-27 and say what the table says; `CVE-2023-38633` and `CVE-2013-1664` are long published. `RUSTSEC-2026-0305`, `GHSA-xpqw-6gx7-v673` and `vectorcraft#3564` could not be confirmed and are marked. No requirement rests on an identifier: each gate of section 6 names the class of fault and the input the team writes to reproduce it.

`SvgBudget` is one object, created per `compile_svg_bytes` call and passed to every stage, including the compile of a nested `data:image/svg+xml` document. Exceeding a limit ends the compile with `ESvgBudgetExceeded` and the byte offset reached; nothing partial is returned.

| Limit | Default | What is charged |
| :--- | :--- | :--- |
| `max_input_bytes` | `16 MiB` | The UTF-8 text, after gunzip. |
| `max_xml_depth` | `128` | Open elements. |
| `max_attrs_per_elem` | `128` | Attributes of one element. |
| `max_xml_nodes` | `262,144` | Elements and text nodes kept in the arena. |
| `max_use_depth` | `32` | Nested references of every kind: `use`, `clip-path`, `mask`, `marker`, gradient `href`, nested SVG image. |
| `max_expanded_nodes` | `65,536` | Nodes of the resolved tree, counted after `use`, `symbol` and `marker` instantiation. |
| `max_contour_cmds` | `262,144` | Contour commands of the asset, including arc pieces, dash pieces, joins, caps and glyph outlines. |
| `max_style_ops` | `16,777,216` | One per (element, compound selector) test of the cascade. A stylesheet may hold at most `4,096` rules. |
| `max_layer_depth` | `32` | Nested layers (group opacity, masks, general clips). |
| `max_image_pixels` | `16,777,216` | Sum of `width x height` of embedded raster images, as `npkimg::probe_image` reports them, before any decode. |
| `max_arena_bytes` | `64 MiB` | Every allocation of the compile. `SvgCompileStats.arena_peak_bytes` reports the high-water mark. |

Every reference, whatever its kind, goes through one resolver that keeps the stack of ids being expanded (at most `max_use_depth` entries). A reference to an id on that stack is a cycle, and the referencing element is not rendered, which is what SVG prescribes for an invalid reference. Ids are looked up in a table sorted by id, not in a hash map, so no input can choose colliding keys. Work that the input size does not bound is bounded by a counter: the cascade by `max_style_ops`, instantiation by `max_expanded_nodes`, dashing and stroking by `max_contour_cmds`.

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
   - Solve center `(cx, cy)` and angular span $(\theta_1, \Delta\theta)$, split into $n = \lceil |\Delta\theta| / (\pi/4) \rceil \in [1, 8]$ sub-arcs of angle $\delta = \Delta\theta / n$, and emit cubic segments using $k = \frac{4}{3}\tan(\delta / 4)$. A cubic that spans at most 45 degrees leaves the ellipse by at most $4.3 \cdot 10^{-6}$ of the larger radius. If that is more than half the local tolerance of item 5 (an arc much larger than the view box), every piece is halved, which divides the error by `64`, until it is not. The split at 90 degrees this section used to prescribe is off by $2.7 \cdot 10^{-4}$ of the radius, `0.28 px` on a circle of radius `1,024 px`, with no bound stated. The cubics are reduced to quadratics with all other cubics (item 5).
   - All of it is integer arithmetic from `PORT-SVG-14`: `sin` and `cos` of $\phi$ and of the piece angles and `atan2` for $\theta_1$ and $\Delta\theta$ by CORDIC on `int64` (`60` fractional bits inside, `40` iterations, results with `30` fractional bits and an error below $2^{-29}$), square roots by integer Newton iteration, products in `int128`.
3. **Deterministic Closed-Contour Stroke Expansion (fixed point)**:
   - Applies dashing first in local user space (resetting phase per subpath, duplicating odd-length `dasharray` lists per SVG 2 §13.5.6, bypassing when `normalize_dash_offset_q6 == -1`), then builds the two offset borders at $\pm w/2$, joins (`bevel`, `round` arc, `miter` falling back to `bevel` when $1 / \sin(\theta/2) > \text{miterlimit}$ clamped to `[1, 64]`, and `miter-clip`), and caps (`butt`, `square`, `round`). A `miterlimit` below `1` is invalid and the default `4` applies; the upper clamp at `64` is a stated deviation, since SVG sets no upper limit. `stroke-linejoin: arcs` falls back to `miter`, as SVG 2 allows.
   - Method. `kurbo`'s offset fitting is written for `f64` and does not carry over to a library without floats. The expander follows the structure of FreeType's `ftstroke.c`, which has always been all-integer: each curve is subdivided until its turning angle is at most 30 degrees and the estimate below holds; the end points of a piece move along their unit normals and its control point moves to the intersection of the two offset tangents; round joins and caps are arcs built as in item 2; the left and right borders are emitted as closed contours that the renderer fills `NonZero`. Where the outline overlaps itself at a tight curve the `NonZero` rule covers it; nothing is removed geometrically.
   - Error. For a piece with turning angle $\theta$ the offset border leaves the true parallel curve by about $\frac{w}{2} \cdot \frac{(\theta/2)^4}{8}$; pieces are halved until twice that is within the local tolerance. `AT-SVG-13` measures the result and does not rely on the estimate.
   - Arc length for dashing is 5-point Gauss-Legendre applied to the same 30-degree pieces, and a dash boundary inside a piece is found by bisection on the parameter. `pathLength` rescales the dash array and the offset. Every dash piece is charged to `max_contour_cmds`, which is what stops a `0.001`-unit dash on a long path. The dasher works with the `16` fractional bits of local space; `normalize_dash_offset_q6` of the seed states its rule (a zero or negative sum means no dashing, offsets wrap into `[0, sum)`) on `Q26.6` values and stays the tested contract of that rule.
   - The stroke is expanded in the element's user space and the outline is then mapped by the CTM, so a skewed or non-uniformly scaled stroke is correct. `vector-effect="non-scaling-stroke"` is the exception: its width is in viewport pixels, so it cannot be expanded at compile time. The asset stores the centre line and the stroke style, and `emit_compiled_svg_to_scene` expands it for the scale of that call into the caller's scratch buffer (`ESvgScratchFull` when the buffer is too small). Such a path record is marked scale-dependent, so a renderer does not reuse its artifact at another scale.
4. **`viewBox`, Gradients, `<clipPath>`, Group Opacity & `<mask>`**:
   - `compute_viewbox_matrix` synthesizes exact `none` or `xMin|xMid|xMax` $\times$ `YMin|YMid|YMax` $\times$ `meet|slice` affine matrices in `Q16.16`. A `viewBox` that needs a scale above `65536x` is reported invalid and draws nothing, and so does one with a zero or negative width or height. The same function places nested `<svg>`, `<symbol>` and `<marker>` viewports; each clips to its viewport unless `overflow` is `visible`.
   - `<linearGradient>` and `<radialGradient>`: `gradientUnits` (`objectBoundingBox` composes `[bb_w, 0, 0, bb_h, bb_x, bb_y] * gradientTransform`; a box with zero width or height makes the paint invalid, so its fallback color or `none` applies), `spreadMethod` (`pad`, `reflect`, `repeat`), stops with `stop-color` (which may be a paint slot) and `stop-opacity`, offsets clamped to `[0, 1]` and then made monotonic (`stop[i] = max(stop[i], stop[i-1])`), and single-inheritance `href="#gradBase"` chains with cycle detection that inherit attributes and, when the referencing gradient has none, stops. No stops paints nothing; one stop, coincident end points or `r = 0` paint the last stop's color.
   - A linear gradient under any affine transform is still a linear gradient, so `SvgGradientDef` stores its two end points already in asset space, the second one corrected so that the color lines keep their direction under skew. A radial gradient under a non-uniform transform is an ellipse, so `SvgGradientDef` stores `cx, cy, r, fx, fy` in gradient space together with the gradient-to-asset affine. A focal point outside the circle is moved onto it (the SVG 1.1 rule); `fr` is read as `0` and flagged. Stops are sRGB and not premultiplied, which is how SVG interpolates them. The caller maps `SvgGradientDef` to `npkrender-scene::PaintSpec`.
   - `clip-path` lowers to the cheapest form that is exact. A rectangle that stays axis-aligned becomes a clip-rectangle record. Children that all use `clip-rule: nonzero` are concatenated into one path filled `NonZero`, which is their union. A single child keeps its own rule. Anything else (several children with mixed rules, a `clip-path` on the `<clipPath>` or on one of its children) becomes an alpha mask. `clipPathUnits="objectBoundingBox"` uses the bounding-box matrix above. Strokes of clip children are ignored, as SVG requires.
   - `opacity` on an element that paints exactly one thing (one fill or one stroke, no children) multiplies that paint's alpha. Everything else gets an isolated layer with that opacity, so overlapping children are not blended twice. `fill-opacity` and `stroke-opacity` always multiply the paint.
   - `<mask>` converts RGB+A mask layers to alpha: unpremultiply, take the RGB values in the mask's `color-interpolation` space (sRGB-encoded as they are by default, linearised only for `linearRGB`), then multiply the mask alpha by the Rec. 709-weighted luminance $L = (13933 \cdot R + 46871 \cdot G + 4732 \cdot B) \gg 16$ (`0.2126, 0.7152, 0.0722` in `Q16.16`!). `npksvg` rasterizes nothing, so this formula is a contract for whoever composites: the record stream carries a mask marked `Luminance` or `Alpha` (`mask-type`), and the renderer multiplies the content layer by it. The weights are linear, so the luminance of the premultiplied channels already equals luminance times alpha, and the default sRGB case needs no unpremultiply. `maskUnits`, `maskContentUnits` and the mask's `x, y, width, height` (default `-10%, -10%, 120%, 120%` of the bounding box) become a clip rectangle on the mask.
5. **Fixed-Point Coordinate Model**:
   - No `flt32` or `flt64` appears under `src/`. Numbers go from decimal text to fixed point by integer arithmetic: up to `18` significant digits are kept in an `int64` mantissa with a decimal exponent (clamped to `+-9999` while parsing), and the result is `round(m * 10^e * 2^16)` computed in `int128`. With `18` digits or fewer this is the correctly rounded value.
   - Local space. An element's own coordinates and lengths are `int64` with `16` fractional bits. Magnitudes up to $2^{31}$ user units are accepted, which covers drawings that use coordinates in the tens of thousands (traced bitmaps) as well as sub-unit icon grids. A larger number is an error in its attribute: for path data the error rule of item 1 applies, any other attribute is ignored.
   - Compile-time transforms are `AffineQ32`: six `int64` with `32` fractional bits, composed and applied through `int128` products rounded to nearest. `AffineQ16` is too coarse here: `scale(0.01)` in `Q16.16` is off by `5.5e-4`, half a pixel across a `1,000 px` drawing. `rotate`, `skewX` and `skewY` take `sin`, `cos` and `tan` from `PORT-SVG-14`. A matrix with a zero determinant, or with an entry beyond $2^{31}$, disables rendering of its element, as SVG prescribes for a non-invertible transform.
   - Asset space. Every transform (`transform` attributes, nested viewports, `use` offsets) is applied at compile time. The asset stores `int32` coordinates relative to the minimum corner of the root view box, scaled by a power of two `2^shift` (signed, in the header) chosen so that the larger side of the view box spans between $2^{25}$ and $2^{26}$ units. Precision is therefore the same for a `24`-unit icon and a `20,000`-unit drawing, and the scaling is exact.
   - Guard box. Geometry is clipped at compile time to the view box grown by `15` times its larger side in every direction, which is what `int32` holds. Contours are clipped as closed polygons (Sutherland-Hodgman, which preserves winding numbers inside the box); a curve that crosses the box is flattened first. A `meet` viewport more than `31` times wider than tall, or the reverse, would show the cut; nothing else can.
   - Tolerance. `SvgCompileOptions.max_render_extent_px` (default `4,096`) is the largest size in pixels at which the larger view-box side will be drawn. The asset tolerance is `1/16 px` at that size, `512` asset units or more at the default. The local tolerance of an element is the asset tolerance divided by an upper bound of its CTM's scale. Arc pieces, stroke offsets, dash boundaries and the cubic-to-quadratic reduction each stay within half of it.
   - Cubic-to-quadratic reduction. A cubic is cut into `n` equal parameter pieces, and each piece becomes the quadratic with the same end points whose control point is $(3P_1 + 3P_2 - P_0 - P_3)/4$ of the piece. The error is at most $\frac{\sqrt{3}}{36\,n^3}\,|P_3 - 3P_2 + 3P_1 - P_0|$ (the maximum of $|t(t - \frac{1}{2})(t - 1)|$ is $\sqrt{3}/36$), and `n` is the smallest value that puts it within half the tolerance, found by an integer comparison.
   - Emit. `emit_compiled_svg_to_scene` computes the view-box matrix of item 4 for the caller's viewport with the view box expressed in normalised units (asset units divided by $2^{17}$, so its larger side is between `256` and `512`) and passes it with the records. Mapping an asset coordinate to `Q26.6` pixels is one `int64` multiply by `scale_q16`, a rounding shift by `27` and an add. Every asset is thereby inside the range for which `AT-SVG-11` bounds the matrix error at `2/64 px`, whatever unit its document uses.
6. **Units & Percentages**:
   - `px` is one user unit; `in` is `96`, `cm` is `96/2.54`, `mm` is `96/25.4`, `pt` is `4/3`, `pc` is `16`, `em` is the computed `font-size` (initially `16`), `ex` is half an `em`. Other units (`rem`, `vw`, `vh`, `ch`) make the value invalid.
   - A percentage refers to the nearest viewport: its width for `x`, `width`, `cx`, `rx` and their like, its height for the `y` family, and $\sqrt{(w^2 + h^2)/2}$ for `r` and `stroke-width`.
   - The root element's `width` and `height` give the intrinsic size. One that is missing or a percentage comes from the view box; a missing view box is `0 0 width height`; with all three missing the viewport is `300 x 150`. The asset exposes the intrinsic size, the view box and `preserveAspectRatio`, which is what `npkgui::Icon` needs for layout.
7. **Styling: the CSS That Is Supported**:
   - Sources, in cascade order: presentation attributes (specificity `0`), the rules of every `<style>` element (`type` absent or `text/css`) by specificity and then by position, and the `style` attribute. `!important` is honoured. Inheritance follows the SVG property table.
   - Selectors: type, universal, class and id selectors, compounds of them (`rect.a.b#c`), the descendant and child combinators, and comma lists. The scoped stylesheets that diagram tools write (`#d .node rect { ... }`) need exactly this much. A complex selector that uses anything else (sibling combinators, attribute selectors, pseudo-classes, pseudo-elements) matches nothing, and the other selectors of its list still apply. `@`-rules are skipped as blocks, and `@import` is never fetched. Rules are indexed by the id, class or type of their last compound, and a candidate is matched by filling a table over (compound, ancestor), so matching never backtracks.
   - Properties: `color`, `display`, `visibility`, `opacity`, `fill`, `fill-opacity`, `fill-rule`, `stroke`, `stroke-width`, `stroke-linecap`, `stroke-linejoin`, `stroke-miterlimit`, `stroke-dasharray`, `stroke-dashoffset`, `stroke-opacity`, `paint-order`, `vector-effect`, `clip-path`, `clip-rule`, `mask`, `mask-type`, `marker`, `marker-start`, `marker-mid`, `marker-end`, `stop-color`, `stop-opacity`, `overflow`, `font-family`, `font-size`, `font-weight`, `font-style`, `text-anchor`. A paint is `none`, a color, `currentColor`, `var(--name[, fallback])`, or `url(#id)` with an optional fallback. An unknown property or an invalid value is ignored, one declaration at a time.
   - Colors: the 148 named colors, `transparent`, `#rgb`, `#rgba`, `#rrggbb`, `#rrggbbaa`, and `rgb()`/`rgba()` and `hsl()`/`hsla()` in the comma and the space syntax with numbers or percentages. `color()`, `lab()`, `oklch()`, `color-mix()` and system colors are invalid values.
   - `var()` is accepted where a color or a paint is expected and must be the whole value.
8. **XML: What Is Read, Skipped and Refused**:
   - Encodings: UTF-8 with or without a byte-order mark; `encoding="ISO-8859-1"` is transcoded, since some older exporters declare it; UTF-16, UTF-32 and anything else is `ESvgUnsupportedEncoding`. Invalid UTF-8, a NUL, or a control character that XML 1.0 forbids is `ESvgXmlMalformed`.
   - Skipped: the XML declaration, comments, processing instructions (an `xml-stylesheet` is never fetched), and a `<!DOCTYPE>` without an internal subset, which many exporters still write. `CDATA` sections are text; stylesheets are often wrapped in one. Line ends and attribute white space are normalised as XML 1.0 requires.
   - Refused with `ESvgForbiddenXmlConstruct`: an internal DTD subset, any `<!ENTITY>`, and `<xi:include>`. A file that defines entities in its internal subset (some Adobe Illustrator exports do) is therefore refused, not rendered wrongly.
   - Well-formedness is enforced with no recovery: mismatched or unclosed tags, unquoted or duplicate attributes, an unbound namespace prefix, or content after the root element is `ESvgXmlMalformed` with a byte offset.
   - Namespaces are resolved. The root must be `svg` in `http://www.w3.org/2000/svg` (`ESvgNotSvg` otherwise). Elements in other namespaces (editor data such as `sodipodi:namedview`, RDF metadata) are skipped with their subtrees. Attributes are read without a prefix, plus `xlink:href` (`href` wins when both are present), `xml:space` and `xml:lang`.
9. **Structure, References & Conditional Content**:
   - `svg` (also nested), `g`, `defs`, `symbol`, `use`, `a` (as a group) and `switch`. `title`, `desc` and `metadata` are skipped.
   - `use` instantiates its target as if the target were the child of a group that carries the `use` element's transform followed by `translate(x, y)`; properties inherit from the `use`, not from the target's own parent. `width` and `height` on the `use` size a `symbol` or nested `svg` target. Only same-document references (`#id`) resolve: `use href="other.svg#id"` is never fetched and renders nothing.
   - `switch` renders its first direct child whose tests pass: `requiredExtensions` with any value fails, and `systemLanguage` is compared with `SvgCompileOptions.lang` (default `en`). An export that pairs a `foreignObject` with a plain `text` fallback therefore shows the fallback.
   - `display: none` removes an element and its subtree from rendering but not from being referenced. `visibility: hidden` suppresses the painting of the element itself.
   - `SvgCompileOptions.root_id` compiles the subtree of one element only. OpenType `SVG ` glyph documents need this (`npkrender-scene` colour glyphs); their `var(--colorN)` palette references are ordinary theme variables.
10. **Markers (`WP-SVG-28`)**:
   - `marker-start`, `marker-mid`, `marker-end` and the `marker` shorthand on `path`, `line`, `polyline` and `polygon`. A marker is instantiated at each vertex like a `use`, with `refX`, `refY`, `markerWidth` and `markerHeight` (default `3`), `markerUnits` (`strokeWidth` or `userSpaceOnUse`), `viewBox` with `preserveAspectRatio`, `orient` (`auto`, `auto-start-reverse`, or an angle), and a clip to the marker viewport unless `overflow` is `visible`.
   - Directions come from the segment tangents. `auto` at an interior vertex uses the bisector of the incoming and outgoing directions, computed from normalised vectors, so no angle is formed.
   - Each instance is charged to `max_expanded_nodes`, which bounds a marker on a path with a hundred thousand vertices. Arrowheads in diagrams are the reason markers are in the first release.
11. **Text & Images (the Hooks of `PORT-SVG-11`)**:
   - `text` and `tspan` with `x`, `y`, `dx`, `dy` (the first value of a list), `text-anchor`, the font properties of item 7, and `xml:space`. `npksvg` collapses white space, splits the content into runs of one style, and asks the hook for the outline and the advance of each run; it positions the runs, applies `text-anchor`, and treats the returned contours like any path (fill, stroke, clip). The hook is a `dyn SvgTextHook` object, because Nitpick has no closures; `npkgui` implements it over `npktext-shape`. Without a hook, text is not rendered and the feature word says so. `textPath`, vertical writing, per-glyph coordinate lists and `textLength` are not supported.
   - `image` with a `data:` URI: `npksvg` decodes the base64, calls `npkimg::probe_image` for the format and the size, charges `max_image_pixels`, and stores the encoded bytes in the asset. The consumer decodes the pixels when it draws, so a compiled icon pack carries no decoded bitmap. PNG, JPEG and WebP are accepted. A `data:image/svg+xml` image is compiled by a nested call that shares the budget and counts one level of `max_use_depth`; its draw nodes are placed in the image's viewport under a clip.
   - Any other `href` goes to `SvgImageHook.resolve_href`. The default hook resolves nothing, and `npksvg` itself opens no file and no socket.
12. **Not Rendered in the First Release, and What Happens Instead**:
   - The compile does not fail because of anything in this item. It sets a bit in `CompiledSvgAsset.unsupported_features`, so a caller can warn or hand the file to another viewer.
   - `filter`: the element is drawn without the filter. A drop shadow disappears; the shape stays.
   - `pattern` paint: the paint's fallback color if it has one, else `none`.
   - `foreignObject`: skipped. A diagram tool that puts its labels in HTML loses them; the same tools can be told to emit `text`.
   - Animation elements (`animate`, `set`, `animateTransform`, `animateMotion`) and `script`: skipped; the static document is rendered.
   - `mix-blend-mode`, `isolation`, `transform` as a CSS property, `color-interpolation: linearRGB` on gradients, radial `fr`, custom properties declared in the document, SVG fonts and `textPath`: ignored as their items say.

---

## 4. Repository Layout & Frozen 14-Port Contract (`PORT-SVG-01..14`)

Aligning directly with `research/`, `roadmap/`, and `src/` in `shaglama/npksvg` (`2afffbb`):

```
npksvg/
├── LICENSE                                  # Existing Apache-2.0 (commit 2afffbb)
├── README.md                                # Bomb-immune SVG/SVGZ compiler, theme slots & npkrender-scene integration
├── nitpick.toml                             # Pure Nitpick (--extra-picky=no-wildx); depends on npkcompress and npkimg (npktext-shape reaches it only through SvgExternalHooks)
├── research/
│   └── NPKSVG-MASTER-BLUEPRINT.md           # This master blueprint
├── roadmap/
│   ├── MILESTONES.md                        # Track A..E checklist, CVE regression suite & W3C SVG 2 conformance log
│   └── PERF-BASELINE.md                     # WP-SVG-29: reference machine and the recorded figures of AT-SVG-18 and AT-SVG-25
├── scripts/
│   ├── build.sh                             # npkc --extra-picky=no-wildx static builder; scans src/ for float types and I/O imports
│   ├── verify_seed.sh                       # Phase-0 seed -O0/-O2 parity + NIKOS SAFE gate
│   ├── gen_fixed_math_vectors.py            # WP-SVG-30: writes tests/golden/fixed_math_vectors.npk from exact rational arithmetic (run by a developer, output checked in)
│   ├── gen_resvg_goldens.sh                 # WP-SVG-27: writes tests/golden/silhouettes_*.npk with a pinned resvg (run by a developer, output checked in)
│   └── run_resvg_corpus.sh                  # WP-SVG-18, late: renders the corpus on both renderers; prints a skip line when they are not built
├── src/
│   ├── contracts/
│   │   ├── svg_types.npk                    # PORT-SVG-01: SvgAssetId, SvgBudget, SvgCompileOptions, AffineQ32, AffineQ16, ViewBoxSpec, PreserveAspect, SvgPaintSlot, ResolvedSvgTree, ESvg* errors
│   │   └── compiled_ir.npk                  # PORT-SVG-02: Pointer-free CompiledSvgAsset (one buffer of 32-bit words) and its accessors, SvgDrawNode (FilledPath, ClipGroup, MaskGroup, RasterImage), SvgContourCmd
│   ├── xml/
│   │   ├── svgz_inflate.npk                 # PORT-SVG-03: 0x1F 0x8B gzip sniffer + npkcompress::gzip_decompress wrapper enforcing max_bytes & 100:1 bomb ratio + UTF-8 BOM stripper + ISO-8859-1 transcode
│   │   └── xml_tokenizer.npk                # PORT-SVG-04: Zero-DTD-subset, zero-<!ENTITY>, zero-<xi:include>, depth-128, attr-128 non-recursive read-only XML arena parser with namespace resolution
│   ├── style/
│   │   ├── css_color_vars.npk               # PORT-SVG-05: SVG 2 named colors (148 keywords), #rgb/#rrggbb/#rrggbbaa, rgb()/hsl(), lengths and units, currentColor & var(--*) theme-slot compiler
│   │   └── cascade_defs.npk                 # PORT-SVG-06: Presentation attr + <style> selectors of section 3 item 7 + inline style="" resolver, sorted <defs> ID table, & global-budget cycle-safe reference resolver and <use>/<symbol> expander
│   ├── geom/
│   │   ├── fixed_math.npk                   # PORT-SVG-14: decimal-to-fixed conversion, CORDIC sin/cos/atan2, integer square root, int128 multiply-divide with rounding
│   │   ├── path_arc_parser.npk              # PORT-SVG-07: SVG 2 §9.3 compact path lexer ("a25,25-30 0150,-25") + basic shapes (<rect>/<circle>/<ellipse>/<polygon>) + Appendix B.2.4 Arc -> Bezier
│   │   ├── viewbox_affine.npk               # PORT-SVG-08: transform="matrix/translate/scale/rotate/skewX/skewY" parser into AffineQ32 + compute_viewbox_xmid_ymid_meet/slice Q16.16 synthesizer
│   │   ├── dash_stepper.npk                 # PORT-SVG-09: normalize_dash_offset_q6 + apply_dash_pattern per-subpath arc-length dasher
│   │   └── stroke_dash_expand.npk           # PORT-SVG-09: Fixed-point stroke-to-fill contour expander (caps, joins, miterlimit, non-scaling-stroke)
│   ├── lower/
│   │   ├── gradient_clip_mask.npk           # Gradient, <clipPath>, <g opacity> & luminance <mask> lowering into CompiledSvgAsset
│   │   ├── marker_expand.npk                # WP-SVG-28: <marker> instantiation at path vertices
│   │   ├── asset_space.npk                  # WP-SVG-16: AffineQ32 mapping into int32 asset space, guard-box clip, cubic-to-quadratic reduction
│   │   ├── scene_emitter.npk                # PORT-SVG-10: compile_svg_bytes, bind_svg_theme, and emit_compiled_svg_to_scene, which lowers CompiledSvgAsset + ThemeSlotPalette -> flat SvgSceneSink records that npkgui replays into npkrender-scene::SceneBuilder
│   │   ├── binary_svg_cache.npk             # PORT-SVG-12: NPKSVGB1 pack writer, validating loader and name lookup (XXH64 checksum)
│   │   ├── hit_test_svg.npk                 # PORT-SVG-13: Point-in-fill & point-in-stroke hit-tester over the asset's contours
│   │   └── text_image_hooks.npk             # PORT-SVG-11: Optional <text>/<tspan> outline hook (caller supplies npktext-shape PORT-SHAPE-13 shaping + PORT-SHAPE-08 outlines; no import) & inline data:image/png;base64 handling (npkimg::probe_image, sharing global SvgBudget!)
│   └── seed/
│       └── npksvg_seed.npk                  # Phase-0 executable contract & NIKOS proof harness (Section 7)
├── tools/
│   └── npksvgc_cli.npk                      # npksvgc AOT compiler: icon directory -> .npksvgb bundle, or a Nitpick module holding it (--emit-npk)
└── tests/
    ├── support/
    │   └── ref_coverage_raster.npk          # WP-SVG-27: test-only exact-area coverage rasterizer (NonZero/EvenOdd, clip), so geometry is checked at Tier 0 without a renderer
    ├── corpus/                              # WP-SVG-27: 250 icons (Lucide ISC, Tabler MIT, Codicons CC-BY-4.0) + diagrams, INDEX and LICENSES.md
    ├── golden/                              # silhouettes_*.npk (WP-SVG-27) and fixed_math_vectors.npk (WP-SVG-30), as uint32 word arrays
    ├── test_fixed_math.npk                  # WP-SVG-30: kernel accuracy against the vectors
    ├── test_xml_use_bombs_cve.npk           # Entity, DTD-subset, xi:include, external-href, attribute-count, depth & .svgz bomb reproducers written by the team
    ├── test_path_arc_w3c.npk                # W3C compact path grammar, single-bit arc flags, Lambda > 1 small-radius scaling, & rx=0 degenerate arcs
    ├── test_stroke_dash_joins.npk           # dasharray="0 0" zero-sum guard, odd-length dash duplication, negative dashoffset, miter/bevel/round/non-scaling-stroke
    ├── test_markers.npk                     # WP-SVG-28: marker positions, orientation, units, clipping and budget
    ├── test_corpus_silhouette.npk           # WP-SVG-27: corpus silhouettes against the resvg goldens, asset hashes for the rest
    ├── test_lucide_tabler_theme_golden.npk  # Late (needs the renderers): 250 Lucide/Tabler/Codicons IDE icons + technical diagrams -> Vulkan/FB PSNR >= 42 dB golden frames
    ├── test_nested_data_uri_bomb.npk        # 30-level <use>, cyclic <use> & nested data:image/svg+xml amplification against the global SvgBudget
    ├── test_svg_zoom_invariance.npk         # 16..512 px emits from one CompiledSvgAsset
    ├── test_svg_fuzz_50k.npk                # 50,000-input deterministic byte/grammar fuzzer, plus mutated NPKSVGB1 blobs
    ├── bench_svg_compile.npk                # WP-SVG-29: compile, load and re-emit timings (writes roadmap/PERF-BASELINE.md)
    └── test_nikos_svg_proofs.sh             # SROA -> ikos-pp -> ikos-analyzer over the seed, tokenizer, viewBox & fixed-math modules
```

| Port ID | Module Path | Key Exported Contracts | Consumers |
| :--- | :--- | :--- | :--- |
| **`PORT-SVG-01`** | `src/contracts/svg_types.npk` | `SvgAssetId`, `SvgBudget`, `SvgCompileOptions`, `SvgCompileStats`, `AffineQ32`, `AffineQ16`, `ViewBoxSpec`, `SvgPaintSlot`, `ThemeSlotPalette`, `ResolvedSvgTree`, `ESvg*` | All `npksvg` tracks, `npkrender-scene`, `npkgui` |
| **`PORT-SVG-02`** | `src/contracts/compiled_ir.npk` | `CompiledSvgAsset` and its accessors, `SvgDrawNode`, `SvgContourCmd`, `SvgGradientDef`, `unsupported_features` bits, format version | `PORT-SVG-10`, `PORT-SVG-12`, `PORT-SVG-13`, `npkgui`, `npkrender-scene` (colour glyphs) |
| **`PORT-SVG-03`** | `src/xml/svgz_inflate.npk` | `unwrap_svg_or_svgz_utf8` (BOM strip + `100:1` capped `npkcompress` gzip inflate) | `PORT-SVG-04`, `PORT-SVG-10` |
| **`PORT-SVG-04`** | `src/xml/xml_tokenizer.npk` | `XmlArenaTree`, `parse_hardened_svg_xml`, `check_svg_security_budget` | `PORT-SVG-06` |
| **`PORT-SVG-05`** | `src/style/css_color_vars.npk` | `parse_svg_color_or_slot`, `parse_inline_style_decls`, `parse_svg_length`, `SVG_NAMED_COLORS_148` | `PORT-SVG-06` |
| **`PORT-SVG-06`** | `src/style/cascade_defs.npk` | `resolve_svg_tree_and_expand_use` (cycle stack + global `65,536` expanded-node budget), returning a `ResolvedSvgTree` | `PORT-SVG-10` |
| **`PORT-SVG-07`** | `src/geom/path_arc_parser.npk` | `parse_svg_path_d`, `arc_endpoint_to_cubics_q16`, `shape_to_path_cmds` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-08`** | `src/geom/viewbox_affine.npk` | `parse_transform_list`, `compute_viewbox_matrix_q16`, `compute_viewbox_xmid_ymid_meet` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-09`** | `src/geom/dash_stepper.npk`, `src/geom/stroke_dash_expand.npk` | `normalize_dash_offset_q6`, `apply_dash_pattern`, `expand_stroke_to_filled_contours` | `PORT-SVG-10` |
| **`PORT-SVG-10`** | `src/lower/scene_emitter.npk` | `compile_svg_bytes`, `bind_svg_theme`, `emit_compiled_svg_to_scene`, `SvgSceneSink`, `SvgSinkCaps`, `SvgViewport` (`npksvg`'s own record types: `npkrender-scene` is built after `npksvg`, so it is never imported here) | `npkgui::Icon` / `SvgDiagram` (replay in `WP-F1I-06`), `npkdocview`, `npkrender-scene` (colour glyphs) |
| **`PORT-SVG-11`** | `src/lower/text_image_hooks.npk` | `SvgExternalHooks` (`dyn SvgTextHook` for `<text>` runs, `dyn SvgImageHook` for non-`data:` `href`s), base64 `data:` decoding | `PORT-SVG-10` |
| **`PORT-SVG-12`** | `src/lower/binary_svg_cache.npk` | `write_svg_pack`, `open_svg_pack`, `pack_get`, `pack_theme_var_names`, `validate_svg_asset` | `npksvgc`, `npkforge` (icon pack), `npkgui` (asset cache) |
| **`PORT-SVG-13`** | `src/lower/hit_test_svg.npk` | `hit_test_svg`, `SvgHit` | `npkgui::SvgDiagram`, `npkdocview` |
| **`PORT-SVG-14`** | `src/geom/fixed_math.npk` | `parse_decimal_fixed`, `cordic_sin_cos_q30`, `cordic_atan2_q30`, `isqrt_floor`, `mul_div_round` | `PORT-SVG-05`, `PORT-SVG-07`, `PORT-SVG-08`, `PORT-SVG-09`, `PORT-SVG-10` |

What a consumer codes against:

- **`PORT-SVG-10`, compile**: `compile_svg_bytes(fixed uint8[]:bytes, SvgCompileOptions:opts, SvgExternalHooks:hooks)` gives a `CompiledSvgAsset` or an `ESvg*` error with a byte offset. `SvgCompileOptions` carries the `SvgBudget`, `max_render_extent_px`, `lang`, `keep_ids` and `root_id`. The asset exposes its intrinsic size, view box, `preserveAspectRatio`, theme-variable names, `unsupported_features` and an `asset_key` (the `XXH64` of its words).
- **`PORT-SVG-10`, emit**: `emit_compiled_svg_to_scene(asset, SvgViewport:vp, ThemeSlotPalette:palette, SvgSinkCaps:caps, SvgSceneSink->:sink, int32[]:scratch)`. The viewport is a rectangle in `Q26.6` pixels. The function writes into the caller's sink and scratch only; `ESvgSinkFull` and `ESvgScratchFull` say that one of them is too small. The records are:
  - `Begin` (asset key, the view-box matrix of section 3 item 5, the asset's `shift`) and `End`;
  - `Path` (path index, contour offset and count, fill rule, paint, a scale-dependent bit, and whether the contours are in the asset or in the scratch buffer). A paint is a resolved color or a gradient index with its resolved stop colors;
  - `PushClipRect`, `PushClipPath` (contour offset and count, rule) and `PopClip`;
  - `PushLayer` (opacity) and `PopLayer`;
  - `BeginMask` (`Alpha` or `Luminance`, clip rectangle) and `EndMask`, placed inside the layer they mask: at `EndMask` the content drawn since `BeginMask` multiplies what the enclosing layer held before it;
  - `Image` (image index, placement).
  `SvgSinkCaps` tells the emitter what the replay target can do: luminance masks, radial gradients with an affine, and the layer depth. Where a capability is missing the emitter writes the nearest record (a luminance mask as an alpha mask, an elliptical gradient as a circle of the mean radius) and says so in its result, so the caller knows the frame is degraded.
- **`PORT-SVG-10`, themes**: `bind_svg_theme(names, dyn SvgThemeSource:src)` fills a `ThemeSlotPalette` for the variable-name table of an asset or of a pack.
- **`PORT-SVG-12`, `NPKSVGB1`**: a `CompiledSvgAsset` is one buffer of 32-bit little-endian words, and a `.npksvgb` file is that buffer behind a header: the magic `NPKSVGB1`, a format version, flags, the total word count, the `XXH64` of every word after the header (from `npkcompress` `PORT-CMP-03`), and a section table (directory, draw nodes, contour words, paint slots, gradients, stops, images, strings, theme-variable names). A pack is the same container with more than one directory entry, sorted by name for binary search, and one shared variable-name table. All accessors take `fixed uint32[]`, which a compiled-in constant and a heap buffer both satisfy (checked with the compiler on 2026-12-27).
  - `open_svg_pack(words, verify_checksum)` checks the header, the section table and the directory. `pack_get(pack, name)` validates the one asset it returns, in time linear in that asset: every offset, count and index is range-checked, contours start with `MoveTo` and stay inside the guard box, a fallback index is lower than its own slot, pushes and pops balance within `max_layer_depth`. After that no accessor can leave the buffer.
  - The checksum detects corruption. It does not make a blob trustworthy: a blob with a correct checksum and hostile contents must fail validation or load and emit safely (`AT-SVG-20`).
  - A pack compiled into the binary is opened with `verify_checksum = false`; a pack or cache file read from disk with `true`, after one pass that turns its bytes into words.
- **`PORT-SVG-13`**: `hit_test_svg(asset, x, y)` takes a point in asset coordinates and returns the topmost draw node whose fill (by its rule) or expanded stroke contains it, honouring clip rectangles and clip paths and ignoring masks and opacity, as SVG's default `pointer-events` does. With `keep_ids` the `SvgHit` also names the `id` of the nearest element that has one, or of the `use` that instantiated it. The test is exact on the stored contours (signs of integer expressions).
- **`npksvgc`**: `npksvgc <files> -o pack.npksvgb [--emit-npk pack.npk --mod <name>] [--max-render-extent N] [--keep-ids]`. `--emit-npk` writes a Nitpick module that holds the pack as `pub fixed uint32[N]`. Nitpick cannot embed a file, so this is the only way to put a pack in `.rodata`. An array literal costs the current compiler about `22 us` per element (`65,536` words in `1.5 s`, measured 2026-12-27), so a `2 MiB` pack adds about `12 s` to a clean build. The output does not depend on the order of the arguments (entries are sorted by name) and is byte-identical at `-O0` and `-O2`.

---

## 5. Parallel Zero-Collision Work-Package Breakdown (`30` WPs Across 5 Tracks)

After Phase 0 (`WP-SVG-01..02`), **5 parallel worker seats (`Track A..E`)** execute concurrently with zero overlapping writable files. `WP-SVG-30` (the fixed-point kernel) and the first half of `WP-SVG-27` (the reference rasterizer and the corpus) come first, because the geometry tracks and their tests use them. Everything is checkable at Tier 0 except `WP-SVG-18`: its test program imports the renderers, which are built after `npksvg`, so its `[[test]]` table is added to `nitpick.toml` then and `AT-SVG-19` stays open until that point:

| WP ID | Track | Exclusive Writable File Path(s) | Exact Deliverable & Technical Invariants | Depends On | Gate(s) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`WP-SVG-01`** | **Phase 0** | `nitpick.toml`, `src/contracts/svg_types.npk`, `src/contracts/compiled_ir.npk` | `SvgBudget` (the limits of section 2: `max_xml_depth=128`, `max_attrs=128`, `max_use_depth=32`, `max_expanded_nodes=65536`, ...), `SvgCompileOptions`, `SvgCompileStats`, `SvgPaintSlot`, `ThemeSlotPalette`, `AffineQ32`, `AffineQ16`, the `ResolvedSvgTree` node types that tracks B and E exchange (declared here so that no track imports another track's module for a type), the word layout of the pointer-free `CompiledSvgAsset` with its accessors and format version, `ESvg*` errors with byte offsets, zero `DEF-235` banned words. | — | `AT-SVG-01` |
| **`WP-SVG-02`** | **Phase 0** | `scripts/build.sh`, `scripts/verify_seed.sh`, `src/seed/npksvg_seed.npk` | Out-of-tree `--extra-picky=no-wildx` builder + Phase-0 `-O0 == -O2` static ELF & NIKOS `SAFE` verification runner. | `WP-SVG-01` | `AT-SVG-02` |
| **`WP-SVG-03`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/svgz_inflate.npk` | Leading `0x1F 0x8B 0x08` `.svgz` detector streaming through `npkcompress::PORT-CMP-06` with incremental `16 MiB` output & `100:1` ratio abort (tested once `64 KiB` is out) + `0xEF 0xBB 0xBF` UTF-8 BOM stripper. One gzip member, `CRC32` and `ISIZE` checked, trailing bytes refused. Encoding detection and the `ISO-8859-1` transcode of section 3 item 8. | `WP-SVG-01` | `AT-SVG-03` |
| **`WP-SVG-04`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/xml_tokenizer.npk` | Non-recursive slice-indexed `XmlArenaTree`: rejects internal DTD subsets, `<!ENTITY>` & `<xi:include>` unconditionally, skips a `<!DOCTYPE>` without a subset, comments and processing instructions, reads `CDATA`, resolves namespaces, decodes 5 predefined entities + validated `&#...;`/`&#x...;` scalar refs, enforces `depth <= 128`, `attrs <= 128` and `max_xml_nodes`, and finds duplicate attributes by sorting (the quadratic class of `CVE-2026-92987`). | `WP-SVG-03` | `AT-SVG-04`, `AT-SVG-05` |
| **`WP-SVG-05`** | **Track A** *(Hardened XML & SVGZ)* | `tests/test_xml_use_bombs_cve.npk` | Security regression suite of reproducers the team writes, one per class of section 2: nested `xi:include` with duplicate entities, quadratic attribute validation, billion laughs, 0..8 byte truncated inputs (the class of `CVE-2026-45729`), external and parser-disagreement URIs (`CVE-2023-38633`), and 1000:1 `.svgz` gzip bombs. | `WP-SVG-04` | `AT-SVG-03..05` |
| **`WP-SVG-06`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/css_color_vars.npk` | Binary-searched 148 W3C SVG color keywords, `#rgb`/`#rgba`/`#rrggbb`/`#rrggbbaa`, `rgb()`/`hsl()` in both syntaxes, length unit resolver (`px`, `pt`, `pc`, `mm`, `cm`, `in`, `%`, `em`, `ex`) on `parse_decimal_fixed`, and `currentColor` + `var(--name, fallback)` `SvgPaintSlot` compiler with interned variable names and fallback chains. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-07` |
| **`WP-SVG-07`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/cascade_defs.npk` | Specificity-ordered style cascade (`presentation attr < <style> rules < inline style=""`, `!important`, the selectors of section 3 item 7 matched without backtracking and charged to `max_style_ops`), `<defs>` ID table sorted for binary search, `<linearGradient>`/`<radialGradient>` `href` chain resolver, `switch`, `display`/`visibility`, and the one reference resolver with its global-budget `<use>`/`<symbol>` expander (cycle stack + `65,536` node cap!). | `WP-SVG-04`, `WP-SVG-06` | `AT-SVG-06`, `AT-SVG-08` |
| **`WP-SVG-08`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/path_arc_parser.npk` | SVG 2 §9.3 compact path lexer (`10-20.5.3`, single-char `'0'`/`'1'` arc flags, implicit repetition of every command, implicit `M->L` / `m->l`, `S/s` & `T/t` reflection, the number forms and the error rule of section 3 item 1), basic-shape -> path normalizer (`<rect rx ry>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`), and Appendix B.2.4 elliptical arc -> cubic Bézier converter in 45-degree pieces ($\Lambda > 1$ radius scale-up!) on the CORDIC of `PORT-SVG-14`. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-09`, `AT-SVG-10` |
| **`WP-SVG-09`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/viewbox_affine.npk` | `transform` list parser (`matrix`, `translate`, `scale`, `rotate(a [cx cy])`, `skewX`, `skewY`) into `AffineQ32` with `int128` composition + full `viewBox` & `preserveAspectRatio` (`none`, `9` alignments $\times$ `meet\|slice`) `Q16.16` matrix synthesizer. | `WP-SVG-01`, `WP-SVG-30` | `AT-SVG-11` |
| **`WP-SVG-10`** | **Track C** *(Path, Arc & ViewBox)* | `tests/test_path_arc_w3c.npk` | W3C SVG 2 path & arc torture suite testing compact numbers, `rx=0`/`p1==p2` degeneracies, $\Lambda = 4.2$ under-sized radii, and all 19 `preserveAspectRatio` modes. | `WP-SVG-08`, `WP-SVG-09` | `AT-SVG-09..11` |
| **`WP-SVG-11`** | **Track D** *(Dashing & Stroking)* | `src/geom/dash_stepper.npk` | Per-subpath arc-length Bézier dasher using Gauss-Legendre 5-point arc-length quadrature on pieces of at most 30 degrees of turning, dash boundaries by bisection, `pathLength`, odd-length `dasharray` doubling, `normalize_dash_offset_q6` (`"0 0"` -> `none` bypass!), and every dash piece charged to `max_contour_cmds`. | `WP-SVG-08`, `WP-SVG-30` | `AT-SVG-12` |
| **`WP-SVG-12`** | **Track D** *(Dashing & Stroking)* | `src/geom/stroke_dash_expand.npk` | Fixed-point closed-contour stroke expander with the structure of FreeType's `ftstroke.c` (section 3 item 3): subdivision by turning angle and by the offset-error estimate, offset borders within the local tolerance, `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins (`miterlimit` clamped `[1, 64]`), and `vector-effect="non-scaling-stroke"` through an entry point that `emit_compiled_svg_to_scene` calls with a caller buffer. | `WP-SVG-09`, `WP-SVG-11` | `AT-SVG-13`, `AT-SVG-14` |
| **`WP-SVG-13`** | **Track D** *(Dashing & Stroking)* | `tests/test_stroke_dash_joins.npk` | Verifies closed winding-consistent stroke contours across sharp $3^\circ$ miter spikes, `"0 0"` & negative dasharrays, self-intersecting cusps, and anisotropic `non-scaling-stroke` viewports, by the distance checks of `AT-SVG-13` and by coverage from the reference rasterizer. | `WP-SVG-12`, `WP-SVG-27` | `AT-SVG-12..14` |
| **`WP-SVG-14`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/gradient_clip_mask.npk` | Lowers `objectBoundingBox` & `userSpaceOnUse` `<linearGradient>`/`<radialGradient>` (`pad`/`reflect`/`repeat`, monotonic stops, focal point, the degenerate cases and the `SvgGradientDef` forms of section 3 item 4), `<clipPath>` (`clipPathUnits`, the four lowered forms), `<g opacity>` (folded into the paint or an isolated layer), and `<mask>` (`mask-type`, units, region) into `CompiledSvgAsset`. | `WP-SVG-01`, `WP-SVG-09` | `AT-SVG-15`, `AT-SVG-16` |
| **`WP-SVG-15`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/text_image_hooks.npk` | Zero-I/O `<text>`/`<tspan>` (`dx`, `dy`, `text-anchor: start\|middle\|end`) run splitter and positioner over the `dyn SvgTextHook` that reaches `npktext-shape` outlines + inline `data:image/{png,webp,jpeg};base64` decoding with `npkimg::probe_image` and `max_image_pixels`, the encoded bytes kept in the asset; `dyn SvgImageHook` for every other `href` (nested `data:image/svg+xml` documents are compiled by `WP-SVG-16` against the **parent `SvgBudget`**). | `WP-SVG-01` | `AT-SVG-17` |
| **`WP-SVG-16`** | **Integration** | `src/lower/scene_emitter.npk`, `src/lower/asset_space.npk` | Unified `compile_svg_bytes` + `bind_svg_theme` + `emit_compiled_svg_to_scene`: the pipeline driver (also for nested SVG images), the `AffineQ32` mapping into `int32` asset space with the guard-box clip, the cubic-to-quadratic reducer, the record stream of section 4 with `SvgSinkCaps`, emit-time expansion of non-scaling strokes into the caller's scratch, and the `ThemeSlotPalette` runtime color resolver. It builds no renderer artifact. | `WP-SVG-07`, `WP-SVG-12`, `WP-SVG-14`, `WP-SVG-15`, `WP-SVG-28` | `AT-SVG-16`, `AT-SVG-18`, `AT-SVG-23` |
| **`WP-SVG-17`** | **Integration** | `src/lower/binary_svg_cache.npk` | `NPKSVGB1` pack writer, `open_svg_pack`, `pack_get` and `validate_svg_asset` (`PORT-SVG-12`, format in section 4; `XXH64` from `npkcompress` `PORT-CMP-03`), so `npkforge` can compile pre-compiled `CompiledSvgAsset` icon packs into `.rodata` and start without parsing XML. Opening costs the header and the directory; each asset is validated when it is first fetched. | `WP-SVG-16` | `AT-SVG-20` |
| **`WP-SVG-18`** | **Integration** | `tests/test_lucide_tabler_theme_golden.npk`, `scripts/run_resvg_corpus.sh` | Late: needs `npkrender-scene`, `npkrender-fb` and `npkrender-gpu` (with `npkvulkan` and a `lavapipe` ICD), and prints a skip line without them. Compiles 250 UI icons (Lucide, Tabler, Codicons) + complex multi-gradient/clipped technical diagrams -> replays the records on both `npkrender-gpu` (`lavapipe`) and `npkrender-fb`, verifying `PSNR >= 42 dB` parity between them and against the full-color `resvg` goldens. | `WP-SVG-16`, `WP-SVG-17`, `WP-SVG-27` | `AT-SVG-19` |
| **`WP-SVG-19`** | **Polish & Proof** | `tests/test_nested_data_uri_bomb.npk` | Explicitly tests 30-level and cyclic `<use>` graphs, cycles through every other reference kind, plus 2-level and 4-level nested base64 `data:image/svg+xml` `<image>` + `<use>` amplification (the team's own reproducer of the class attributed to `vectorcraft#3564`, unverified id) -> proves global `SvgBudget` halts cleanly at `65,536` nodes with the arena below `max_arena_bytes`. | `WP-SVG-15`, `WP-SVG-16` | `AT-SVG-06`, `AT-SVG-17` |
| **`WP-SVG-20`** | **Polish & Proof** | `tests/test_svg_zoom_invariance.npk` | Emits compiled `CompiledSvgAsset` icons at `16 px`, `32 px`, `128 px`, and `512 px` (`scale_120 = 120..360`) -> verifies the path records carry the same contour offsets at every size (only the matrix changes, and only non-scaling strokes are re-expanded), the reference rasterizer's coverage matches the golden at each size, and nothing is re-parsed (emit takes no source bytes). | `WP-SVG-16`, `WP-SVG-27` | `AT-SVG-14`, `AT-SVG-23` |
| **`WP-SVG-21`** | **Polish & Proof** | `tests/test_svg_fuzz_50k.npk` | `50,000`-input deterministic byte/grammar fuzzer (fixed seed) mutating XML tags, path `d` strings, transforms, and gradients (`0` traps, `0` OOB, `0` infinite loops), plus the `10,000` mutated `NPKSVGB1` blobs of `AT-SVG-20`. | `WP-SVG-16`, `WP-SVG-17` | `AT-SVG-20`, `AT-SVG-22` |
| **`WP-SVG-22`** | **Polish & Proof** | `src/lower/hit_test_svg.npk` | Exact point-in-fill (winding/even-odd ray cast against lines and quadratics, in integers) and point-in-expanded-stroke hit-tester (`PORT-SVG-13`) honouring clips, with element ids under `keep_ids`, so interactive SVG diagrams/charts in `npkgui` support per-path hover and click events! | `WP-SVG-16` | `AT-SVG-21` |
| **`WP-SVG-23`** | **Polish & Proof** | `tools/npksvgc_cli.npk` | Standalone AOT CLI compiler (`npksvgc icons/*.svg -o icons_pack.npksvgb`) packing an entire IDE icon directory into a single `XXH64`-verified binary bundle, and with `--emit-npk` into a Nitpick module that holds it as a `pub fixed uint32[N]` constant. The only code of the repository that does I/O. | `WP-SVG-17` | `AT-SVG-20` |
| **`WP-SVG-24`** | **Polish & Proof** | `tests/test_nikos_svg_proofs.sh` | Runs `SROA -> ikos-pp -> ikos-analyzer` across `npksvg_seed.npk`, `xml_tokenizer.npk`, `viewbox_affine.npk`, and `fixed_math.npk` (`0` unsafe, `0` warnings). | `WP-SVG-04`, `WP-SVG-09`, `WP-SVG-30` | `AT-SVG-02` |
| **`WP-SVG-25`** | **Polish & Proof** | `roadmap/MILESTONES.md` | Complete 30-WP, 14-Port, 26-Gate signoff (`AT-SVG-19` listed as open until the renderers exist), CVE defense matrix & `resvg` parity ledger. | `WP-SVG-18..24`, `WP-SVG-27..30` | `AT-SVG-01..26` |
| **`WP-SVG-26`** | **Polish & Proof** | `README.md` | Developer documentation for `compile_svg_bytes`, `ThemeSlotPalette` `currentColor`/`var(--*)` theming, `npksvgc` AOT icon bundles, interactive SVG hit-testing, and the list of what is not rendered (section 3 item 12). Its SVG examples are files of `tests/corpus/`, so they are compiled by the test of `AT-SVG-23`. | `WP-SVG-25` | `AT-SVG-23` |
| **`WP-SVG-27`** | **Integration** | `tests/support/ref_coverage_raster.npk`, `tests/corpus/` (with `INDEX` and `LICENSES.md`), `tests/golden/silhouettes_*.npk`, `tests/test_corpus_silhouette.npk`, `scripts/gen_resvg_goldens.sh` | Test-only exact-area coverage rasterizer (lines and flattened quadratics, `NonZero`/`EvenOdd`, clip by multiplication; no paints), the corpus (250 icons under their ISC, MIT and CC-BY-4.0 notices, and at least `20` diagrams from Graphviz, Matplotlib, draw.io, Mermaid, Inkscape and Illustrator), and alpha silhouettes rendered once by a pinned `resvg` and checked in as `uint32` word arrays. The rasterizer and the corpus need only `WP-SVG-01` and land first; the silhouette test lands after `WP-SVG-16`. | `WP-SVG-01`, `WP-SVG-16` | `AT-SVG-23` |
| **`WP-SVG-28`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/marker_expand.npk`, `tests/test_markers.npk` | `<marker>` instantiation at path vertices (section 3 item 10): vertex and tangent extraction from parsed path commands, `orient`, `markerUnits`, marker `viewBox` and clip, each instance charged to the budget. | `WP-SVG-01`, `WP-SVG-08`, `WP-SVG-09` | `AT-SVG-24` |
| **`WP-SVG-29`** | **Polish & Proof** | `tests/bench_svg_compile.npk`, `roadmap/PERF-BASELINE.md` | Benchmarks compile, pack open, `pack_get` and theme re-emit, and records the reference machine and the figures. | `WP-SVG-16`, `WP-SVG-17`, `WP-SVG-27` | `AT-SVG-18`, `AT-SVG-25` |
| **`WP-SVG-30`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/fixed_math.npk`, `tests/test_fixed_math.npk`, `tests/golden/fixed_math_vectors.npk`, `scripts/gen_fixed_math_vectors.py` | The fixed-point kernel every geometry and style module shares (`PORT-SVG-14`): exact decimal-to-fixed conversion, CORDIC `sin`/`cos`/`atan2`, integer square root, `int128` multiply-divide with rounding. No operation can trap for any input. The vectors are generated once with exact rational arithmetic and checked in. | `WP-SVG-01` | `AT-SVG-26` |

---

## 6. Machine-Checkable Acceptance Gates (`AT-SVG-01..26`)

1. **`AT-SVG-01` (100% Pure Nitpick & Zero-Wildx)**: Entire repository compiles under `npkc --extra-picky=no-wildx` with `0` C dependencies and `0` `DEF-235` banned identifiers, and a scan in `scripts/build.sh` finds no `flt32`, no `flt64` and no file or socket import under `src/` (`tools/npksvgc_cli.npk` is the only code that does I/O).
2. **`AT-SVG-02` (NIKOS Formal Soundness `SAFE`)**: Security budget, dash normalizer, and `viewBox` fixed-point modules pass `SROA -> ikos-pp -> ikos-analyzer` with `0` errors and `0` warnings (`SAFE`).
3. **`AT-SVG-03` (`.svgz` Bomb Protection & Encoding Handling)**: Valid `.svgz` files inflate transparently via `npkcompress` and compile to the same asset words as their uncompressed form. Two bombs the team writes are refused with `ESvgCompressionBomb` without more than `max_input_bytes` being produced: a `1000:1` stream of zeros, and a stream that stays under `100:1` and passes `16 MiB`. A `300`-byte file that inflates to `40 KiB` is accepted, because the ratio is tested only once `64 KiB` is out. A truncated stream, a wrong `CRC32` and bytes after the gzip member are errors. A UTF-8 byte-order mark is stripped, an `ISO-8859-1` document compiles to the same asset as its UTF-8 transcription, and a UTF-16 document is `ESvgUnsupportedEncoding`.
4. **`AT-SVG-04` (Entity, DTD-Subset & `<xi:include>` Quarantine)**: Inputs the team writes, one per class, are each refused with `ESvgForbiddenXmlConstruct` at the offset of the construct: nested entity definitions that expand exponentially (billion laughs, the class of `CVE-2013-1664` and `CVE-2026-29074`), an external entity that names a local file (XXE), a parameter entity, an internal subset with one harmless entity, and `xi:include` with and without duplicate entity declarations (the class of `CVE-2026-96889`). A `<!DOCTYPE svg PUBLIC ...>` without an internal subset compiles. An `image` or `use` whose `href` is a `file:`, `http:` or relative URL, including the parser-disagreement forms of `CVE-2023-38633` (`.?../../etc/passwd`, percent-encoded dots), reaches only the caller's hook, and with the default hook renders nothing.
5. **`AT-SVG-05` (Attribute & Depth Bounds, the Class of `CVE-2026-92987`)**: An element with `129` attributes and one with `1,000,000` are both refused with `ESvgBudgetExceeded` at the offset of the 129th attribute; nesting `129` deep and `1,000,000` deep are both refused at the 129th open tag, without recursion. An element whose 128th attribute repeats its first is `ESvgXmlMalformed`. Doubling an input made of `128`-attribute elements from `8 MiB` to `16 MiB` multiplies the compile time by at most `2.5`.
6. **`AT-SVG-06` (Global Reference & Nested Data-URI Budget)**: A `use` that references its own ancestor, and one cycle each through `use`, `clip-path`, `mask`, `marker` and gradient `href`, compile with the offending element not rendered (the endless-loop class of ThorVG `#4244`). Thirty levels of doubled `use` ($2^{30}$ leaves), and `use` copies of nested `data:image/svg+xml` images two and four levels deep (the class attributed to `vectorcraft#3564`, unverified id), each end with `ESvgBudgetExceeded` after at most `65,536` expanded nodes, with `SvgCompileStats.arena_peak_bytes` below `max_arena_bytes`, in less than `1 s` at `-O2` on the reference machine of `roadmap/PERF-BASELINE.md`.
7. **`AT-SVG-07` (`currentColor` & `var(--*)` Theme-Slot Compilation)**: All 148 W3C named colors, a table of `64` hex, `rgb()` and `hsl()` values against hand-computed RGBA, `currentColor` and `var(--any-name, fallback)` parse deterministically into the expected `SvgPaintSlot` records: a name is interned once, a fallback chain of `8` resolves and a ninth level is refused, an unbound variable without a fallback yields the inherited or initial value, and the 65th distinct variable is `ESvgBudgetExceeded`.
8. **`AT-SVG-08` (CSS Cascade Specificity Parity)**: Inline `style=""` overrides `<style>` rules, which override presentation attributes, matching W3C SVG 2 cascade precedence. For a table of at least `40` (document, element, property) cases the computed value equals the hand-written expectation: specificity before order, `!important`, inheritance, each supported selector form including the descendant and child combinators, and one case per unsupported form showing that it matches nothing while the rest of its list applies. A stylesheet of `4,096` rules against `60,000` elements either completes or ends in `ESvgBudgetExceeded`, in both cases within `max_style_ops`.
9. **`AT-SVG-09` (Compact Path Grammar Completeness)**: Dense separator-free path strings (`"M10-20.5.3-4a25,25-30 0150,-25z"`) tokenize to checked-in expected values written by hand from the grammar. The string this gate used to quote, `"M10-20.5.3a25,25-30 0150,-25z"`, has an odd number of coordinates after `M`; it is now one of the error cases. The table has at least `60` strings and covers implicit repetition of every command, `M` followed by implicit `L`, `1e-3`, `2E+2`, `5.`, `.5.5`, flags with and without separators, `S`/`T` after an unrelated command, a number after `Z`, a path that does not start with `M`, and for each error the exact prefix that is still rendered.
10. **`AT-SVG-10` (Appendix B.2.4 Elliptical Arc Exactness)**: Degenerate (`rx=0`, `p1==p2`) and under-sized-radius ($\Lambda > 1$) arcs convert as section 3 item 2 says. For `200` arcs (fixed seed; radii from `0.01` to `100,000` units, all four flag combinations, rotations in steps of `7` degrees) every emitted curve, sampled at `16` parameters, satisfies the ellipse equation within the asset tolerance. The test does this check in `int128`.
11. **`AT-SVG-11` (`viewBox` & 19-Mode `preserveAspectRatio` Exactness)**: All `meet`, `slice`, and `none` viewport matrices match exact rational references within `<= 2/64 px` (`2 Q26.6` LSB) for `viewBox` extents and origins up to `512` user units; beyond that the error grows in proportion, because the scale carries `16` fractional bits.
12. **`AT-SVG-12` (`stroke-dasharray="0 0"` & Negative Offset Safety)**: Zero-sum dash patterns return `-1` (`none`, zero loops/divisions by zero), odd dash arrays double per spec, and negative `dashoffset` wraps cleanly into `[0, sum)`. On a circle, a quadratic with unevenly spaced control points, an S-shaped cubic and a cubic with a cusp, every dash boundary lies within the asset tolerance of the boundary found on a `4,096`-segment polyline of the same curve. A `0.001`-unit dash on a `100,000`-unit path ends in `ESvgBudgetExceeded`.
13. **`AT-SVG-13` (Closed-Contour Stroke Expansion Quality)**: For at least `30` stroked shapes (every cap and join, miter angles from `3` to `177` degrees on both sides of the limit, a cubic with a cusp, a self-intersecting path, widths from `0.01` to `500` units): every outline contour is closed; every sampled point of an offset border lies at distance `w/2` from the centre line within the asset tolerance (distance by brute force over a fine polyline, in the test); no outline point lies farther from the centre line than `miterlimit * w/2` plus the tolerance; and the coverage the reference rasterizer (`WP-SVG-27`) produces at `256 x 256` differs from the checked-in `resvg` golden by at most `32/255` in any pixel and `2/255` on average.
14. **`AT-SVG-14` (`vector-effect="non-scaling-stroke"` Invariance)**: A non-scaling stroke of width `2` emitted for viewports of `100 x 100`, `1000 x 100` and `100 x 1000` has in each an outline whose sampled points lie `1 px` from the mapped centre line within `1/16 px`. The path record is marked scale-dependent, and a scratch buffer one command too small returns `ESvgScratchFull`.
15. **`AT-SVG-15` (Gradient Lowering)**: Out-of-order gradient stops clamp monotonically. `objectBoundingBox` and `userSpaceOnUse` gradients under a `gradientTransform` with rotation and skew produce the hand-computed `SvgGradientDef` (end points for linear, affine for radial) within `2` asset units. `href` chains inherit attributes and stops, and a cyclic chain renders the fallback. No stops, one stop, coincident end points, `r = 0`, a bounding box of zero size and a focal point outside the circle each give the result section 3 item 4 names, and each `spreadMethod` is carried through.
16. **`AT-SVG-16` (`<clipPath>`, Isolated `<g opacity>` & Rec. 709 `<mask>`)**: Checked on the record stream, without a renderer. A group with `opacity` and two overlapping children emits a layer (never double-blending overlapping children); a single filled path with `opacity` emits none and carries the alpha in its paint. A `clipPath` of one rectangle emits a clip rectangle, of three `nonzero` paths one clip path, of mixed rules an alpha mask. A `mask` emits a mask of the kind `mask-type` names, clipped to the mask region. Pushes and pops balance and stay within `max_layer_depth`. The luminance weights are exported as the constants `13933`, `46871`, `4732` for the renderers, and they sum to `65,536`.
17. **`AT-SVG-17` (`<text>` & Embedded Raster Hook Integration)**: With a stub text hook that returns a fixed box per character, `text` with `tspan`, `dx`/`dy` and each `text-anchor` produces contours at the hand-computed positions; without a hook, text is skipped and flagged. A base64 PNG, JPEG and WebP `<image>` is stored encoded with the size `npkimg::probe_image` reports under the shared `SvgBudget`; an image over `max_image_pixels` ends in `ESvgBudgetExceeded`, and one with a truncated base64 payload is not rendered. Shaping with real fonts is checked where `npktext-shape` is wired in (`WP-F1I-06` in `npkgui`).
18. **`AT-SVG-18` (Theme Recoloring Without Re-Parse)**: `250` corpus icons are compiled once. Re-emitting all of them with a second `ThemeSlotPalette` into a sink of exactly the needed size writes records that differ from the first emit only in their color fields, takes no source bytes and no allocator (the signature has neither), returns `ESvgSinkFull` when the sink is one record short, and completes in `< 50 us` at `-O2` on one core of the reference machine recorded in `roadmap/PERF-BASELINE.md` (CPU model, governor, compiler commit). CI compares with the figure recorded for its own runner and fails on a slowdown above `1.5x`. `50 us` is the first author's target with no measurement behind it: if the first run misses it, it is reset to the measured value times `1.25` and the file records the change.
19. **`AT-SVG-19` (`npkrender-gpu` <-> `npkrender-fb` Parity, Checked Late)**: Needs `npkrender-scene`, `npkrender-fb` and `npkrender-gpu` (with `npkvulkan` and a `lavapipe` ICD), all built after `npksvg`; a runner without them prints a skip line and the gate stays open until `WP-SVG-18` can run. Compiled 250-icon + diagram corpus renders within `PSNR >= 42.0 dB` across the GPU and the CPU backend and against the full-color `resvg` goldens, and `-O0 == -O2` SHA-256 bit-exact per backend. Crispness at fractional scales is `AT-F1I-09` in `npkgui`.
20. **`AT-SVG-20` (`NPKSVGB1` Bundle Integrity)**: `npksvgc` output is byte-identical at `-O0` and `-O2` and for any order of its arguments. A pack round-trips: every asset read back emits the same records as the freshly compiled one. With `verify_checksum` set a flipped bit is refused; a truncated blob is always refused. `10,000` blobs mutated after their checksum was recomputed (fixed seed: offsets, counts, indices, verbs, pushes without pops) are each refused by validation, or load and emit without reaching `failsafe`. Opening a pack with `verify_checksum = false` reads the header and the directory only. The `--emit-npk` module compiles under `npkc --extra-picky=no-wildx`.
21. **`AT-SVG-21` (Vector Hit-Test Accuracy)**: `hit_test_svg` returns the topmost draw node for: points `1/64` unit inside and outside every edge of rectangles and integer-vertex polygons under `NonZero` and `EvenOdd`; the hole and the ring of a stroked circle at `r +- w/2`, displaced by twice the asset tolerance either way; a point inside a shape and outside its clip path (no hit); a point on a shape under a mask (hit); and with `keep_ids` the id of the element or of the `use` that instantiated it. At the pixel centres of a `256 x 256` grid its answer agrees with the reference rasterizer wherever coverage is `0` or full.
22. **`AT-SVG-22` (`50,000`-Input Fuzzer Resilience)**: 50k mutated `.svg`/`.svgz` inputs (fixed seed) each end in a `CompiledSvgAsset` that passes `validate_svg_asset` and emits, or in an `ESvg*` error. None reaches `failsafe` (`IntOverflow`, `DivByZero`, `OutOfBounds`, ...), none exceeds `max_arena_bytes`, and none takes longer than `2 s` at `-O2` on the reference machine.
23. **`AT-SVG-23` (Corpus Silhouettes at Tier 0)**: For every corpus file marked `silhouette` in `tests/corpus/INDEX` (all icons, and the diagrams without text, translucent paints or masks), the emitted paths are filled opaque by the reference rasterizer with clips applied, at `64 x 64` and `256 x 256`, and compared with the checked-in alpha channel that `resvg` (version recorded with the goldens) rendered from the same file: at most `32/255` difference in any pixel and `2/255` on average. Every other corpus file compiles, and the `XXH64` of its asset words equals the checked-in value, which changes only in a commit that says why. Emits at `16`, `32`, `128` and `512 px` carry the same contour offsets. The goldens are regenerated only by `scripts/gen_resvg_goldens.sh`, by a developer; CI needs no `resvg`.
24. **`AT-SVG-24` (Markers)**: For a polyline with `marker-start`, `marker-mid` and `marker-end`, a closed path, a path with a zero-length segment, and each `orient` and `markerUnits` value, the instantiated marker contours lie at the hand-computed positions within `2` asset units. A marker is clipped to its viewport unless `overflow` is `visible`, a marker that references itself is not rendered, and a marker on a `100,000`-vertex path ends in `ESvgBudgetExceeded`.
25. **`AT-SVG-25` (Compile and Load Cost, Measured)**: At `-O2` on one core of the reference machine recorded in `roadmap/PERF-BASELINE.md`: the `250` icons compile at `>= 2,000` icons/s; the largest diagram of the corpus compiles in `< 100 ms`; no corpus file needs more than `8 MiB` of arena; opening a `1,000`-icon pack takes `< 100 us` without the checksum and `< 5 ms` with it; `pack_get` plus emit of one icon takes `< 5 us`. CI compares each figure with the one recorded for its own runner and fails on a slowdown above `1.5x`. The absolute thresholds are first targets with no measurement behind them and follow the reset rule of `AT-SVG-18`.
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
