/* iw_footprint.c -- footprint buffers and anti-aliased rasterisers.
 * OWNER: core. Coverage is computed with 4x4 supersampling per pixel
 * (exact enough for stamps; teams may add analytic rasterisers here via RFC). */
#include "iw_internal.h"

void iw_fp_init(iw_footprint *fp, int cap) {
    memset(fp, 0, sizeof *fp);
    fp->cap = cap;
    fp->flow = calloc(cap, sizeof(float));
    fp->pressure = calloc(cap, sizeof(float));
    fp->pickup = calloc(cap, sizeof(float));
    fp->drag = calloc(cap, sizeof(float));
    fp->pig_scale = fp->dye_scale = 1.0;
}
void iw_fp_free(iw_footprint *fp) {
    free(fp->flow); free(fp->pressure); free(fp->pickup); free(fp->drag);
    memset(fp, 0, sizeof *fp);
}
int iw_fp_begin(iw_footprint *fp, int x0, int y0, int w, int h) {
    if (w <= 0 || h <= 0) { fp->w = fp->h = 0; return 0; }
    if (w * h > fp->cap) {
        int cap = w * h;
        fp->flow = realloc(fp->flow, cap * sizeof(float));
        fp->pressure = realloc(fp->pressure, cap * sizeof(float));
        fp->pickup = realloc(fp->pickup, cap * sizeof(float));
        fp->drag = realloc(fp->drag, cap * sizeof(float));
        fp->cap = cap;
    }
    fp->x0 = x0; fp->y0 = y0; fp->w = w; fp->h = h;
    size_t n = (size_t)w * h * sizeof(float);
    memset(fp->flow, 0, n); memset(fp->pressure, 0, n);
    memset(fp->pickup, 0, n); memset(fp->drag, 0, n);
    fp->sx = fp->sy = 0; fp->pig_scale = fp->dye_scale = 1.0; fp->solvent_only = 0;
    return 1;
}
static float *arr(iw_footprint *fp, int which) {
    switch (which) { case 0: return fp->flow; case 1: return fp->pressure;
                     case 2: return fp->pickup; default: return fp->drag; }
}
void iw_fp_ellipse(iw_footprint *fp, int which, double cx, double cy,
                   double ra, double rb, double ang, double value) {
    float *a = arr(fp, which);
    if (ra < 1e-6 || rb < 1e-6) return;
    double ca = cos(ang), sa = sin(ang);
    double ext = fmax(ra, rb) + 1.0;
    int i0 = (int)floor(cx - ext) - fp->x0, i1 = (int)ceil(cx + ext) - fp->x0;
    int j0 = (int)floor(cy - ext) - fp->y0, j1 = (int)ceil(cy + ext) - fp->y0;
    if (i0 < 0) i0 = 0; if (j0 < 0) j0 = 0;
    if (i1 > fp->w) i1 = fp->w; if (j1 > fp->h) j1 = fp->h;
    double ia2 = 1.0 / (ra * ra), ib2 = 1.0 / (rb * rb);
    for (int j = j0; j < j1; ++j)
        for (int i = i0; i < i1; ++i) {
            int cov = 0;
            for (int sj = 0; sj < 4; ++sj)
                for (int si = 0; si < 4; ++si) {
                    double px = fp->x0 + i + (si + 0.5) * 0.25 - cx;
                    double py = fp->y0 + j + (sj + 0.5) * 0.25 - cy;
                    double u = px * ca + py * sa, v = -px * sa + py * ca;
                    cov += (u * u * ia2 + v * v * ib2) <= 1.0;
                }
            if (cov) a[j * fp->w + i] += (float)(value * cov * (1.0 / 16.0));
        }
}
void iw_fp_polygon(iw_footprint *fp, int which, const double *xy, int nv, double value) {
    float *a = arr(fp, which);
    if (nv < 3) return;
    double minx = 1e30, miny = 1e30, maxx = -1e30, maxy = -1e30;
    for (int k = 0; k < nv; ++k) {
        minx = fmin(minx, xy[2 * k]); maxx = fmax(maxx, xy[2 * k]);
        miny = fmin(miny, xy[2 * k + 1]); maxy = fmax(maxy, xy[2 * k + 1]);
    }
    int i0 = (int)floor(minx) - fp->x0, i1 = (int)ceil(maxx) - fp->x0 + 1;
    int j0 = (int)floor(miny) - fp->y0, j1 = (int)ceil(maxy) - fp->y0 + 1;
    if (i0 < 0) i0 = 0; if (j0 < 0) j0 = 0;
    if (i1 > fp->w) i1 = fp->w; if (j1 > fp->h) j1 = fp->h;
    for (int j = j0; j < j1; ++j)
        for (int i = i0; i < i1; ++i) {
            int cov = 0;
            for (int sj = 0; sj < 4; ++sj)
                for (int si = 0; si < 4; ++si) {
                    double px = fp->x0 + i + (si + 0.5) * 0.25, py = fp->y0 + j + (sj + 0.5) * 0.25;
                    int inside = 0;               /* even-odd rule            */
                    for (int k = 0, l = nv - 1; k < nv; l = k++) {
                        double xk = xy[2 * k], yk = xy[2 * k + 1], xl = xy[2 * l], yl = xy[2 * l + 1];
                        if (((yk > py) != (yl > py)) && (px < (xl - xk) * (py - yk) / (yl - yk) + xk))
                            inside = !inside;
                    }
                    cov += inside;
                }
            if (cov) a[j * fp->w + i] += (float)(value * cov * (1.0 / 16.0));
        }
}
double iw_fp_sum(const iw_footprint *fp, int which) {
    float *a = arr((iw_footprint *)fp, which);
    double s = 0; for (int k = 0; k < fp->w * fp->h; ++k) s += a[k];
    return s;
}
void iw_fp_scale(iw_footprint *fp, int which, double k) {
    float *a = arr(fp, which);
    for (int i = 0; i < fp->w * fp->h; ++i) a[i] = (float)(a[i] * k);
}
