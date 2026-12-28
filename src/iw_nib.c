/* iw_nib.c -- dip pens, quills, technical pens. OWNER: Team D (nibs).
 *
 * Four tool types share one deposit engine:
 *
 *  * Each tool describes, at every emitted step, the region its ink meniscus
 *    wets on the paper as up to 4 weighted convex polygons (S1), plus the
 *    metal contact patches (pressure, pickup, drag) and optional "blobs"
 *    (touchdown bead, dwell puddle, snag hook, spatter droplets).
 *  * New ink goes only where the wetted region ADVANCES:
 *        new(x) = max(0, max_k w_k cov(S1_k, x) - max_k w_k cov(S0_k, x))
 *    with cov = clamp(0.5 - signed_distance_px, 0, 1). Summed along a stroke
 *    this telescopes to exactly one film of thickness h per paper point
 *    (meniscus-limited film), gives exact anti-aliased edges, and shows the
 *    true tool shape at entry (the broad edge's diagonal, the two tines).
 *  * The film target h (um) is capped by the ink actually at the tip (the
 *    "bead"), which the capillary feed refills from the reservoir. When the
 *    feed cannot keep up the film thins and a tooth gate keeps ink only on
 *    paper peaks (HEIGHT), giving dry, broken lines.
 *  * Volume is conserved exactly: the tool draws sum(flow)*p^2*1e-3 uL.
 *  * Steps are batched: a footprint is emitted every ~0.9 px of travel or
 *    3 ms, so the 0.3 px sampling costs ~1/3 of the calls.
 *
 * Conventions (NIB.md section 4): azimuth points from tip to hand; the nib
 * axis is A = (cos az, sin az); the tine spread axis is U = (-sin az, cos az).
 * Positive rotation loads the +U ("right") tine.
 */
#include "iw_internal.h"

#define D_PI 3.14159265358979323846
#define NS 4                       /* max wetted-shape components */
static inline double sq(double x) { return x * x; }
static inline double smooth(double a, double b, double x) {
    if (b <= a) return x >= b ? 1.0 : 0.0;
    double t = iw_clamp((x - a) / (b - a), 0, 1);
    return t * t * (3 - 2 * t);
}
static inline double h01(uint64_t seed, uint64_t a, uint64_t b) { return iw_hash_unit(seed, a, b); }

/* ======================================================= convex polygons */
#define DMAXE 20
typedef struct {
    int n;
    double nx[DMAXE], ny[DMAXE], c[DMAXE];
    double bx0, by0, bx1, by1;     /* bbox, px */
    double w;                      /* weight 0..1 */
} cpoly;

static void cpoly_make(cpoly *P, const double *xy, int n, double w) {
    double A = 0;
    for (int k = 0; k < n; ++k) {
        int l = (k + 1) % n;
        A += xy[2 * k] * xy[2 * l + 1] - xy[2 * l] * xy[2 * k + 1];
    }
    double sg = A >= 0 ? 1.0 : -1.0;
    P->n = 0; P->w = w;
    P->bx0 = P->by0 = 1e30; P->bx1 = P->by1 = -1e30;
    for (int k = 0; k < n; ++k) {
        int l = (k + 1) % n;
        double x0 = xy[2 * k], y0 = xy[2 * k + 1], dx = xy[2 * l] - x0, dy = xy[2 * l + 1] - y0;
        double L = hypot(dx, dy);
        P->bx0 = fmin(P->bx0, x0); P->bx1 = fmax(P->bx1, x0);
        P->by0 = fmin(P->by0, y0); P->by1 = fmax(P->by1, y0);
        if (L < 1e-9 || P->n >= DMAXE) continue;
        double nx = sg * dy / L, ny = -sg * dx / L;
        P->nx[P->n] = nx; P->ny[P->n] = ny; P->c[P->n] = nx * x0 + ny * y0; P->n++;
    }
    if (P->n < 3) P->w = 0;
}
static inline double cpoly_sd(const cpoly *P, double x, double y) {
    double d = -1e30;
    for (int k = 0; k < P->n; ++k) { double v = P->nx[k] * x + P->ny[k] * y - P->c[k]; if (v > d) d = v; }
    return d;
}
static inline double cpoly_cov(const cpoly *P, double x, double y) {
    if (P->w <= 0) return 0;
    if (x < P->bx0 - 1 || x > P->bx1 + 1 || y < P->by0 - 1 || y > P->by1 + 1) return 0;
    return iw_clamp(0.5 - cpoly_sd(P, x, y), 0, 1);
}
/* x-interval of {sd <= thr} on row y; 0 if empty */
static int cpoly_row(const cpoly *P, double y, double thr, double *lo, double *hi) {
    if (P->w <= 0 || P->n < 3) return 0;
    double a = -1e30, b = 1e30;
    for (int k = 0; k < P->n; ++k) {
        double nx = P->nx[k], r = thr + P->c[k] - P->ny[k] * y;
        if (nx > 1e-12) { double v = r / nx; if (v < b) b = v; }
        else if (nx < -1e-12) { double v = r / nx; if (v > a) a = v; }
        else if (r < 0) return 0;
    }
    if (a > b) return 0;
    *lo = a; *hi = b; return 1;
}

/* widest x-interval on row y fully covered (sd <= -0.5) by the union of the
 * full-weight components; overlapping intervals are merged              */
static int row_full(const cpoly *P, int n, double y, double *lo, double *hi) {
    double L[NS], R[NS], l, r;
    int m = 0;
    for (int k = 0; k < n && m < NS; ++k)
        if (P[k].w >= 1 && cpoly_row(&P[k], y, -0.5, &l, &r)) {
            int i = m++;
            while (i > 0 && L[i - 1] > l) { L[i] = L[i - 1]; R[i] = R[i - 1]; --i; }
            L[i] = l; R[i] = r;
        }
    if (!m) return 0;
    double a = L[0], b = R[0], ba = a, bb = b;
    for (int i = 1; i < m; ++i) {
        if (L[i] <= b) { if (R[i] > b) b = R[i]; }
        else { a = L[i]; b = R[i]; }
        if (b - a > bb - ba) { ba = a; bb = b; }
    }
    *lo = ba; *hi = bb; return 1;
}

/* local frame: point = C + u*U + v*A (mm), output in px */
typedef struct { double cx, cy, ux, uy, ax, ay, ip; } frame;
static inline void fr_pt(const frame *f, double u, double v, double *x, double *y) {
    *x = (f->cx + u * f->ux + v * f->ax) * f->ip;
    *y = (f->cy + u * f->uy + v * f->ay) * f->ip;
}
static void poly_ellipse_n(cpoly *P, const frame *f, double cu, double cv, double ru, double rv, double w, int n) {
    double xy[2 * 20];
    if (n > 20) n = 20;
    for (int k = 0; k < n; ++k) {
        double a = 2 * D_PI * (k + 0.5) / n, sc = 1.0 / cos(D_PI / n);     /* circumscribed */
        fr_pt(f, cu + ru * sc * cos(a), cv + rv * sc * sin(a), &xy[2 * k], &xy[2 * k + 1]);
    }
    cpoly_make(P, xy, n, w);
}
static void poly_ellipse(cpoly *P, const frame *f, double cu, double cv, double ru, double rv, double w) {
    poly_ellipse_n(P, f, cu, cv, ru, rv, w, 16);
}
/* chamfered rectangle u in [u0,u1], v in [v0,v1] */
static void poly_rect(cpoly *P, const frame *f, double u0, double u1, double v0, double v1, double cr, double w) {
    double hu = 0.5 * (u1 - u0), hv = 0.5 * (v1 - v0);
    cr = iw_clamp(cr, 1e-5, 0.999 * fmin(hu, hv));
    double L[16] = {u0 + cr, v0, u1 - cr, v0, u1, v0 + cr, u1, v1 - cr,
                    u1 - cr, v1, u0 + cr, v1, u0, v1 - cr, u0, v0 + cr};
    double xy[16];
    for (int k = 0; k < 8; ++k) fr_pt(f, L[2 * k], L[2 * k + 1], &xy[2 * k], &xy[2 * k + 1]);
    cpoly_make(P, xy, 8, w);
}
/* disc clipped by half-plane v <= vc (tech pen beyond tilt tolerance) */
static void poly_disc_cut(cpoly *P, const frame *f, double r, double vc, double w) {
    double in[2 * 24], out[2 * 26];
    int n = 24, m = 0;
    for (int k = 0; k < n; ++k) {
        double a = 2 * D_PI * (k + 0.5) / n, sc = 1.0 / cos(D_PI / n);
        in[2 * k] = r * sc * cos(a); in[2 * k + 1] = r * sc * sin(a);
    }
    for (int k = 0; k < n; ++k) {
        int l = (k + 1) % n;
        double u0 = in[2 * k], v0 = in[2 * k + 1], u1 = in[2 * l], v1 = in[2 * l + 1];
        int i0 = v0 <= vc, i1 = v1 <= vc;
        if (i0) { out[2 * m] = u0; out[2 * m + 1] = v0; m++; }
        if (i0 != i1 && m < 25) {
            double t = (vc - v0) / (v1 - v0);
            out[2 * m] = u0 + t * (u1 - u0); out[2 * m + 1] = vc; m++;
        }
    }
    if (m < 3) { P->w = 0; P->n = 0; return; }
    double xy[2 * 26];
    for (int k = 0; k < m; ++k) fr_pt(f, out[2 * k], out[2 * k + 1], &xy[2 * k], &xy[2 * k + 1]);
    cpoly_make(P, xy, m, w);
}

