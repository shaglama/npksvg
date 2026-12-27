Model: Neon
Date: 2026-12-27
Project: `npksvg` (Zero-C, Bomb-Immune Deterministic SVG 2 / `.svgz` Parser, Stroke Expander & Theme-Reactive Vector Compiler in Nitpick)
Target Repository: `https://github.com/shaglama/npksvg` (initial commit `2afffbbc6902ec1535f2c98189442e1ec017eff2`, `Apache-2.0`)
Wave: Nitpick GUI Ecosystem Wave `F1` (Vector Icons, Technical Diagrams & Theme-Parameterized UI Assets)
Companion Repositories: `npkcompress` (`e934f11`), `npkimg` (`91ed846`), `npktext-shape` (`c7bd6c3`), `npkrender-gui` (`c3dab1e`), `npkgui` (`80aed38`)
Mandate: `safety > correctness > performance > all else` (`100% --extra-picky=no-wildx`, zero `libxml2`/`librsvg` C FFI, zero-DTD/zero-XXE/zero-`<use>`-bomb XML engine, deterministic `Q26.6`/`Q16.16` geometry, `O(1)` `currentColor`/`var(--*)` dark-mode recoloring, Slug 2026 GPU + `4xN` SIMD sparse-strip output, Z3/`npkprove` + NIKOS `SAFE`)

# `npksvg` Master Architecture & Parallel Implementation Blueprint

## 1. Executive Mandate & Architectural Design

**`shaglama/npksvg`** (`NPKSVG -- SVG Library in Nitpick`, initial commit `2afffbbc6902ec1535f2c98189442e1ec017eff2`, `Apache-2.0`) is Nitpick's **100% pure, zero-C, zero-I/O, deterministic SVG 2 and `.svgz` vector asset compiler**.

