"""INKWELL: physically based black ink on paper, driven by NIB markup.

    python3 -m inkwell render examples/hello.nib -o out/hello.png

Python API (stable surface; see ARCHITECTURE.md section 9):
    inkwell.nib.load(path) / loads(text) -> canonical NIB-JSON dict
    inkwell.render.build(doc, dpi=None) -> Sim      (simulate)
    inkwell.render.render_file(src, out, ...)       (simulate + PNG)
    inkwell.sim.Sim                                 (direct low-level control)
    inkwell.draw                                    (illustrator library -> NIB)
"""
__version__ = "2.1.0"
NIB_VERSION = 0