/* ======================================================= deposit engine */
typedef struct { double cx, cy, ra, rb, ang, vol; } dblob;   /* px, px, rad, uL */

typedef struct {
    cpoly s1[NS]; int n1;            /* wetted shape now                      */
    cpoly s0[NS]; int n0;            /* at the previous emission (0: touchdown) */
    cpoly ct[3]; int nct; double cpress[3];   /* metal contact, MPa          */
    double pick, drag;
    dblob blob[16]; int nb;
    double h_um, v_line_max;         /* film target, ink available for it (uL) */
    double href;                     /* um: paper height under the tip (the tip rides it) */
    double gate_thr, gate_band;      /* um; thr < -1e3 disables the gate       */
    double streak_amp, streak_scale, sdx, sdy; const float *stab;     /* um, px, noise table */
    double line_mul;                 /* extra multiplier on the line (skips)   */
    /* tooth stats out */
    double hs2, hn;
} dep;

typedef struct { iw_tile *t; } tcache;
/* periodic 1-D value noise from a per-tool table (no hashing per pixel) */
#define STAB 1024
static inline double tab_noise(const float *T, double u) {
    double f = floor(u), t = u - f;
    int i = (int)((int64_t)f & (STAB - 1));
    t = t * t * (3 - 2 * t);
    return T[i] + (T[(i + 1) & (STAB - 1)] - T[i]) * t;
}
static inline float paper_h(iw_sim *s, int gx, int gy, tcache *tc) {
    if (gx < 0 || gy < 0 || gx >= s->wpx || gy >= s->hpx) return 0.f;
    int tx = gx >> IW_TILE_SHIFT, ty = gy >> IW_TILE_SHIFT;
    if (!tc->t || tc->t->tx != tx || tc->t->ty != ty) tc->t = iw_sim_tile_paper(s, tx, ty);
    if (!tc->t) return 0.f;
    return IW_PF(tc->t, IW_P_HEIGHT)[((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1))];
}

/* surface film (um) already standing on pixel (gx, gy). Only ACTIVE tiles are read:
 * their state is current to within one fluid step, while sleeping or lazy tiles may
 * hold a film that has not been integrated to now (and would only ever be thinner). */
typedef struct { iw_tile *t; int tx, ty; } wcache;
static inline float wet_film(iw_sim *s, int gx, int gy, wcache *wc) {
    if (gx < 0 || gy < 0 || gx >= s->wpx || gy >= s->hpx) return 0.f;
    int tx = gx >> IW_TILE_SHIFT, ty = gy >> IW_TILE_SHIFT;
    if (wc->tx != tx || wc->ty != ty) { wc->t = iw_sim_tile(s, tx, ty); wc->tx = tx; wc->ty = ty; }
    const iw_tile *t = wc->t;
    if (!t || (t->flags & (IW_TF_WET | IW_TF_ACTIVE)) != (IW_TF_WET | IW_TF_ACTIVE)) return 0.f;
    return IW_WF(t, IW_W_FILM)[((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1))];
}

static void bbox_add(double *b, double x0, double y0, double x1, double y1) {
    b[0] = fmin(b[0], x0); b[1] = fmin(b[1], y0); b[2] = fmax(b[2], x1); b[3] = fmax(b[3], y1);
}

