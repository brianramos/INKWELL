/* iw_shade.c -- final image formation ("the scanner"). OWNER: core.
 * Per sim tile: paper linear RGB (Team B) x 10^-OD (Team C) + sheen;
 * supersample down, scanner noise, sRGB encode, ordered dither, 8 bit.
 * Untouched tiles get transient paper (not stored). Parallel over tiles. */
#include "iw_internal.h"
#ifdef _OPENMP
#include <omp.h>
#endif

static inline double srgb_encode(double v) {
    v = v < 0 ? 0 : (v > 1 ? 1 : v);
    return v <= 0.0031308 ? 12.92 * v : 1.055 * pow(v, 1 / 2.4) - 0.055;
}

int iw_render(iw_sim *s, const iw_shade_params *sp_in, int ox0, int oy0, int ow, int oh, uint8_t *out) {
    iw_shade_params sp = *sp_in;
    int ss = sp.supersample < 1 ? 1 : sp.supersample;
    if (IW_TILE % ss) { fprintf(stderr, "iw_render: supersample must divide %d\n", IW_TILE); return 0; }
    double L[3] = {sp.light_dir[0], sp.light_dir[1], sp.light_dir[2]};
    double ln = sqrt(L[0] * L[0] + L[1] * L[1] + L[2] * L[2]);
    if (ln < 1e-9) { L[0] = -0.35; L[1] = -0.35; L[2] = 0.87; ln = 1; }
    for (int k = 0; k < 3; ++k) L[k] /= ln;
    double expo = sp.exposure > 0 ? sp.exposure : 1.0;
    int nc = sp.gray ? 1 : 3;
    /* make sure wet tiles have paper (serial) */
    int sx0 = ox0 * ss, sy0 = oy0 * ss, sx1 = (ox0 + ow) * ss, sy1 = (oy0 + oh) * ss;
    int tx0 = sx0 >> IW_TILE_SHIFT, ty0 = sy0 >> IW_TILE_SHIFT;
    int tx1 = (sx1 - 1) >> IW_TILE_SHIFT, ty1 = (sy1 - 1) >> IW_TILE_SHIFT;
    int ntt = (tx1 - tx0 + 1) * (ty1 - ty0 + 1);
    const double dither[16] = {0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5};
    uint64_t seed = iw_sim_seed(s) ^ 0x5ca11e7ULL;

    #pragma omp parallel for schedule(dynamic) num_threads(s->cfg.threads)
    for (int k = 0; k < ntt; ++k) {
        int tx = tx0 + k % (tx1 - tx0 + 1), ty = ty0 + k / (tx1 - tx0 + 1);
        float *rgb = malloc(sizeof(float) * 3 * IW_TILE_PX);
        float *od = malloc(sizeof(float) * 3 * IW_TILE_PX);
        float *sheen = malloc(sizeof(float) * IW_TILE_PX);
        float *pbuf = NULL;
        iw_tile tmp, *t = iw_sim_tile(s, tx, ty);
        iw_tile *use = t;
        if (!t) { free(rgb); free(od); free(sheen); continue; }
        if (!(t->flags & IW_TF_PAPER)) {             /* transient paper */
            pbuf = malloc(sizeof(float) * IW_P_NFIELDS * IW_TILE_PX);
            iw_tile_paper_transient(s, tx, ty, &tmp, pbuf);
            use = &tmp;
        }
        iw_paper_appearance_tile(s, use, L, rgb);
        int wet = (t->flags & IW_TF_WET) != 0;
        if (wet) iw_ink_optics_tile(s, t, od, sheen);
        if (wet)
            for (int i = 0; i < IW_TILE_PX; ++i)
                for (int c = 0; c < 3; ++c) {
                    double r = rgb[3 * i + c] * pow(10.0, -od[3 * i + c]) + 0.04 * sheen[i];
                    rgb[3 * i + c] = (float)r;
                }
        /* downsample + encode into out */
        int otile = IW_TILE / ss;
        for (int oj = 0; oj < otile; ++oj) {
            int gy = ty * otile + oj; if (gy < oy0 || gy >= oy0 + oh) continue;
            for (int oi = 0; oi < otile; ++oi) {
                int gx = tx * otile + oi; if (gx < ox0 || gx >= ox0 + ow) continue;
                double acc[3] = {0, 0, 0};
                for (int a = 0; a < ss; ++a) for (int b = 0; b < ss; ++b) {
                    int li = (oj * ss + a) * IW_TILE + (oi * ss + b);
                    for (int c = 0; c < 3; ++c) acc[c] += rgb[3 * li + c];
                }
                double nz = 0;
                if (sp.noise > 0) {
                    double u1 = iw_hash_unit(seed, gx, gy) + 1e-12, u2 = iw_hash_unit(seed + 1, gx, gy);
                    nz = sp.noise * sqrt(-2 * log(u1)) * cos(2 * M_PI * u2);
                }
                double d = (dither[(gy & 3) * 4 + (gx & 3)] + 0.5) / 16.0 - 0.5;
                size_t o = ((size_t)(gy - oy0) * ow + (gx - ox0)) * nc;
                if (nc == 1) {
                    double lum = (0.2126 * acc[0] + 0.7152 * acc[1] + 0.0722 * acc[2]) / (ss * ss);
                    double v = srgb_encode(lum * expo + nz) * 255.0 + d;
                    out[o] = (uint8_t)iw_clamp(floor(v + 0.5), 0, 255);
                } else {
                    for (int c = 0; c < 3; ++c) {
                        double v = srgb_encode(acc[c] / (ss * ss) * expo + nz) * 255.0 + d;
                        out[o + c] = (uint8_t)iw_clamp(floor(v + 0.5), 0, 255);
                    }
                }
            }
        }
        free(rgb); free(od); free(sheen); free(pbuf);
    }
    return 1;
}