Following the proven two-stage separation pioneered by **`usvg` / `resvg` (`0.51`, Dec 2026)** ([linebender/resvg](https://github.com/linebender/resvg)), **Linebender `vello_svg` (`0.12`, Dec 2026)** ([linebender/vello_svg](https://github.com/linebender/vello_svg)), and **ThorVG `1.1` (Jul 2026)** ([ThorVG v1.1](https://www.thorvg.org/post/thorvg-v1-1-rising-the-standard)), `npksvg` does **not** rasterize pixels itself and does **not** expose a mutable general-purpose XML DOM. Instead, `npksvg` compiles untrusted `.svg` or `.svgz` bytes once into an immutable, pointer-free, pre-normalized **`CompiledSvgAsset`** arena containing:

1. **Closed Filled Vector Contours (`SvgContourCmd[]` in `Q26.6` / `Q16.16`)**: Every `<rect>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`, `<path>` (including W3C Appendix B.2.4 elliptical arcs `A/a`), and **every stroked contour** (expanded ahead-of-time via `kurbo`/Tiller-Hanson parallel curve offsetting with `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins, and safe `stroke-dasharray` dashing!) lowers into clean closed Bézier outlines ready for **both**:
   - **`npkvulkan` (`npkrender-gui` GPU Path)**: Public-domain **Slug 2026 / `hb-gpu`** `RGBA16I` quadratic Bézier curve + `RG16UI` band blobs for infinite-zoom crispness at 120 Hz (`0` texture-atlas re-rasterization during zoom or spinner rotation!), and
   - **`npkrender-fb` (`npkrender-gui` Software/Failover Path)**: `4xN` SIMD sparse-strip analytical trapezoid coverage spans!
2. **`O(1)` Parameterized Theme Color Slots (`SvgPaintSlot`)**: Every `currentColor` and CSS custom property `var(--npk-fg, #fallback)` / `var(--npk-accent, ...)` compiles into an indexed `SvgPaintSlot` table (`Literal`, `CurrentColor`, `ThemeVar(slot_id)`). When `npkgui` switches between Anvil Dark, Anvil Light, or High-Contrast—or highlights an active toolbar button—`npkrender-gui` recolors `1,000+` cached IDE icons in **`O(1)` uniform updates without re-parsing XML or re-expanding curves**!

---

## 2. Hardened Security Model: Seven Real XML/SVG CVEs Neutralized by Design

SVG parsers historically represent one of the highest-CVE attack surfaces in desktop and browser stacks because linking `libxml2` or allowing unbounded `<use>` graphs turns tiny 1 KB icons into multi-gigabyte bombs or arbitrary file readers:

| CVE / Incident | Affected Engine | Root Cause & Attack Payload | How `npksvg` Eliminates It by Construction |
| :--- | :--- | :--- | :--- |
| **`CVE-2026-96889`** *(RUSTSEC-2026-0305)* & **`CVE-2026-114111`** | `librsvg` / `sharp` (`libxml2`) | Heap Use-After-Free (`CWE-416`) when nested `<xi:include>` elements redeclare duplicate XML entities ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-96889/)). | Zero C `libxml2`; `<!ENTITY>` and `<xi:include>` are unconditionally rejected at token level (`ESvgForbiddenXmlConstruct`). |
| **`CVE-2026-92987`** *(CVSS 8.7)* | `roxmltree <= 0.21.1` | Quadratic $O(N^2)$ attribute/namespace duplicate scan with no per-element attribute cap ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-92987)). | `npksvg` enforces `max_attrs_per_elem <= 128` (`check_svg_security_budget`, proven `SAFE` in Section 6!) with hash-seeded duplicate check. |
| **`CVE-2026-29074`** & **`CVE-2013-1664`** | `svgo` / XML DTD parsers | 811-byte SVG recursive `<!DOCTYPE [ <!ENTITY ...> ]>` Billion Laughs OOM crash ([GHSA-xpqw-6gx7-v673](https://github.com/advisories/GHSA-xpqw-6gx7-v673)). | `npksvg` allows **only** the 5 built-in XML entities (`&lt;`, `&gt;`, `&amp;`, `&apos;`, `&quot;`) and validated Unicode scalar references (`&#...;` / `&#x...;`). |
| **`CVE-2026-45729`** | ThorVG `< 1.0.5` | Null-pointer dereference (`CWE-476`) on 6-byte truncated/malformed SVG input ([SentinelOne](https://www.sentinelone.com/vulnerability-database/cve-2026-45729/)). | Zero nullable raw pointers (`--extra-picky=no-wildx` arena indices + typed `Result` errors on truncated inputs). |
| **`CVE-2023-38633`** | `librsvg` | URL parser disagreement (`canonicalize` vs `Gio`) allowing `/etc/passwd` local file exfiltration ([Canva Engineering](https://www.canva.dev/blog/engineering/when-url-parsers-disagree-cve-2023-38633/)). | **Strict Sans-I/O Isolation**: `npksvg` performs **zero filesystem or network I/O**! External `href="file://..."` / `http://...` references are rejected unless resolved explicitly by a caller-supplied `AssetResolver` callback. |
| **`vectorcraft#3564` & ThorVG `#4244` (`<use>` DAG Bombs & Cycles)** | Pure-SVG `<use>` / `<image>` expanders | 30 levels of doubled `<use href="#gN"/>` ask for $2^{30}$ nodes without any `<!ENTITY>`; a cyclic `<use>` looped forever in ThorVG; in `vectorcraft`, where the caps were per document, a 1.8 KB SVG with `<use>` copies of base64 `data:image/svg+xml` `<image>` tags nested two deep took `2.87 GB` RAM! | **Single Global `SvgBudget`** shared across `<use>`, `<symbol>`, `<pattern>`, and nested `data:` `<image>` sub-documents: `max_use_depth <= 32`, `active_ancestor_bitset` cycle rejection, and `max_expanded_nodes <= 65,536` / `max_contour_cmds <= 262,144`! |
| **`.svgz` Gzip Bomb & `stroke-dasharray="0 0"` Hang** | SVGZ loaders & dashers | 10 KB `.svgz` inflating to 4 GB; zero-sum `dasharray="0 0"` causing `offset % 0` or infinite `0`-advance loop. | `npkcompress::gzip_decompress` gated by `max_svgz_bytes <= 16 MiB` and `max_ratio <= 100:1`; `normalize_dash_offset_q6` returns `-1` (`none`) whenever `sum <= 0`! |

---

## 3. Exact W3C SVG 2 Mathematical & Normalization Specifications

1. **Compact Path Data State Machine (SVG 2 §9.3 & §9.5)**:
   - Supports all 20 command letters (`M/m, L/l, H/h, V/v, C/c, S/s, Q/q, T/t, A/a, Z/z`), implicit `L`/`l` continuation after `M`/`m`, sign/second-dot token splitting (`"10-20.5.3"` -> `10.0, -20.5, 0.3`), and separator-free single-char `'0'`/`'1'` arc boolean flags (`"a25,25-30 0150,-25"` -> `rx=25, ry=25, rot=-30, large_arc=0, sweep=1, dx=50, dy=-25`!).
2. **Elliptical Arc (`A rx ry phi fA fS x2 y2`) -> Cubic/Quadratic Bézier Lowering (W3C Appendix B.2.4 & B.2.5)**:
   - Degeneracy rules first: `(x1, y1) == (x2, y2)` -> no-op; `rx == 0 || ry == 0` -> straight `LineTo(x2, y2)`.
   - Take `rx = |rx|, ry = |ry|`, rotate half-chord `(x1 - x2)/2, (y1 - y2)/2` by `-phi` into `(x1', y1')`, compute $\Lambda = \frac{x_1'^2}{r_x^2} + \frac{y_1'^2}{r_y^2}$, and if $\Lambda > 1$, scale $(r_x, r_y) \leftarrow \sqrt{\Lambda}(r_x, r_y)$ so center radicand $\ge 0$ identically!
   - Solve center `(cx, cy)` and angular span $(\theta_1, \Delta\theta)$, split into $n = \lceil |\Delta\theta| / (\pi/2) \rceil \in [1, 4]$ sub-arcs of angle $\delta = \Delta\theta / n$, and emit cubic segments using $k = \frac{4}{3}\tan(\delta / 4)$ (subsequently degree-reduced to `<= 0.05 px`-accurate quadratics when emitting Slug 2026 GPU curve blobs!).
3. **Deterministic Closed-Contour Stroke Expansion (`kurbo::offset`-Class)**:
   - Applies dashing first in local user space (resetting phase per subpath, duplicating odd-length `dasharray` lists per SVG 2 §13.5.6, bypassing when `normalize_dash_offset_q6 == -1`), then computes parallel offset Bézier chains at $\pm w/2$ (handling `vector-effect="non-scaling-stroke"` by factoring out CTM singular scale before offsetting!), joins (`bevel`, `round` arc, `miter` falling back to `bevel` when $1 / \sin(\theta/2) > \text{miterlimit}$ clamped to `[1, 64]`, and `miter-clip`), and caps (`butt`, `square`, `round`).
4. **`viewBox`, `objectBoundingBox` Gradients, `<clipPath>` & Luminance `<mask>`**:
   - `compute_viewbox_matrix` synthesizes exact `none` or `xMin|xMid|xMax` $\times$ `YMin|YMid|YMax` $\times$ `meet|slice` affine matrices in `Q16.16`. A `viewBox` that needs a scale above `65536x` is reported invalid and draws nothing.
   - `<linearGradient>` and `<radialGradient>` with `gradientUnits="objectBoundingBox"` compose `[bb_w, 0, 0, bb_h, bb_x, bb_y] * gradientTransform`, enforce monotonic stop offsets `stop[i] = max(stop[i], stop[i-1])`, resolve single-inheritance `href="#gradBase"` chains with cycle detection, and lower to `SvgGradientDef`, which the caller maps to `npkrender-gui::PaintSpec`.
   - `<mask>` converts RGB+A mask layers to alpha: unpremultiply, take the RGB values in the mask's `color-interpolation` space (sRGB-encoded as they are by default, linearised only for `linearRGB`), then multiply the mask alpha by the Rec. 709-weighted luminance $L = (13933 \cdot R + 46871 \cdot G + 4732 \cdot B) \gg 16$ (`0.2126, 0.7152, 0.0722` in `Q16.16`!).

---

## 4. Repository Layout & Frozen 11-Port Contract (`PORT-SVG-01..11`)

Aligning directly with `research/`, `roadmap/`, and `src/` in `shaglama/npksvg` (`2afffbb`):

```
npksvg/
├── LICENSE                                  # Existing Apache-2.0 (commit 2afffbb)
├── README.md                                # Bomb-immune SVG/SVGZ compiler, theme slots & npkrender-gui integration
├── nitpick.toml                             # Pure Nitpick (--extra-picky=no-wildx); depends on npkcompress and npkimg (npktext-shape reaches it only through SvgExternalHooks)
├── research/
│   └── NPKSVG-MASTER-BLUEPRINT.md           # This master blueprint
├── roadmap/
│   └── MILESTONES.md                        # Track A..E checklist, CVE regression suite & W3C SVG 2 conformance log
├── scripts/
│   ├── build.sh                             # npkc --extra-picky=no-wildx static builder
│   ├── verify_seed.sh                       # Phase-0 seed -O0/-O2 parity + NIKOS SAFE gate
│   └── run_resvg_corpus.sh                  # W3C/resvg UI icon & bomb-rejection golden verification suite
├── src/
│   ├── contracts/
│   │   ├── svg_types.npk                    # PORT-SVG-01: SvgAssetId, SvgBudget, AffineQ16, ViewBoxSpec, PreserveAspect, SvgPaintSlot, ESvg* errors
│   │   └── compiled_ir.npk                  # PORT-SVG-02: Pointer-free CompiledSvgAsset, SvgDrawNode (FilledPath, ClipGroup, MaskGroup, RasterImage), SvgContourCmd
│   ├── xml/
│   │   ├── svgz_inflate.npk                 # PORT-SVG-03: 0x1F 0x8B gzip sniffer + npkcompress::gzip_decompress wrapper enforcing max_bytes & 100:1 bomb ratio + UTF-8 BOM stripper
│   │   └── xml_tokenizer.npk                # PORT-SVG-04: Zero-DTD, zero-<!ENTITY>, zero-<xi:include>, depth-128, attr-128 non-recursive read-only XML arena parser
│   ├── style/
│   │   ├── css_color_vars.npk               # PORT-SVG-05: SVG 2 named colors (148 keywords), #rgb/#rrggbb/#rrggbbaa, rgb()/hsl(), currentColor & var(--*) theme-slot compiler
│   │   └── cascade_defs.npk                 # PORT-SVG-06: Presentation attr + <style> class/tag + inline style="" resolver, <defs> ID table, & global-budget cycle-safe <use>/<symbol> DAG expander
│   ├── geom/
│   │   ├── path_arc_parser.npk              # PORT-SVG-07: SVG 2 §9.3 compact path lexer ("a25,25-30 0150,-25") + basic shapes (<rect>/<circle>/<ellipse>/<polygon>) + Appendix B.2.4 Arc -> Bezier
│   │   ├── viewbox_affine.npk               # PORT-SVG-08: transform="matrix/translate/scale/rotate/skewX/skewY" parser + compute_viewbox_xmid_ymid_meet/slice Q16.16 synthesizer
│   │   ├── dash_stepper.npk                 # PORT-SVG-09: normalize_dash_offset_q6 + apply_dash_pattern per-subpath arc-length dasher
│   │   └── stroke_dash_expand.npk           # PORT-SVG-09: kurbo-style parallel Bezier stroke-to-fill contour expander (caps, joins, miterlimit, non-scaling-stroke)
│   ├── lower/
│   │   ├── gradient_clip_mask.npk           # Gradient, <clipPath>, <g opacity> & luminance <mask> lowering into CompiledSvgAsset
│   │   ├── scene_emitter.npk                # PORT-SVG-10: Lowers CompiledSvgAsset + runtime ThemePalette -> flat SvgSceneSink records that npkgui replays into npkrender-gui::SceneBuilder (Slug 2026 quadratics & 4xN sparse strips, O(1) theme recolor!)
│   │   ├── binary_svg_cache.npk             # NPKSVGB1 pre-compiled CompiledSvgAsset serializer/loader (XXH64 checksum)
│   │   ├── hit_test_svg.npk                 # Point-in-fill & point-in-stroke Q26.6 hit-tester
│   │   └── text_image_hooks.npk             # PORT-SVG-11: Optional <text>/<tspan> outline hook (caller supplies npktext-shape PORT-SHAPE-13 shaping + PORT-SHAPE-08 outlines; no import) & inline data:image/png;base64 hook (via npkimg, sharing global SvgBudget!)
│   └── seed/
│       └── npksvg_seed.npk                  # Phase-0 executable contract & NIKOS proof harness (Section 7)
├── tools/
│   └── npksvgc_cli.npk                      # npksvgc AOT compiler: icon directory -> .npksvgb bundle
└── tests/
    ├── test_xml_use_bombs_cve.npk           # CVE-2026-96889, CVE-2026-92987, CVE-2026-29074, CVE-2026-45729, CVE-2023-38633 & .svgz bomb tests
    ├── test_path_arc_w3c.npk                # W3C compact path grammar, single-bit arc flags, Lambda > 1 small-radius scaling, & rx=0 degenerate arcs
    ├── test_stroke_dash_joins.npk           # dasharray="0 0" zero-sum guard, odd-length dash duplication, negative dashoffset, miter/bevel/round/non-scaling-stroke
    ├── test_lucide_tabler_theme_golden.npk  # Compiles 250 Lucide/Tabler/Codicons IDE icons + technical diagrams -> verifies O(1) dark/light recolor & Vulkan/FB PSNR >= 42 dB golden frames!
    ├── test_nested_data_uri_bomb.npk        # 30-level <use>, cyclic <use> & nested data:image/svg+xml amplification against the global SvgBudget
    ├── test_svg_zoom_invariance.npk         # 16..512 px renders from one CompiledSvgAsset
    ├── test_svg_fuzz_50k.npk                # 50,000-input deterministic byte/grammar fuzzer
    └── test_nikos_svg_proofs.sh             # SROA -> ikos-pp -> ikos-analyzer over the seed, tokenizer & viewBox modules
```

| Port ID | Module Path | Key Exported Contracts | Consumers |
| :--- | :--- | :--- | :--- |
| **`PORT-SVG-01`** | `src/contracts/svg_types.npk` | `SvgAssetId`, `SvgBudget`, `AffineQ16`, `ViewBoxSpec`, `SvgPaintSlot`, `ThemeSlotPalette`, `ESvg*` | All `npksvg` tracks, `npkrender-gui`, `npkgui` |
| **`PORT-SVG-02`** | `src/contracts/compiled_ir.npk` | `CompiledSvgAsset`, `SvgDrawNode`, `SvgContourCmd`, `SvgGradientDef` | `PORT-SVG-10`, `npkrender-gui::AssetLedger` |
| **`PORT-SVG-03`** | `src/xml/svgz_inflate.npk` | `unwrap_svg_or_svgz_utf8` (BOM strip + `100:1` capped `npkcompress` gzip inflate) | `PORT-SVG-04`, `PORT-SVG-10` |
| **`PORT-SVG-04`** | `src/xml/xml_tokenizer.npk` | `XmlArenaTree`, `parse_hardened_svg_xml`, `check_svg_security_budget` | `PORT-SVG-06` |
| **`PORT-SVG-05`** | `src/style/css_color_vars.npk` | `parse_svg_color_or_slot`, `parse_inline_style_decls`, `SVG_NAMED_COLORS_148` | `PORT-SVG-06` |
| **`PORT-SVG-06`** | `src/style/cascade_defs.npk` | `resolve_svg_tree_and_expand_use` (cycle bitset + global `65,536` expanded-node budget) | `PORT-SVG-10` |
| **`PORT-SVG-07`** | `src/geom/path_arc_parser.npk` | `parse_svg_path_d`, `arc_endpoint_to_cubics_q16`, `shape_to_path_cmds` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-08`** | `src/geom/viewbox_affine.npk` | `parse_transform_list`, `compute_viewbox_matrix_q16`, `compute_viewbox_xmid_ymid_meet` | `PORT-SVG-09`, `PORT-SVG-10` |
| **`PORT-SVG-09`** | `src/geom/dash_stepper.npk`, `src/geom/stroke_dash_expand.npk` | `normalize_dash_offset_q6`, `apply_dash_pattern`, `expand_stroke_to_filled_contours` | `PORT-SVG-10` |
| **`PORT-SVG-10`** | `src/lower/scene_emitter.npk` | `compile_svg_bytes`, `emit_compiled_svg_to_scene` (`O(1)` `ThemeSlotPalette` binding!), `SvgSceneSink` (`npksvg`'s own record type: `npkrender-gui` is built after `npksvg`, so it is never imported here) | `npkrender-gui`, `npkgui::Icon` / `Canvas` |
| **`PORT-SVG-11`** | `src/lower/text_image_hooks.npk` | `SvgExternalHooks` (`npktext-shape` `<text>` shaper + `npkimg` base64 PNG/WebP/JPEG decoder) | `PORT-SVG-10` |

---

## 5. Parallel Zero-Collision Work-Package Breakdown (`26` WPs Across 5 Tracks)

After Phase 0 (`WP-SVG-01..02`), **5 parallel worker seats (`Track A..E`)** execute concurrently with zero overlapping writable files:

| WP ID | Track | Exclusive Writable File Path(s) | Exact Deliverable & Technical Invariants | Depends On | Gate(s) |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`WP-SVG-01`** | **Phase 0** | `nitpick.toml`, `src/contracts/svg_types.npk`, `src/contracts/compiled_ir.npk` | `SvgBudget` (`max_xml_depth=128`, `max_attrs=128`, `max_use_depth=32`, `max_expanded_nodes=65536`), `SvgPaintSlot`, pointer-free `CompiledSvgAsset`, zero `DEF-235` banned words. | — | `AT-SVG-01` |
| **`WP-SVG-02`** | **Phase 0** | `scripts/build.sh`, `scripts/verify_seed.sh`, `src/seed/npksvg_seed.npk` | Out-of-tree `--extra-picky=no-wildx` builder + Phase-0 `-O0 == -O2` static ELF & NIKOS `SAFE` verification runner. | `WP-SVG-01` | `AT-SVG-02` |
| **`WP-SVG-03`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/svgz_inflate.npk` | Leading `0x1F 0x8B 0x08` `.svgz` detector streaming through `npkcompress::PORT-CMP-06` with incremental `16 MiB` output & `100:1` ratio abort + `0xEF 0xBB 0xBF` UTF-8 BOM stripper. | `WP-SVG-01` | `AT-SVG-03` |
| **`WP-SVG-04`** | **Track A** *(Hardened XML & SVGZ)* | `src/xml/xml_tokenizer.npk` | Non-recursive slice-indexed `XmlArenaTree`: rejects `<!ENTITY>` & `<xi:include>` unconditionally, decodes 5 predefined entities + validated `&#...;`/`&#x...;` scalar refs, enforces `depth <= 128` & `attrs <= 128` (`CVE-2026-92987`). | `WP-SVG-03` | `AT-SVG-04`, `AT-SVG-05` |
| **`WP-SVG-05`** | **Track A** *(Hardened XML & SVGZ)* | `tests/test_xml_use_bombs_cve.npk` | Security regression suite covering `CVE-2026-96889`, `CVE-2026-92987`, `CVE-2026-29074`, `CVE-2026-45729` (0..8 byte inputs), `CVE-2023-38633` external URIs, and 1000:1 `.svgz` gzip bombs. | `WP-SVG-04` | `AT-SVG-03..05` |
| **`WP-SVG-06`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/css_color_vars.npk` | Binary-searched 148 W3C SVG color keywords, `#rgb`/`#rgba`/`#rrggbb`/`#rrggbbaa`, `rgb()`/`hsl()`, length unit resolver (`px`, `pt`, `pc`, `mm`, `cm`, `in`, `%`, `em`), and `currentColor` + `var(--name, fallback)` `SvgPaintSlot` compiler! | `WP-SVG-01` | `AT-SVG-07` |
| **`WP-SVG-07`** | **Track B** *(CSS, Vars & `<use>` DAG)* | `src/style/cascade_defs.npk` | Specificity-ordered style cascade (`presentation attr < <style> tag/class/#id < inline style=""`), `<defs>` ID hashmap, `<linearGradient>`/`<radialGradient>` `href` chain resolver, and global-budget `<use>`/`<symbol>` DAG expander (`visited` cycle mask + `65,536` node cap!). | `WP-SVG-04`, `WP-SVG-06` | `AT-SVG-06`, `AT-SVG-08` |
| **`WP-SVG-08`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/path_arc_parser.npk` | SVG 2 §9.3 compact path lexer (`10-20.5.3`, single-char `'0'`/`'1'` arc flags, implicit `M->L` / `m->l`, `S/s` & `T/t` reflection), basic-shape -> path normalizer (`<rect rx ry>`, `<circle>`, `<ellipse>`, `<line>`, `<polyline>`, `<polygon>`), and Appendix B.2.4 elliptical arc -> cubic Bézier converter ($\Lambda > 1$ radius scale-up!). | `WP-SVG-01` | `AT-SVG-09`, `AT-SVG-10` |
| **`WP-SVG-09`** | **Track C** *(Path, Arc & ViewBox)* | `src/geom/viewbox_affine.npk` | `transform` list parser (`matrix`, `translate`, `scale`, `rotate(a [cx cy])`, `skewX`, `skewY`) + full `viewBox` & `preserveAspectRatio` (`none`, `9` alignments $\times$ `meet\|slice`) `Q16.16` matrix synthesizer. | `WP-SVG-01` | `AT-SVG-11` |
| **`WP-SVG-10`** | **Track C** *(Path, Arc & ViewBox)* | `tests/test_path_arc_w3c.npk` | W3C SVG 2 path & arc torture suite testing compact numbers, `rx=0`/`p1==p2` degeneracies, $\Lambda = 4.2$ under-sized radii, and all 19 `preserveAspectRatio` modes. | `WP-SVG-08`, `WP-SVG-09` | `AT-SVG-09..11` |
| **`WP-SVG-11`** | **Track D** *(Dashing & Stroking)* | `src/geom/dash_stepper.npk` | Per-subpath arc-length Bézier dasher using Gauss-Legendre 5-point `Q16.16` arc-length quadrature, odd-length `dasharray` doubling, and `normalize_dash_offset_q6` (`"0 0"` -> `none` bypass!). | `WP-SVG-08` | `AT-SVG-12` |
| **`WP-SVG-12`** | **Track D** *(Dashing & Stroking)* | `src/geom/stroke_dash_expand.npk` | `kurbo`-inspired closed-contour stroke expander: cusp subdivision, parallel cubic/quadratic offset fitting (`<= 0.05 px` error), `butt`/`round`/`square` caps, `miter`/`miter-clip`/`round`/`bevel` joins (`miterlimit` clamped `[1, 64]`), and `vector-effect="non-scaling-stroke"`. | `WP-SVG-09`, `WP-SVG-11` | `AT-SVG-13`, `AT-SVG-14` |
| **`WP-SVG-13`** | **Track D** *(Dashing & Stroking)* | `tests/test_stroke_dash_joins.npk` | Verifies closed winding-consistent stroke contours across sharp $3^\circ$ miter spikes, `"0 0"` & negative dasharrays, self-intersecting cusps, and anisotropic `non-scaling-stroke` viewports. | `WP-SVG-12` | `AT-SVG-12..14` |
| **`WP-SVG-14`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/gradient_clip_mask.npk` | Lowers `objectBoundingBox` & `userSpaceOnUse` `<linearGradient>`/`<radialGradient>` (`pad`/`reflect`/`repeat`, monotonic stops), `<clipPath>` (`clipPathUnits`), `<g opacity>`, and Rec. 709-weighted luminance `<mask>` layers into `CompiledSvgAsset`. | `WP-SVG-01`, `WP-SVG-09` | `AT-SVG-15`, `AT-SVG-16` |
| **`WP-SVG-15`** | **Track E** *(Scene Lowering & Hooks)* | `src/lower/text_image_hooks.npk` | Zero-I/O `<text>`/`<tspan>` (`dx`, `dy`, `text-anchor: start\|middle\|end`) shaper hook into `npktext-shape` outlines + inline `data:image/{png,webp,jpeg};base64` decoder hook via `npkimg` (deducting nested `data:image/svg+xml` nodes from the **parent `SvgBudget`** to defeat `vectorcraft#3564`!). | `WP-SVG-01` | `AT-SVG-17` |
| **`WP-SVG-16`** | **Integration** | `src/lower/scene_emitter.npk` | Unified `compile_svg_bytes` + `emit_compiled_svg_to_scene`: cubic-to-quadratic reducer for Slug 2026 GPU curve blobs, `4xN` sparse-strip emitter for `npkrender-fb`, and **`O(1)` `ThemeSlotPalette`** runtime color resolver! | `WP-SVG-07`, `WP-SVG-12`, `WP-SVG-14`, `WP-SVG-15` | `AT-SVG-18`, `AT-SVG-19` |
| **`WP-SVG-17`** | **Integration** | `src/lower/binary_svg_cache.npk` | Zero-parse AOT binary serializer (`NPKSVGB1` magic + `XXH64` checksum) so `nitpick-ide` can embed pre-compiled `CompiledSvgAsset` icon packs directly into `.rodata` (`0 us` startup XML parse!). | `WP-SVG-16` | `AT-SVG-20` |
| **`WP-SVG-18`** | **Integration** | `tests/test_lucide_tabler_theme_golden.npk`, `scripts/run_resvg_corpus.sh` | Compiles 250 UI icons (Lucide, Tabler, Codicons) + complex multi-gradient/clipped technical diagrams -> renders on both `npkvulkan` (`lavapipe` Slug 2026) and `npkrender-fb` (`4xN` sparse strips), verifying `PSNR >= 42 dB` parity and `0`-parse dark/light theme swap! | `WP-SVG-16`, `WP-SVG-17` | `AT-SVG-18..20` |
| **`WP-SVG-19`** | **Polish & Proof** | `tests/test_nested_data_uri_bomb.npk` | Explicitly tests 30-level and cyclic `<use>` graphs plus 2-level and 4-level nested base64 `data:image/svg+xml` `<image>` + `<use>` amplification (`vectorcraft#3564` reproducer) -> proves global `SvgBudget` halts cleanly at `65,536` nodes (`< 8 MiB` RAM). | `WP-SVG-15`, `WP-SVG-16` | `AT-SVG-06`, `AT-SVG-17` |
| **`WP-SVG-20`** | **Polish & Proof** | `tests/test_svg_zoom_invariance.npk` | Renders compiled `CompiledSvgAsset` icons at `16 px`, `32 px`, `128 px`, and `512 px` (`scale_120 = 120..360`) -> verifies zero pixelation and `0` XML re-parses across scales. | `WP-SVG-16` | `AT-SVG-19` |
| **`WP-SVG-21`** | **Polish & Proof** | `tests/test_svg_fuzz_50k.npk` | `50,000`-input deterministic byte/grammar fuzzer mutating XML tags, path `d` strings, transforms, and gradients (`0` traps, `0` OOB, `0` infinite loops). | `WP-SVG-16` | `AT-SVG-22` |
| **`WP-SVG-22`** | **Polish & Proof** | `src/lower/hit_test_svg.npk` | Exact point-in-fill (winding/even-odd ray cast) and point-in-expanded-stroke `Q26.6` hit-tester so interactive SVG diagrams/charts in `npkgui` support per-path hover and click events! | `WP-SVG-16` | `AT-SVG-21` |
| **`WP-SVG-23`** | **Polish & Proof** | `tools/npksvgc_cli.npk` | Standalone AOT CLI compiler (`npksvgc icons/*.svg -o icons_pack.npksvgb`) packing an entire IDE icon directory into a single `XXH64`-verified binary bundle. | `WP-SVG-17` | `AT-SVG-20` |
| **`WP-SVG-24`** | **Polish & Proof** | `tests/test_nikos_svg_proofs.sh` | Runs `SROA -> ikos-pp -> ikos-analyzer` across `npksvg_seed.npk`, `xml_tokenizer.npk`, and `viewbox_affine.npk` (`0` unsafe, `0` warnings). | `WP-SVG-04`, `WP-SVG-09` | `AT-SVG-02` |
| **`WP-SVG-25`** | **Polish & Proof** | `roadmap/MILESTONES.md` | Complete 26-WP, 11-Port, 22-Gate signoff, CVE defense matrix & `resvg` parity ledger. | `WP-SVG-18..24` | `AT-SVG-01..22` |
| **`WP-SVG-26`** | **Polish & Proof** | `README.md` | Developer documentation for `compile_svg_bytes`, `ThemeSlotPalette` `currentColor`/`var(--*)` theming, `npksvgc` AOT icon bundles, and interactive SVG hit-testing. | `WP-SVG-25` | `AT-SVG-22` |

---

## 6. Machine-Checkable Acceptance Gates (`AT-SVG-01..22`)

1. **`AT-SVG-01` (100% Pure Nitpick & Zero-Wildx)**: Entire repository compiles under `npkc --extra-picky=no-wildx` with `0` C dependencies and `0` `DEF-235` banned identifiers.
2. **`AT-SVG-02` (NIKOS Formal Soundness `SAFE`)**: Security budget, dash normalizer, and `viewBox` fixed-point modules pass `SROA -> ikos-pp -> ikos-analyzer` with `0` errors and `0` warnings (`SAFE`).
3. **`AT-SVG-03` (`.svgz` Bomb Protection & UTF-8 BOM Handling)**: Valid `.svgz` files inflate transparently via `npkcompress`; `> 100:1` ratio or `> 16 MiB` `.svgz` bombs abort immediately (`ESvgCompressionBomb`).
4. **`AT-SVG-04` (Zero-DTD / Zero-`<!ENTITY>` / Zero-`<xi:include>` Quarantine)**: 100% of XXE, Billion Laughs (`CVE-2013-1664`, `CVE-2026-29074`), and `xi:include` (`CVE-2026-96889`, `CVE-2023-38633`) payloads reject at lex time with `0` filesystem or network syscalls.
5. **`AT-SVG-05` (`CVE-2026-92987` Attribute & Depth Bounds)**: Elements with `> 128` attributes or XML trees deeper than `128` levels reject in `O(1)` bounded time without recursion.
6. **`AT-SVG-06` (Global `<use>` & Nested Data-URI DAG Budget)**: Circular `<use>` chains (ThorVG `#4244`) and 30-level exponential `<use>` / nested `data:image/svg+xml` bombs (`vectorcraft#3564`) terminate cleanly at `65,536` nodes.
7. **`AT-SVG-07` (`currentColor` & `var(--*)` Theme-Slot Compilation)**: All 148 W3C named colors plus `currentColor` and `var(--npk-*, fallback)` parse deterministically into `SvgPaintSlot` records.
8. **`AT-SVG-08` (CSS Cascade Specificity Parity)**: Inline `style=""` overrides `<style>` class/tag selectors, which override presentation attributes, matching W3C SVG 2 cascade precedence.
9. **`AT-SVG-09` (Compact Path Grammar Completeness)**: Dense separator-free path strings (`"M10-20.5.3a25,25-30 0150,-25z"`) tokenize identically to `usvg` reference vectors.
10. **`AT-SVG-10` (Appendix B.2.4 Elliptical Arc Exactness)**: Degenerate (`rx=0`, `p1==p2`) and under-sized-radius ($\Lambda > 1$) arcs convert to smooth cubic/quadratic Béziers within `<= 0.05 px` of analytical ellipses.
11. **`AT-SVG-11` (`viewBox` & 19-Mode `preserveAspectRatio` Exactness)**: All `meet`, `slice`, and `none` viewport matrices match exact rational references within `<= 2/64 px` (`2 Q26.6` LSB) for `viewBox` extents and origins up to `512` user units; beyond that the error grows in proportion, because the scale carries `16` fractional bits.
12. **`AT-SVG-12` (`stroke-dasharray="0 0"` & Negative Offset Safety)**: Zero-sum dash patterns return `-1` (`none`, zero loops/divisions by zero), odd dash arrays double per spec, and negative `dashoffset` wraps cleanly into `[0, sum)`.
13. **`AT-SVG-13` (Closed-Contour Stroke Expansion Quality)**: Expanded `butt`/`round`/`square` caps and `miter`/`miter-clip`/`round`/`bevel` joins produce watertight closed `SvgContourCmd` contours free of cusp spikes.
14. **`AT-SVG-14` (`vector-effect="non-scaling-stroke"` Invariance)**: Non-scaling strokes retain exact target pixel thickness under `10x` anisotropic viewport stretching.
15. **`AT-SVG-15` (`objectBoundingBox` Gradient & Monotonic Stop Lowering)**: Out-of-order gradient stops clamp monotonically and compose `bbox * gradientTransform` accurately for linear and radial paints.
16. **`AT-SVG-16` (`<clipPath>`, Isolated `<g opacity>` & Rec. 709 `<mask>`)**: Group opacity composites as an isolated layer (never double-blending overlapping children) and luminance masks match Rec. 709 weights.
17. **`AT-SVG-17` (`<text>` & Embedded Raster Hook Integration)**: `<text>` lowers cleanly via `npktext-shape` outlines and base64 PNG/WebP `<image>` embeds decode via `npkimg` under the shared `SvgBudget`.
18. **`AT-SVG-18` (`O(1)` Zero-Reparse Dark/Light Theme Recoloring)**: Switching `ThemeSlotPalette` across `250` compiled IDE icons performs `0` XML tokenizations, `0` heap allocations, and completes in `< 50 us`.
19. **`AT-SVG-19` (`npkvulkan` Slug 2026 <-> `npkrender-fb` Sparse-Strip Parity)**: Compiled 250-icon + diagram corpus renders within `PSNR >= 42.0 dB` across GPU Slug curves and CPU SIMD sparse strips, and `-O0 == -O2` SHA-256 bit-exact per backend.
20. **`AT-SVG-20` (`NPKSVGB1` Pre-Compiled `.rodata` Bundle Integrity)**: `XXH64`-protected binary bundles load in `O(1)` slice validation and reject single-bit corruption cleanly.
21. **`AT-SVG-21` (Vector Hit-Test Accuracy)**: `hit_test_svg` distinguishes interior fills (`NonZero` vs `EvenOdd`), hollow stroked rings, and transparent gaps accurately to `1/64 px`.
22. **`AT-SVG-22` (`50,000`-Input Fuzzer Resilience)**: 50k mutated `.svg`/`.svgz` inputs complete with `0` crashes, `0` `IntOverflow`/`DivByZero` traps, and `0` memory leaks.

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