/* Fills fp; returns total uL deposited (exact float sum). */
static double dep_run(dep *D, iw_sim *s, iw_footprint *fp) {
    double b[4] = {1e30, 1e30, -1e30, -1e30};
    for (int k = 0; k < D->n1; ++k) if (D->s1[k].w > 0) bbox_add(b, D->s1[k].bx0, D->s1[k].by0, D->s1[k].bx1, D->s1[k].by1);
    for (int k = 0; k < D->nct; ++k) if (D->ct[k].w > 0) bbox_add(b, D->ct[k].bx0, D->ct[k].by0, D->ct[k].bx1, D->ct[k].by1);
    for (int k = 0; k < D->nb; ++k) {
        double r = fmax(D->blob[k].ra, D->blob[k].rb);
        bbox_add(b, D->blob[k].cx - r, D->blob[k].cy - r, D->blob[k].cx + r, D->blob[k].cy + r);
    }
    if (b[0] > b[2]) { iw_fp_begin(fp, 0, 0, 0, 0); return 0; }
    int x0 = (int)floor(b[0]) - 2, y0 = (int)floor(b[1]) - 2;
    int w = (int)ceil(b[2]) + 3 - x0, h = (int)ceil(b[3]) + 3 - y0;
    if (w > 4096 || h > 4096) { iw_fp_begin(fp, 0, 0, 0, 0); return 0; }
    iw_fp_begin(fp, x0, y0, w, h);
    double p = s->px_mm, a2 = p * p * 1e-3;            /* um*px -> uL */
    tcache tc = {0};
    wcache wc = {NULL, -1, -1};
    double ih = D->h_um > 0 ? 1.0 / D->h_um : 0;
    int gate = D->gate_thr > -1e3;
    int streak = gate && D->streak_amp > 0 && D->stab;
    double sk = 1.0 / fmax(D->streak_scale, 1e-6);
    /* ---- line layer: advancing meniscus ---- */
    double sumv = 0;
    if (D->n1 > 0 && D->h_um > 0 && D->line_mul > 0) {
        for (int j = 0; j < h; ++j) {
            double yc = y0 + j + 0.5, lo = 1e30, hi = -1e30, l, r;
            for (int k = 0; k < D->n1; ++k)
                if (cpoly_row(&D->s1[k], yc, 0.5, &l, &r)) { lo = fmin(lo, l); hi = fmax(hi, r); }
            if (lo > hi) continue;
            double slo = 1, shi = 0, l1, r1, l0, r0;       /* interior skip: covered before and now */
            if (D->n0 && row_full(D->s1, D->n1, yc, &l1, &r1) && row_full(D->s0, D->n0, yc, &l0, &r0)) {
                slo = fmax(l1, l0); shi = fmin(r1, r0);
            }
            int i0 = (int)ceil(lo - 0.5) - x0, i1 = (int)floor(hi - 0.5) - x0;
            if (i0 < 0) i0 = 0; if (i1 > w - 1) i1 = w - 1;
            float *row = fp->flow + (size_t)j * w;
            for (int i = i0; i <= i1; ++i) {
                double xc = x0 + i + 0.5;
                if (xc > slo && xc < shi) { i = (int)floor(shi - 0.5) - x0; continue; }
                double c1 = 0, c0 = 0;
                for (int k = 0; k < D->n1; ++k) { double c = D->s1[k].w * cpoly_cov(&D->s1[k], xc, yc); if (c > c1) c1 = c; }
                if (c1 <= 0) continue;
                for (int k = 0; k < D->n0; ++k) { double c = D->s0[k].w * cpoly_cov(&D->s0[k], xc, yc); if (c > c0) c0 = c; }
                double nw = c1 - c0;
                if (nw <= 1e-6) continue;
                /* meniscus-limited film: the bead tops the surface film up to h*c1 and
                 * never stacks a second film on liquid already there. Between two
                 * emissions the fluid levels this stroke's own fresh film (HOT tiles
                 * step every few tens of ms), drags and smears it ahead of the tines,
                 * and a crossing stroke may still be wet; adding the full coverage
                 * increment on top of that left over-thick edge pixels that the film
                 * flow then pushed out sideways as regular spurs (~v * HOT_DT apart). */
                float film = wet_film(s, x0 + i, y0 + j, &wc);
                if (film > 0) {
                    double cap = c1 - film * ih;
                    if (cap < nw) nw = cap;
                    if (nw <= 1e-6) continue;
                }
                if (gate) {
                    double H = paper_h(s, x0 + i, y0 + j, &tc) - D->href;
                    D->hs2 += H * H; D->hn += 1;
                    if (streak) {
                        double u = (xc * D->sdx + yc * D->sdy) * sk;
                        H += D->streak_amp * (tab_noise(D->stab, u) + 0.5 * tab_noise(D->stab, 2.7 * u + 517.3));
                    }
                    nw *= smooth(D->gate_thr - D->gate_band, D->gate_thr + D->gate_band, H);
                }
                row[i] = (float)nw; sumv += nw;
            }
        }
        if (sumv > 0) {
            double need = D->h_um * sumv * a2;
            double V = fmin(need, fmax(0, D->v_line_max)) * D->line_mul;
            iw_fp_scale(fp, 0, need > 0 ? D->h_um * V / need : 0);
        }
    }
    /* ---- blobs: spherical-cap puddles and droplets ---- */
    for (int k = 0; k < D->nb; ++k) {
        dblob *B = &D->blob[k];
        if (B->vol <= 0 || B->ra < 0.2 || B->rb < 0.2) continue;
        double ca = cos(B->ang), sa = sin(B->ang), R = fmax(B->ra, B->rb) + 1;
        int bi0 = (int)floor(B->cx - R) - x0, bi1 = (int)ceil(B->cx + R) - x0;
        int bj0 = (int)floor(B->cy - R) - y0, bj1 = (int)ceil(B->cy + R) - y0;
        if (bi0 < 0) bi0 = 0; if (bj0 < 0) bj0 = 0; if (bi1 > w) bi1 = w; if (bj1 > h) bj1 = h;
        double rmin = fmin(B->ra, B->rb);
        for (int pass = 0, done = 0; pass < 2 && !done; ++pass) {
            double sw = 0, kk = 0;
            if (pass == 1) {
                /* recompute the normaliser in pass 0 */
            }
            for (int j = bj0; j < bj1; ++j)
                for (int i = bi0; i < bi1; ++i) {
                    double dx = x0 + i + 0.5 - B->cx, dy = y0 + j + 0.5 - B->cy;
                    double u = dx * ca + dy * sa, v = -dx * sa + dy * ca;
                    double rho = sqrt(u * u / (B->ra * B->ra) + v * v / (B->rb * B->rb));
                    double rim = iw_clamp((1 - rho) * rmin + 0.5, 0, 1);
                    if (rim <= 0) continue;
                    double wgt = rim * (0.25 + 0.75 * sqrt(fmax(0, 1 - rho * rho)));
                    sw += wgt;
                }
            if (sw <= 0) break;
            kk = B->vol / (sw * a2);
            for (int j = bj0; j < bj1; ++j)
                for (int i = bi0; i < bi1; ++i) {
                    double dx = x0 + i + 0.5 - B->cx, dy = y0 + j + 0.5 - B->cy;
                    double u = dx * ca + dy * sa, v = -dx * sa + dy * ca;
                    double rho = sqrt(u * u / (B->ra * B->ra) + v * v / (B->rb * B->rb));
                    double rim = iw_clamp((1 - rho) * rmin + 0.5, 0, 1);
                    if (rim <= 0) continue;
                    double wgt = rim * (0.25 + 0.75 * sqrt(fmax(0, 1 - rho * rho)));
                    fp->flow[(size_t)j * w + i] += (float)(wgt * kk);
                }
            done = 1;
        }
    }
    /* ---- metal contact: pressure, pickup, drag ---- */
    for (int k = 0; k < D->nct; ++k) {
        cpoly *P = &D->ct[k];
        if (P->w <= 0) continue;
        int j0 = (int)floor(P->by0) - 1 - y0, j1 = (int)ceil(P->by1) + 1 - y0;
        if (j0 < 0) j0 = 0; if (j1 > h) j1 = h;
        for (int j = j0; j < j1; ++j) {
            double yc = y0 + j + 0.5, lo, hi;
            if (!cpoly_row(P, yc, 0.5, &lo, &hi)) continue;
            int i0 = (int)ceil(lo - 0.5) - x0, i1 = (int)floor(hi - 0.5) - x0;
            if (i0 < 0) i0 = 0; if (i1 > w - 1) i1 = w - 1;
            for (int i = i0; i <= i1; ++i) {
                double c = cpoly_cov(P, x0 + i + 0.5, yc);
                size_t q = (size_t)j * w + i;
                fp->pressure[q] += (float)(c * D->cpress[k]);
                fp->pickup[q] = (float)fmax(fp->pickup[q], c * D->pick);
                fp->drag[q] = (float)fmax(fp->drag[q], c * D->drag);
            }
        }
    }
    return iw_fp_sum(fp, 0) * a2;
}

/* =============================================== shared tool machinery */
typedef struct {
    int    ink;                 /* -1: never loaded                          */
    double visc, gamma, dry;    /* ink viscosity mPa*s, mN/m, um/s           */
    double cap, R, m, m_cap;    /* reservoir capacity, reservoir, bead (uL)  */
    double R_res;               /* residual that never leaves (uL)           */
    double crust, overload, starve;
    double sig2;                /* running mean of (HEIGHT - tip height)^2    */
    double sig2_abs;            /* running mean of HEIGHT^2 at the tip (um^2) */
    /* emission state */
    int    contact, nlast;
    cpoly  last[NS];
    double ex, ey, acc_dt, arc, dwell_vol, skip_until;
    double width_mm, splay, rr;
    long   nstroke, nemit, nsnag;
    uint64_t seed, tool_seed;
    double total_mm;            /* lifetime line length (quill wear)         */
    float  stab[STAB];          /* streak noise table                        */
} common;

static void com_init(common *c, iw_sim *s, double cap, double m_cap) {
    memset(c, 0, sizeof *c);
    c->ink = -1; c->visc = 10; c->gamma = 45; c->dry = 0.6;
    c->cap = cap; c->m_cap = m_cap; c->R_res = 0.05 * cap;
    c->sig2 = 9.0; c->sig2_abs = 25.0;
    c->seed = c->tool_seed = iw_hash64(iw_sim_seed(s) * 0x9E3779B97F4A7C15ULL + 0xD00D + (uint64_t)s->ntools * 7919u);
    for (int i = 0; i < STAB; ++i) c->stab[i] = (float)(2 * iw_hash_unit(c->seed, (uint64_t)i, 0x57) - 1);
}
static void com_load(common *c, const iw_ink *ink, double depth, double dwell, double wipe, double depth_scale) {
    c->ink = ink->id; c->visc = fmax(0.5, ink->viscosity); c->gamma = ink->surface_tension; c->dry = ink->drying_rate;
    double fd = depth <= 0 ? 1.0 : 1 - exp(-depth / depth_scale);
    double fw = 1 - exp(-fmax(dwell, 0.02) / 0.12);
    double target = c->cap * fd * fw * (1 - 0.45 * iw_clamp(wipe, 0, 1));
    /* immersion resets the load; ink held above the dip line partly survives the wipe */
    double above = fmax(0, c->R - target) * (1 - fd) * (1 - iw_clamp(wipe, 0, 1));
    c->R = fmin(c->cap, target + above);
    c->m = c->m_cap * (1 - 0.6 * iw_clamp(wipe, 0, 1));
    c->crust = 0;
    c->overload = iw_clamp((c->R / c->cap - 0.45) / 0.55, 0, 1) * (1 - iw_clamp(wipe, 0, 1));
}
static inline double com_level(const common *c, double span) {
    return smooth(c->R_res, c->R_res + span * c->cap, c->R);
}
/* move ink from reservoir to the bead at rate Q (uL/s) */
static void com_feed(common *c, double Q, double dt) {
    double dm = fmin(Q * dt, fmax(0, c->m_cap - c->m));
    dm = fmin(dm, fmax(0, c->R - c->R_res * 0.5));
    if (dm > 0) { c->m += dm; c->R -= dm; }
}
static void com_draw(common *c, double V) {
    double a = fmin(V, c->m); c->m -= a; V -= a;
    if (V > 0) c->R = fmax(0, c->R - V);
}
/* Drying in air over an idle interval of any length (one call may cover a
 * long wait): the slit first tops the bead up (within ~0.5 s of lifting),
 * then the exposed bead evaporates and skins over.                      */
