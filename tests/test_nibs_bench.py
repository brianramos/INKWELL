"""Team D footprint micro-benchmark (slow): calls the tool vtables directly,
without the fluid, so it measures only the nib physics and rasterisation.
Acceptance: a pointed-nib footprint call costs < 2 us on average."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

BENCH = r'''
#include "iw_internal.h"
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
int main(void) {
    iw_sim_config cfg = {0}; cfg.width_mm = 120; cfg.height_mm = 80; cfg.dpi = 400; cfg.seed = 3; cfg.threads = 1;
    iw_sim *s = iw_sim_create(&cfg);
    iw_kv pk[] = {{"tooth", 0.35}, {"tooth_height", 0.007}, {"tooth_scale", 0.22}};
    iw_paper_set(s, pk, 3);
    iw_kv ik[] = {{"viscosity", 9}, {"surface_tension", 48}};
    int ink = iw_ink_define(s, "india", ik, 2);
    const char *types[] = {"pointed-nib", "broad-nib", "quill", "technical-pen"};
    iw_kv tk[] = {{"reservoir", 5000}, {"capacity", 5000}, {"width", 2.0}, {"tube_diameter", 0.35}};
    iw_footprint fp; iw_fp_init(&fp, 4096);
    for (int ti = 0; ti < 4; ++ti) {
        iw_tool *t = iw_tool_create(s, types[ti], tk, 4);
        double px = s->px_mm, T = 0, x = 10, y = 10;
        int n = 0, cap = 400000; iw_sample *smp = calloc(cap, sizeof *smp);
        for (int k = 0; k < cap; ++k) {
            double u = k * 0.3 * px, xx = 10 + fmod(u, 100.0), yy = 10 + 25 * floor(u / 100.0) + 6 * sin(u * 0.4);
            if (yy > 75) break;
            double dx = xx - x, dy = yy - y, dt = fmax(hypot(dx, dy) / 60.0, 1e-6);
            T += dt; x = xx; y = yy;
            iw_sample *a = &smp[n++];
            a->t = T; a->x = x; a->y = y; a->F = 0.05 + 0.9 * fmax(0, sin(u * 0.4));
            a->tilt = ti == 3 ? 0.1 : 0.75; a->azimuth = 1.57; a->vx = dx / dt; a->vy = dy / dt;
        }
        double best = 1e9;
        for (int rep = 0; rep < 3; ++rep) {
            iw_tool_load(t, s, ink, 5, 0.5, 0.2);
            t->vt->pen_down(t->st, s, &smp[0]);
            double t0 = now();
            for (int k = 1; k < n; ++k) t->vt->footprint(t->st, s, &smp[k - 1], &smp[k], smp[k].t - smp[k - 1].t, &fp);
            if (rep > 0 && now() - t0 < best) best = now() - t0;
            t->vt->pen_up(t->st, s, &smp[n - 1]);
        }
        printf("%s %.4f\n", types[ti], 1e6 * best / (n - 1));
        free(smp);
    }
    return 0;
}
'''


@pytest.mark.slow
def test_footprint_cost(tmp_path):
    if not shutil.which("gcc"):
        pytest.skip("gcc not available")
    src = tmp_path / "bench.c"
    src.write_text(BENCH)
    exe = tmp_path / "bench"
    subprocess.run(["gcc", "-O2", f"-I{ROOT / 'src'}", str(src), f"-L{ROOT / 'lib'}", "-linkwell", "-lm",
                    "-fopenmp", "-o", str(exe)], check=True)
    env = dict(os.environ, LD_LIBRARY_PATH=str(ROOT / "lib"), OMP_NUM_THREADS="1")
    out = subprocess.run([str(exe)], env=env, capture_output=True, text=True, check=True).stdout
    cost = {m.group(1): float(m.group(2)) for m in re.finditer(r"(\S+) ([0-9.]+)", out)}
    print(cost)
    assert cost["pointed-nib"] < 2.0
    assert cost["technical-pen"] < 2.0
    assert max(cost.values()) < 6.0
