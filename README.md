# npksvg

An SVG compiler for the [npkgui](https://github.com/shaglama/npkgui) stack, in [Nitpick](https://github.com/alternative-intelligence-cp/nitpick), without C libraries. It will turn SVG and SVGZ files into a compact list of filled shapes, paints and clips that a renderer can draw at any size. It draws no pixels itself.

**In work.** Nothing here can be used yet. The [execution order](https://github.com/shaglama/npkgui/blob/main/roadmap/EXECUTION-ORDER.md) shows what is done.

## What it will do

- Paths, shapes, arcs and strokes become closed contours in fixed point, with every cap, join and dash worked out ahead of time.
- Gradients, clips, masks, `use` and CSS properties are resolved once, so that a change of theme needs no new parse.
- Files are untrusted input: depth, size, references and work have limits, nothing is loaded from elsewhere, and scripts are never run.
- No floating point: the same file gives the same bytes on every machine.

[npkcompress](https://github.com/shaglama/npkcompress) unpacks SVGZ. [npkrender-scene](https://github.com/shaglama/npkrender-scene) draws the result, and [npktext-shape](https://github.com/shaglama/npktext-shape) finds SVG glyphs in fonts.

## What's here

| | |
|---|---|
| [Blueprint](research/NPKSVG-MASTER-BLUEPRINT.md) | The design, the interfaces that others rely on, the work packages and their acceptance tests |
| [Phase 0](roadmap/PHASE0-CHECKLIST.md) | Where to begin |
| `src/seed` | Small programs that pin down the riskiest arithmetic of the plan |

`scripts/ci.sh` runs every test. It needs Linux on x86-64, `npkc`, LLVM 20.1.8, Python 3.14 and NIKOS, and [npkcompress](https://github.com/shaglama/npkcompress) and
[npkimg](https://github.com/shaglama/npkimg) next to this repository. `python3 tests/assets.py` fetches the drawings that the tests use, and `python3 tests/suite.py --references` resvg.

## License

Apache-2.0. See [LICENSE](LICENSE).