static void com_idle(common *c, double dt, double wet_area_mm2, double crust_tau, double Q) {
    if (c->ink < 0) return;
    double ev = c->dry * wet_area_mm2 * 1e-3 * dt;              /* uL */
    c->R = fmax(0, c->R - ev);
    com_feed(c, Q * (1 - 0.95 * c->crust), fmin(dt, 0.5));
    c->m = fmax(0, c->m * exp(-dt / 40.0));
    double tau = crust_tau * 0.6 / fmax(c->dry, 0.05);
    c->crust = 1 - (1 - c->crust) * exp(-dt / tau);
}
/* rag wipe (NIB `wipe`): removes `a` of the ink carried on the nib and the bead.
 * The slit keeps a little (R_res), and what clings above the vent mostly goes. */
static void com_wipe(common *c, double a) {
    if (c->ink < 0) return;
    c->m *= 1 - a;
    c->R = fmax(0, c->R - a * fmax(0, c->R - c->R_res));
    c->overload *= 1 - a;
}
/* contact force from sample; returns 0 when lifted */
static int com_force(const iw_sample *a, double kz, double *F) {
    if (((int)a->flags) & IW_S_LIFTED) return 0;
    if (a->F >= 0) { *F = a->F; return 1; }
    if (a->z > 0) return 0;
    *F = -a->z * kz; return 1;
}
/* decide whether to emit; returns 1 if a footprint should be produced now */
static int com_should_emit(common *c, const iw_sample *cur, double dt, double px) {
    c->acc_dt += dt;
    if (!c->contact) return 1;
    double d = hypot(cur->x - c->ex, cur->y - c->ey) / px;
    return d >= 1.6 || c->acc_dt >= 0.004 || (((int)cur->flags) & IW_S_LAST);
}
static void com_after_emit(common *c, const dep *D, const iw_sample *cur, double V) {
    c->contact = 1; c->nemit++;
    c->nlast = D->n1; memcpy(c->last, D->s1, sizeof(cpoly) * (size_t)D->n1);
    c->ex = cur->x; c->ey = cur->y; c->acc_dt = 0;
    if (D->hn > 0) c->sig2 += (D->hs2 / D->hn - c->sig2) * fmin(1.0, D->hn / 3000.0);
    com_draw(c, V);
}
static double tip_height(common *c, iw_sim *s, const iw_sample *cur) {
    double H = iw_sim_paper_at(s, IW_P_HEIGHT, cur->x / s->px_mm, cur->y / s->px_mm);
    c->sig2_abs += (H * H - c->sig2_abs) * 0.02;
    return H;
}
static void dep_init(dep *D, common *c) {
    memset(D, 0, sizeof *D);
    D->n0 = c->contact ? c->nlast : 0;
    if (D->n0) memcpy(D->s0, c->last, sizeof(cpoly) * (size_t)D->n0);
    D->line_mul = 1; D->gate_thr = -1e9; D->gate_band = 1;
}
static void add_blob(dep *D, double px, double xmm, double ymm, double ra_mm, double rb_mm, double ang, double vol) {
    if (D->nb >= 16 || vol <= 0) return;
    dblob *B = &D->blob[D->nb++];
    B->cx = xmm / px; B->cy = ymm / px; B->ra = fmax(ra_mm / px, 0.6); B->rb = fmax(rb_mm / px, 0.6);
    B->ang = ang; B->vol = vol;
}
/* radius (mm) of a spherical-cap puddle of volume V (uL) at contact angle th */
static inline double cap_radius(double V, double th) { return cbrt(4 * fmax(V, 0) / (D_PI * th)); }

/* tooth gate: ink reaches paper points higher than (2.2 sigma - reach) */
static void set_gate(dep *D, const common *c, double reach_um) {
    double sg = sqrt(fmax(c->sig2, 0.25));
    D->gate_thr = 2.2 * sg - reach_um;
    D->gate_band = 0.35 * sg + 0.6;
    if (D->gate_thr < -4.5 * sg - 3) D->gate_thr = -1e9;     /* nothing to gate */
}
/* spatter droplets flung ahead along (dx,dy) */
static void spatter(dep *D, common *c, double px, double x, double y, double dx, double dy,
                    double speed, double V, int n, uint64_t key) {
    double base = atan2(dy, dx);
    for (int k = 0; k < n && D->nb < 16; ++k) {
        double u1 = h01(c->seed, key, 11 + k), u2 = h01(c->seed, key, 31 + k), u3 = h01(c->seed, key, 57 + k);
        double ang = base + (u1 - 0.5) * 0.8;
        double dist = (0.2 + 2.6 * u2 * u2) * (0.6 + speed / 220.0);
        double vol = V / n * (0.35 + 1.3 * u3);
        double r = cap_radius(vol, 1.0), el = 1 + 1.2 * u2;
        add_blob(D, px, x + dist * cos(ang), y + dist * sin(ang), r * sqrt(el), r / sqrt(el), ang, vol);
    }
}

/* ===================================================== pointed flex nib */
typedef struct {
    common c;
    double tine_len, tine_w, k, slit, smax, tip_r, grind, catch_, spat, feed;
    double s_dyn, s_prev, Flast;
} pnib;

static void *pn_create(iw_sim *s, const iw_kv *kv, int n) {
    pnib *t = calloc(1, sizeof *t);
    t->tine_len = iw_kv_get(kv, n, "tine_length", 6.5);
    t->tine_w = iw_kv_get(kv, n, "tine_width", 0.9);
    t->k = fmax(0.02, iw_kv_get(kv, n, "stiffness", 1.2));
    t->slit = iw_kv_get(kv, n, "slit_width", 0.006);
    t->smax = iw_kv_get(kv, n, "max_splay", 1.2);
    t->tip_r = iw_kv_get(kv, n, "tip_radius", 0.03);
    t->grind = iw_kv_get(kv, n, "grind", 0.5);
    t->catch_ = iw_kv_get(kv, n, "catch", 0.5);
    t->spat = iw_kv_get(kv, n, "spatter", 0.3);
    t->feed = iw_kv_get(kv, n, "feed", 1.0);
    com_init(&t->c, s, iw_kv_get(kv, n, "reservoir", 8.0), 0.012 + 0.01 * t->smax);
    return t;
}
static void pn_destroy(void *st) { free(st); }
static void pn_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    pnib *t = st; com_load(&t->c, ink, depth, dwell, wipe, 2.5);
}
static void pn_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    common *base = st;   /* first member of all three tool states */
    base->seed = base->tool_seed ^ s->stroke_key;
    pnib *t = st; t->c.contact = 0; t->c.arc = 0; t->c.dwell_vol = 0; t->c.skip_until = -1;
    t->c.nstroke++; t->c.acc_dt = 0; t->s_dyn = 0;
}
static void pn_pen_up(void *st, iw_sim *s, const iw_sample *s1) { ((pnib *)st)->c.contact = 0; }
static void pn_idle(void *st, iw_sim *s, double dt) {
    pnib *t = st;
    com_idle(&t->c, dt, 10.0, 25.0, t->feed * 1.2 * com_level(&t->c, 0.25));
}
static double pn_supply(pnib *t, double s) {
    common *c = &t->c;
    return t->feed * 2.4 * com_level(c, 0.25) * pow(8.0 / c->visc, 0.3) *
           (1 + 1.2 * s / fmax(t->smax, 0.1)) * sq(1 - 0.95 * c->crust);
}

static int pn_footprint(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur, double dt, iw_footprint *fp) {
    pnib *t = st; common *c = &t->c;
    double px = s->px_mm, F;
    if (c->ink < 0 || dt <= 0) return 0;
    if (!com_force(cur, 2.0 * t->k, &F)) {
        c->contact = 0; c->acc_dt = 0;
        com_feed(c, pn_supply(t, 0), dt);
        return 0;
    }
    if (!com_should_emit(c, cur, dt, px)) return 0;
    double DT = c->acc_dt;
    double az = cur->azimuth, tilt = cur->tilt, rot = cur->rotation;
    double vx = cur->vx, vy = cur->vy, v = hypot(vx, vy);
    double dist = c->contact ? hypot(cur->x - c->ex, cur->y - c->ey) : 0;
    c->arc += dist; c->total_mm += dist;
    c->crust *= exp(-dist / 2.5 - DT / 1.2);              /* fresh ink slowly re-dissolves the skin */
    /* ---- tines: cantilevers splayed by the bending share of the force ---- */
    double fb = (0.35 + 0.65 * sin(tilt)) / (0.35 + 0.65 * sin(40 * D_PI / 180));
    double Fb = F * fb;
    double s_t = t->smax > 0 ? t->smax * tanh(Fb / (t->k * t->smax)) : 0;
    double a = 1 - exp(-DT / 0.004);
    double s_old = t->s_dyn;
    t->s_dyn += (s_t - t->s_dyn) * a;
    double sp = t->s_dyn, dsdt = (sp - s_old) / fmax(DT, 1e-4);
    double wR = iw_clamp(0.5 + 1.1 * sin(rot), 0, 1), wL = 1 - wR;
    int liveL = wL > 0.1, liveR = wR > 0.1;
    double dL = wL * sp, dR = wR * sp;
    double FL = F * wL, FR = F * wR;
    /* Hertz-like contact on a compliant sheet: a ~ R (F/F0)^(1/3) */
    double kc = t->tip_r * (1.2 - 0.4 * t->grind);
    double acL = kc * (0.3 + 0.45 * cbrt(FL / 0.25 + 0.002)), acR = kc * (0.3 + 0.45 * cbrt(FR / 0.25 + 0.002));
    double alL = acL * (1 + 1.4 * sin(tilt)), alR = acR * (1 + 1.4 * sin(tilt));
    /* ---- feed: reservoir -> slit -> bead ---- */
    com_feed(c, pn_supply(t, sp), DT);
    double bead = c->m / c->m_cap, lev = com_level(c, 0.25);
    double e = 0.008 + 0.010 * bead;                      /* meniscus margin, mm */
    double uL = -(0.5 * t->slit + dL + acL), uR = 0.5 * t->slit + dR + acR;
    double gap = t->slit + sp;
    /* ---- capillary bridge: railroading ---- */
    double veff = v + 6 * fabs(dsdt);
    double gcrit = 1.45 * pow(t->feed, 0.3) * sqrt(c->gamma / 45.0) * pow(c->visc / 8.0, 0.4) *
                   (0.4 + 0.6 * bead) * (0.55 + 0.45 * lev) / sqrt(1 + veff / 150.0);
    double rr = smooth(0.85, 1.6, gap / fmax(gcrit, 1e-6)) * smooth(0.10, 0.25, gap);
    if (!(liveL && liveR)) rr = 1;
    c->rr = rr; c->splay = sp;
    /* the failing bridge retreats onto the tines: each tine keeps an ink fillet
     * that grows inward; the fillets meet when the bridge holds              */
    uint64_t sk = c->seed ^ ((uint64_t)c->nstroke * 0x9E37ULL);
    double nzL = iw_value_noise2(sk, c->arc / 0.7, 0.31) + 0.4 * iw_value_noise2(sk + 5, c->arc / 0.21, 0.9);
    double nzR = iw_value_noise2(sk + 977, c->arc / 0.7, 0.77) + 0.4 * iw_value_noise2(sk + 9, c->arc / 0.21, 0.2);
    double G2 = 0.5 * gap + 0.6 * e;
    double fL = iw_clamp(1 - rr * (1 + 0.6 * nzL), 0, 1) * G2, fR = iw_clamp(1 - rr * (1 + 0.6 * nzR), 0, 1) * G2;
    /* ---- shapes ---- */
    dep D; dep_init(&D, c);
    frame f = {cur->x, cur->y, -sin(az), cos(az), cos(az), sin(az), 1.0 / px};
    if (liveL && liveR) {
        double hvL = alL + e, hvR = alR + e;
        poly_rect(&D.s1[D.n1++], &f, uL - acL - e, uL + acL + fL, -hvL, hvL, 0.45 * fmin(hvL, acL + e), 1);
        poly_rect(&D.s1[D.n1++], &f, uR - acR - fR, uR + acR + e, -hvR, hvR, 0.45 * fmin(hvR, acR + e), 1);
        if (rr > 0.02) {                       /* thin starved film between the rails */
            double bl = 0.7 * fmin(alL, alR) + e;
            poly_rect(&D.s1[D.n1++], &f, uL, uR, -bl, bl, 0.3 * bl, 0.35 * (1 - rr) * (1 - rr));
        }
    } else if (liveL) poly_ellipse_n(&D.s1[D.n1++], &f, uL, 0, acL + e, alL + e, 1, 10);
    else if (liveR) poly_ellipse_n(&D.s1[D.n1++], &f, uR, 0, acR + e, alR + e, 1, 10);
    if (liveL) { poly_ellipse_n(&D.ct[D.nct], &f, uL, 0, acL, alL, 1, 8); D.cpress[D.nct++] = FL / (D_PI * acL * alL + 1e-9); }
    if (liveR) { poly_ellipse_n(&D.ct[D.nct], &f, uR, 0, acR, alR, 1, 8); D.cpress[D.nct++] = FR / (D_PI * acR * alR + 1e-9); }
    double lc = 2 * fmax(alL, alR);
    D.pick = 1 - pow(1 - 0.12, fmax(dist, 0.3 * px) / lc);
    D.drag = 1 - pow(1 - 0.35, fmax(dist, 0.3 * px) / lc);
    double smx = c->contact ? cur->x - c->ex : 0, smy = c->contact ? cur->y - c->ey : 0;
    double wproj = (uR - uL + 2 * e);
    c->width_mm = wproj;
    /* ---- blobs: touchdown bead and dwell puddle ---- */
    double reserved = 0;
    uint64_t key = ((uint64_t)c->nstroke << 32) ^ (uint64_t)c->nemit;
    if (!c->contact) {
        double Vt = c->m * (0.03 + 0.3 * c->overload) * (0.6 + 0.4 * fmin(1, F / 0.3));
        double r = iw_clamp(cap_radius(Vt, 1.0), 0.5 * wproj, 0.35 * wproj + 0.035);
        add_blob(&D, px, cur->x, cur->y, r, r * (1 + 0.15 * sin(tilt)), az, Vt);
        reserved += Vt; c->overload *= 0.55;
    }
    if (v < 12) {
        double q = (c->m - reserved) * (1 - exp(-DT / 0.12)) * exp(-v / 4.0) * (0.5 + 0.5 * fmin(1, F / 0.3));
        if (q > 0) {
            c->dwell_vol += q;
            double r = fmax(cap_radius(c->dwell_vol, 0.55), 0.5 * wproj);
            add_blob(&D, px, cur->x, cur->y, r, r, 0, q); reserved += q;
        }
    } else if (v > 20) c->dwell_vol = 0;
    /* ---- upstroke catch on fibers, snag, spatter ---- */
    double href = tip_height(c, s, cur), sig = sqrt(fmax(c->sig2_abs, 0.25));
    if (v > 3 && dist > 0 && t->catch_ > 0) {
        double ux = vx / v, uy = vy / v, push = -(ux * cos(az) + uy * sin(az));
        if (push > 0) {
            double oc = iw_sim_paper_at(s, IW_P_ORIENT_C, cur->x / px, cur->y / px);
            double os = iw_sim_paper_at(s, IW_P_ORIENT_S, cur->x / px, cur->y / px);
            double phi = atan2(uy, ux), align = oc * cos(2 * phi) + os * sin(2 * phi);
            double lam = 0.012 * t->catch_ * (0.3 + t->grind) * push * push * (1 - 0.6 * align) *
                         pow(sig / 4.0, 1.3) * (0.3 + F) * (1.3 - sin(tilt)) * (1 + 1.5 * sp);
            if (h01(c->seed, key, 3) < 1 - exp(-lam * dist)) {
                c->nsnag++;
                double avail = fmax(0, c->m - reserved);
                double Vh = 0.15 * avail;
                add_blob(&D, px, cur->x, cur->y, fmax(acL, acR) * 1.6 + 0.02, fmax(acL, acR) * 1.6 + 0.02, 0, Vh);
                double Vs = fmin(0.5 * avail, 0.006 * t->spat * (1 + v / 120.0));
                int nd = 1 + (int)(6 * t->spat * h01(c->seed, key, 5));
                spatter(&D, c, px, cur->x, cur->y, ux, uy, v, Vs * (t->spat > 0), nd, key);
                reserved += Vh + Vs * (t->spat > 0);
                c->skip_until = c->arc + 0.12 + 0.35 * h01(c->seed, key, 7);
            }
        }
    }
    if ((((int)cur->flags) & IW_S_LAST) && v > 150 && t->spat > 0 &&
        h01(c->seed, key, 9) < t->spat * fmin(1, (v - 150) / 250.0)) {
        double Vs = fmin(0.4 * fmax(0, c->m - reserved), 0.004 * t->spat);
        spatter(&D, c, px, cur->x, cur->y, vx / v, vy / v, v, Vs, 1 + (int)(3 * h01(c->seed, key, 13)), key + 77);
        reserved += Vs;
    }
    if (c->arc < c->skip_until) D.line_mul = 0.08;
    /* ---- line film and starvation ---- */
    D.h_um = 22.0 * pow(55.0 / (v + 55.0), 0.25) * (0.75 + 0.25 * bead);
    D.v_line_max = fmax(0, c->m - reserved) * (1 - 0.85 * c->crust);   /* a skinned meniscus wets poorly */
    double need_est = D.h_um * 1e-3 * wproj * fmax(dist, 0.3 * px) + 1e-12;
    double starve = 1 - fmin(1, D.v_line_max / need_est);
    c->starve += (starve - c->starve) * (1 - exp(-DT / 0.015));
    double reach = (5 + 16 * sqrt(lev) * (1 - c->starve)) + 30 * pow(F, 0.7) * (1 - 0.5 * c->starve);
    D.href = href;
    set_gate(&D, c, reach);
    double V = dep_run(&D, s, fp);
    fp->ink_id = c->ink; fp->sx = smx; fp->sy = smy;
    com_after_emit(c, &D, cur, V);
    t->Flast = F;
    return 1;
}
static void pn_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    pnib *t = st; t->c.m += picked;
    if (t->c.m > t->c.m_cap) { t->c.R += t->c.m - t->c.m_cap; t->c.m = t->c.m_cap; }
}
static int com_query(common *c, const char *key, double *out) {
    if (!strcmp(key, "reservoir")) { *out = c->R + c->m; return 1; }
    if (!strcmp(key, "bead")) { *out = c->m; return 1; }
    if (!strcmp(key, "splay")) { *out = c->splay; return 1; }
    if (!strcmp(key, "crust")) { *out = c->crust; return 1; }
    if (!strcmp(key, "snags")) { *out = (double)c->nsnag; return 1; }
    if (!strcmp(key, "railroad")) { *out = c->rr; return 1; }
    if (!strcmp(key, "width")) { *out = c->width_mm; return 1; }
    if (!strcmp(key, "starve")) { *out = c->starve; return 1; }
    if (!strcmp(key, "tooth_rms")) { *out = sqrt(c->sig2); return 1; }
    return 0;
}
static int pn_query(void *st, const char *key, double *out) { return com_query(&((pnib *)st)->c, key, out); }

static void pn_wipe(void *st, iw_sim *s, double a) { com_wipe(&((pnib *)st)->c, a); }
const iw_tool_vt iw_vt_pointed_nib = {"pointed-nib", pn_create, pn_destroy, pn_load, pn_pen_down,
                                      pn_footprint, pn_after, pn_pen_up, pn_idle, pn_query, pn_wipe};

/* ======================================================= broad edge nib */
typedef struct {
    common c;
    double W, T, cr, oblique, k, slit, feed;
    /* quill extension */
    int    quill, shape;
    double q_open, q_flex, q_slit, q_wall, q_wear_rate, q_fray, q_kq, q_smax, wear;
} bnib;

static void *bn_create(iw_sim *s, const iw_kv *kv, int n) {
    bnib *t = calloc(1, sizeof *t);
    t->W = iw_kv_get(kv, n, "width", 2.0);
    t->T = iw_kv_get(kv, n, "edge_thickness", 0.08);
    t->cr = iw_kv_get(kv, n, "corner_radius", 0.03);
    t->oblique = iw_kv_get(kv, n, "oblique", 0.0);
    t->k = fmax(0.05, iw_kv_get(kv, n, "stiffness", 8.0));
    t->slit = iw_kv_get(kv, n, "slit_width", 0.008);
    t->feed = iw_kv_get(kv, n, "feed", 1.0);
    com_init(&t->c, s, iw_kv_get(kv, n, "reservoir", 15.0), 0.015 * t->W + 0.01);
    return t;
}
static void bn_destroy(void *st) { free(st); }
static void bn_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    bnib *t = st; com_load(&t->c, ink, depth, dwell, wipe, t->quill ? 4.0 : 3.0);
}
static void bn_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    common *base = st;   /* first member of all three tool states */
    base->seed = base->tool_seed ^ s->stroke_key;
    bnib *t = st; t->c.contact = 0; t->c.arc = 0; t->c.dwell_vol = 0; t->c.nstroke++; t->c.acc_dt = 0;
}
static void bn_pen_up(void *st, iw_sim *s, const iw_sample *s1) { ((bnib *)st)->c.contact = 0; }
static double bn_supply(bnib *t) {
    common *c = &t->c;
    if (t->quill)   /* no breather: front-loaded, fast-draining */
        return t->feed * 3.2 * pow(com_level(c, 0.5), 1.3) * pow(8.0 / c->visc, 0.3) *
               (1 + 1.5 * c->overload) * sq(1 - 0.95 * c->crust);
    return t->feed * 3.6 * com_level(c, 0.3) * pow(8.0 / c->visc, 0.3) * pow(t->W / 2.0, 0.6) * sq(1 - 0.95 * c->crust);
}
static void bn_idle(void *st, iw_sim *s, double dt) {
    bnib *t = st;
    com_idle(&t->c, dt, t->quill ? 8.0 : 6.0 + 3 * t->W, t->quill ? 35.0 : 25.0, 0.5 * bn_supply(t));
}

static int bn_footprint(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur, double dt, iw_footprint *fp) {
    bnib *t = st; common *c = &t->c;
    double px = s->px_mm, F;
    if (c->ink < 0 || dt <= 0) return 0;
    double kz = t->quill ? 2.0 * t->q_kq : 2.0 * t->k;
    if (!com_force(cur, kz, &F)) { c->contact = 0; c->acc_dt = 0; com_feed(c, bn_supply(t), dt); return 0; }
    if (!com_should_emit(c, cur, dt, px)) return 0;
    double DT = c->acc_dt;
    double az = cur->azimuth, tilt = cur->tilt, rot = cur->rotation;
    double vx = cur->vx, vy = cur->vy, v = hypot(vx, vy);
    double dist = c->contact ? hypot(cur->x - c->ex, cur->y - c->ey) : 0;
    c->arc += dist; c->total_mm += dist;
    c->crust *= exp(-dist / 2.5 - DT / 1.2);
    /* ---- geometry of the edge (quill: cut opening worn by use) ---- */
    double W = t->W, T = t->T, cr = t->cr, ob = t->oblique, k = t->k;
    int shape = t->quill ? t->shape : 2;                     /* 2: edge */
    double splay = 0;
    if (t->quill) {
        t->wear = 1 - exp(-t->q_wear_rate * c->total_mm * 1e-3 * 2.5);
        double Fb = F * (0.35 + 0.65 * sin(tilt)) / 0.768;
        splay = t->q_smax * tanh(Fb / (t->q_kq * fmax(t->q_smax, 1e-3)));
        W = t->q_open * (1 + 0.45 * t->wear);
        T = fmax(0.02, 0.3 * t->q_wall) * (1 + 1.8 * t->wear);
        cr = 0.015 + 0.35 * t->wear * 0.5 * W;
        ob = (shape == 2 || shape == 4) ? t->oblique : 0;      /* oblique & chisel use the cut angle */
        k = t->q_kq;
    }
    /* 3-D edge direction: e = cos(ob)[cos(r) e0 + sin(r) (a x e0)] + sin(ob) a */
    double st_ = sin(tilt), ct = cos(tilt), ca = cos(az), sa = sin(az);
    double e0x = -sa, e0y = ca, bx = -ct * ca, by = -ct * sa, bz = st_;
    double axx = st_ * ca, ayy = st_ * sa, azz = ct;
    double ex = cos(ob) * (cos(rot) * e0x + sin(rot) * bx) + sin(ob) * axx;
    double ey = cos(ob) * (cos(rot) * e0y + sin(rot) * by) + sin(ob) * ayy;
    double ez = cos(ob) * sin(rot) * bz + sin(ob) * azz;
    double le = hypot(ex, ey); if (le < 1e-6) { ex = e0x; ey = e0y; le = 1; }
    double ux = ex / le, uy = ey / le;                           /* edge dir on paper */
    double flexw = F / k * 0.25;                                 /* tines open a little */
    double Wp = W * le + flexw + splay;
    /* feed */
    com_feed(c, bn_supply(t), DT);
    double bead = c->m / c->m_cap, lev = com_level(c, t->quill ? 0.5 : 0.3);
    double e = 0.012 + 0.012 * bead;
    dep D; dep_init(&D, c);
    frame f = {cur->x, cur->y, ux, uy, -uy, ux, 1.0 / px};       /* u along edge, v across */
    double hv = 0.5 * T + e, hu = 0.5 * Wp + e;
    double ctW = Wp;
    if (shape == 0 || shape == 3) {                              /* round / pointed quill */
        double r = 0.5 * (shape == 0 ? W : fmax(0.03, 0.35 * W * (0.25 + t->wear))) + e;
        double ru = r + 0.5 * splay;
        poly_ellipse_n(&D.s1[D.n1++], &f, 0, 0, ru, r * (shape == 3 ? 1.0 + 0.6 * st_ : 1.0), 1, 12);
        poly_ellipse_n(&D.ct[D.nct], &f, 0, 0, fmax(ru - e, 0.01), fmax(r - e, 0.01), 1, 8);
        D.cpress[D.nct++] = F / (D_PI * fmax(ru - e, .01) * fmax(r - e, .01));
        ctW = 2 * ru;
    } else {
        /* corner lift: the edge is out of the paper plane by beta */
        double tb = fabs(ez) / fmax(sqrt(fmax(1 - ez * ez, 1e-9)), 1e-9);
        /* the slit lets each half flex on its own: more compliance than a rigid edge */
        double Lc = tb > 1e-6 ? (2.5 * F / k + 0.03) / tb : 1e9;
        Lc = iw_clamp(Lc, T, Wp);
        double u0 = -hu, u1 = hu;
        if (Lc < Wp - 1e-6) {
            if (ez > 0) { u1 = -hu + Lc + 2 * e; } else { u0 = hu - Lc - 2 * e; }
            double fu0 = ez > 0 ? u1 : fmax(-hu, u0 - 0.6 * Lc), fu1 = ez > 0 ? fmin(hu, u1 + 0.6 * Lc) : u0;
            poly_rect(&D.s1[1], &f, fu0, fu1, -hv * 0.8, hv * 0.8, cr, 0.3);
        }
        poly_rect(&D.s1[0], &f, u0, u1, -hv, hv, cr + e, 1);
        D.n1 = (Lc < Wp - 1e-6) ? 2 : 1;
        poly_rect(&D.ct[D.nct], &f, u0 + e, u1 - e, -0.5 * T, 0.5 * T, cr, 1);
        D.cpress[D.nct++] = F / fmax((u1 - u0 - 2 * e) * T, 1e-4);
        ctW = u1 - u0;
        c->width_mm = ctW;
    }
    double lc = fmax(T, 0.05);
    D.pick = 1 - pow(1 - 0.10, fmax(dist, 0.3 * px) / lc);
    D.drag = 1 - pow(1 - 0.30, fmax(dist, 0.3 * px) / lc);
    double smx = c->contact ? cur->x - c->ex : 0, smy = c->contact ? cur->y - c->ey : 0;
    /* projected swept width (for the starvation estimate) */
    double wproj = 2 * e + (shape == 0 || shape == 3 ? ctW
                   : fabs(ctW * (ux * (-(vy)) + uy * vx)) / fmax(v, 1e-9) + T);
    if (v < 1e-6) wproj = ctW;
    if (shape == 0 || shape == 3) c->width_mm = ctW;
    else c->width_mm = wproj;
    /* touchdown and dwell */
    double reserved = 0;
    if (!c->contact) {
        double Vt = c->m * (0.05 + 0.35 * c->overload) * (t->quill ? 1.2 : 1.0);
        Vt = fmin(Vt, c->m);
        double r = iw_clamp(cap_radius(Vt, 0.9), 0.1, 0.2 * ctW + 0.08);
        add_blob(&D, px, cur->x, cur->y, fmax(r, 0.3 * ctW), r, atan2(uy, ux), Vt);
        reserved += Vt; c->overload *= 0.55;
    }
    if (v < 10) {
        double q = (c->m - reserved) * (1 - exp(-DT / 0.15)) * exp(-v / 4.0);
        if (q > 0) {
            c->dwell_vol += q;
            double r = cap_radius(c->dwell_vol, 0.6);
            add_blob(&D, px, cur->x, cur->y, fmax(r, 0.45 * ctW), fmax(r, 0.5 * T + e), atan2(uy, ux), q);
            reserved += q;
        }
    } else if (v > 20) c->dwell_vol = 0;
    /* pointed quill: light catch on upstrokes (keratin is soft) */
    uint64_t key = ((uint64_t)c->nstroke << 32) ^ (uint64_t)c->nemit;
    double href = tip_height(c, s, cur), sig = sqrt(fmax(c->sig2_abs, 0.25));
    if (t->quill && (shape == 3 || shape == 2) && v > 3 && dist > 0) {
        double push = -((vx * ca + vy * sa) / v);
        double lam = 0.006 * push * fabs(push) * pow(sig / 4.0, 1.3) * (0.3 + F) * (1.0 - 0.6 * t->wear);
        if (push > 0 && h01(c->seed, key, 3) < 1 - exp(-lam * dist)) {
            c->nsnag++;
            double Vs = fmin(0.4 * fmax(0, c->m - reserved), 0.004);
            spatter(&D, c, px, cur->x, cur->y, vx / v, vy / v, v, Vs, 1 + (int)(3 * h01(c->seed, key, 5)), key);
            reserved += Vs;
        }
    }
    D.h_um = (t->quill ? 26.0 : 24.0) * pow(55.0 / (v + 55.0), 0.25) * (0.75 + 0.25 * bead);
    D.v_line_max = fmax(0, c->m - reserved) * (1 - 0.85 * c->crust);
    double need_est = D.h_um * 1e-3 * wproj * fmax(dist, 0.3 * px) + 1e-12;
    double starve = 1 - fmin(1, D.v_line_max / need_est);
    c->starve += (starve - c->starve) * (1 - exp(-DT / 0.02));
    double reach = (5 + 15 * sqrt(lev) * (1 - c->starve)) + 18 * pow(F, 0.7) * (1 - 0.5 * c->starve);
    D.href = href;
    /* streaks along the edge: starving broad edge, frayed quill keratin */
    double fray = t->quill ? t->q_fray * (1 + 1.5 * t->wear) : 0;
    double samp = 14 * c->starve + 10 * fray * (1 + 1.5 * c->starve);
    if (t->quill && c->width_mm < 0.2) reach -= 9 * fray;     /* hairline breakup */
    if (samp > 0.3) {
        D.streak_amp = samp; D.streak_scale = (t->quill ? 0.06 : 0.1) / px;
        D.sdx = ux; D.sdy = uy; D.stab = c->stab;
        reach -= 0.6 * samp;
        double sg = sqrt(fmax(c->sig2, 0.25));
        D.gate_thr = 2.2 * sg - reach; D.gate_band = 0.35 * sg + 0.6 + 0.2 * samp;
        if (D.gate_thr + D.gate_band < -4.5 * sg - 1.5 * samp - 3) D.gate_thr = -1e9;   /* nothing to gate */
    } else set_gate(&D, c, reach);
    double V = dep_run(&D, s, fp);
    fp->ink_id = c->ink; fp->sx = smx; fp->sy = smy;
    c->splay = splay;
    com_after_emit(c, &D, cur, V);
    return 1;
}
static void bn_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    bnib *t = st; t->c.m += picked;
    if (t->c.m > t->c.m_cap) { t->c.R += t->c.m - t->c.m_cap; t->c.m = t->c.m_cap; }
}
static int bn_query(void *st, const char *key, double *out) {
    bnib *t = st;
    if (!strcmp(key, "wear")) { *out = t->wear; return 1; }
    return com_query(&t->c, key, out);
}
static void bn_wipe(void *st, iw_sim *s, double a) { com_wipe(&((bnib *)st)->c, a); }
const iw_tool_vt iw_vt_broad_nib = {"broad-nib", bn_create, bn_destroy, bn_load, bn_pen_down,
                                    bn_footprint, bn_after, bn_pen_up, bn_idle, bn_query, bn_wipe};

/* ================================================================ quill */
/* opening_shape enum: 0 round, 1 square, 2 oblique, 3 pointed, 4 chisel  */
static void *qu_create(iw_sim *s, const iw_kv *kv, int n) {
    bnib *t = calloc(1, sizeof *t);
    t->quill = 1;
    t->q_open = iw_kv_get(kv, n, "opening_width", 0.6);
    t->shape = (int)iw_kv_get(kv, n, "opening_shape", 0);
    t->oblique = iw_kv_get(kv, n, "oblique_angle", 0.0);
    t->q_slit = iw_kv_get(kv, n, "slit_length", 8.0);
    t->q_flex = iw_kv_get(kv, n, "flexibility", 0.5);
    t->q_wall = iw_kv_get(kv, n, "wall_thickness", 0.25);
    t->q_wear_rate = iw_kv_get(kv, n, "wear_rate", 0.2);
    t->q_fray = iw_kv_get(kv, n, "fray", 0.2);
    t->feed = iw_kv_get(kv, n, "feed", 1.0);
    /* slit tines as cantilevers: k ~ (1/L^3) -> scale with (8/L)^1.5 here */
    t->q_kq = 0.25 + 3.0 * (1 - t->q_flex) * pow(8.0 / t->q_slit, 1.5);
    t->q_smax = (0.15 + 0.8 * t->q_flex) * sqrt(t->q_slit / 8.0);
    t->W = t->q_open; t->T = 0.1; t->cr = 0.02; t->k = t->q_kq;
    double cap = iw_kv_get(kv, n, "capacity", 10.0);
    com_init(&t->c, s, cap, 0.02 + 0.01 * t->q_open);
    return t;
}
const iw_tool_vt iw_vt_quill = {"quill", qu_create, bn_destroy, bn_load, bn_pen_down,
                                bn_footprint, bn_after, bn_pen_up, bn_idle, bn_query, bn_wipe};

/* ======================================================= technical pen */
typedef struct {
    common c;
    double D, bore, tol, needle, flow;
    double prime;
} tpen;

static void *tp_create(iw_sim *s, const iw_kv *kv, int n) {
    tpen *t = calloc(1, sizeof *t);
    t->D = iw_kv_get(kv, n, "tube_diameter", 0.35);
    t->bore = iw_kv_get(kv, n, "tube_bore", 0.2);
    t->tol = iw_kv_get(kv, n, "tilt_tolerance", 12 * D_PI / 180);
    t->needle = iw_kv_get(kv, n, "needle_weight", 0.02);
    t->flow = iw_kv_get(kv, n, "flow_rate", 0.25);
    com_init(&t->c, s, iw_kv_get(kv, n, "reservoir", 1000.0), 0.002 + 0.01 * t->D * t->D);
    t->c.R_res = 0.01 * t->c.cap;
    return t;
}
static void tp_destroy(void *st) { free(st); }
static void tp_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    tpen *t = st; common *c = &t->c;
    c->ink = ink->id; c->visc = fmax(0.5, ink->viscosity); c->gamma = ink->surface_tension; c->dry = ink->drying_rate;
    c->R = c->cap; c->m = c->m_cap; c->crust = 0; c->overload = 0;
}
static void tp_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    common *base = st;   /* first member of all three tool states */
    base->seed = base->tool_seed ^ s->stroke_key;
    tpen *t = st; t->c.contact = 0; t->c.arc = 0; t->c.nstroke++; t->c.acc_dt = 0; t->prime = 0;
}
static void tp_pen_up(void *st, iw_sim *s, const iw_sample *s1) { ((tpen *)st)->c.contact = 0; }
static void tp_idle(void *st, iw_sim *s, double dt) {
    tpen *t = st;
    com_idle(&t->c, dt, 0.05, 90.0, 0.2 * t->flow);   /* only the tube end is exposed */
}
static int tp_footprint(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur, double dt, iw_footprint *fp) {
    tpen *t = st; common *c = &t->c;
    double px = s->px_mm, F;
    if (c->ink < 0 || dt <= 0) return 0;
    if (!com_force(cur, 20.0, &F)) { c->contact = 0; c->acc_dt = 0; t->prime = 0; return 0; }
    if (!com_should_emit(c, cur, dt, px)) return 0;
    double DT = c->acc_dt;
    double az = cur->azimuth, tilt = cur->tilt, v = hypot(cur->vx, cur->vy);
    double dist = c->contact ? hypot(cur->x - c->ex, cur->y - c->ey) : 0;
    c->arc += dist; c->total_mm += dist;
    /* flow starts on touch; the needle weight primes it */
    double tau_p = 0.012 * (0.02 / (t->needle + 0.003)) * (1 + 4 * c->crust);
    t->prime = 1 - (1 - t->prime) * exp(-DT / tau_p);
    c->crust *= exp(-DT / 0.4);
    double Q = t->flow * com_level(c, 0.05) * pow(4.0 / c->visc, 0.2) * t->prime * (1 - 0.95 * c->crust);
    com_feed(c, Q, DT);
    double r = 0.5 * t->D, e = 0.006;
    dep D; dep_init(&D, c);
    frame f = {cur->x, cur->y, -sin(az), cos(az), cos(az), sin(az), 1.0 / px};
    double over = tilt - t->tol, skipf = 0;
    if (over <= 0) {
        poly_ellipse(&D.s1[D.n1++], &f, 0, 0, r + e, r + e, 1);
        poly_ellipse(&D.ct[D.nct], &f, 0, 0, r, r, 1);
        D.cpress[D.nct++] = F / (D_PI * r * r);
    } else {
        /* the hand-side rim lifts: ink wets only where the face gap < h_w */
        double vc = -r + (0.022 / tan(over));
        poly_disc_cut(&D.s1[D.n1++], &f, r + e, fmin(vc, r + e), 1);
        poly_disc_cut(&D.ct[D.nct], &f, r, fmin(-r + 0.01 / tan(over), r), 1);
        D.cpress[D.nct++] = F / fmax(0.3 * r * r, 1e-4);
        double nz = iw_value_noise2(c->seed ^ (uint64_t)c->nstroke, c->arc / 0.35, 0.7);
        skipf = 0.8 * smooth(0.0, 0.3, over);            /* gaps grow over ~17 deg past tolerance */
        if (nz < -0.75 + 1.5 * skipf) D.line_mul = 0.0;
    }
    D.pick = 1 - pow(1 - 0.05, fmax(dist, 0.3 * px) / t->D);
    D.drag = 1 - pow(1 - 0.2, fmax(dist, 0.3 * px) / t->D);
    double smx = c->contact ? cur->x - c->ex : 0, smy = c->contact ? cur->y - c->ey : 0;
    D.h_um = 11.0 * pow(40.0 / (v + 40.0), 0.15);
    D.v_line_max = c->m;
    double need_est = D.h_um * 1e-3 * (t->D + 2 * e) * fmax(dist, 0.3 * px) + 1e-12;
    double starve = 1 - fmin(1, D.v_line_max / need_est);
    c->starve += (starve - c->starve) * (1 - exp(-DT / 0.02));
    D.href = tip_height(c, s, cur);
    set_gate(&D, c, 14 + 10 * (1 - c->starve) + 15 * pow(F, 0.7));
    c->width_mm = 2 * (r + e); c->rr = skipf;
    double V = dep_run(&D, s, fp);
    fp->ink_id = c->ink; fp->sx = smx; fp->sy = smy;
    com_after_emit(c, &D, cur, V);
    return 1;
}
static void tp_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    tpen *t = st; t->c.R += picked;
}
static int tp_query(void *st, const char *key, double *out) {
    tpen *t = st;
    if (!strcmp(key, "prime")) { *out = t->prime; return 1; }
    if (!strcmp(key, "skip")) { *out = t->c.rr; return 1; }
    return com_query(&t->c, key, out);
}
/* the cartridge is sealed: a rag only takes the drop on the tube tip */
static void tp_wipe(void *st, iw_sim *s, double a) { ((tpen *)st)->c.m *= 1 - a; }
const iw_tool_vt iw_vt_technical_pen = {"technical-pen", tp_create, tp_destroy, tp_load, tp_pen_down,
                                        tp_footprint, tp_after, tp_pen_up, tp_idle, tp_query, tp_wipe};
