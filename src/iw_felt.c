/* iw_felt.c -- felt / fineliner / marker / brush-pen tips. OWNER: Team E.
 *
 * Units: mm, uL, um film, N, s.  Model:
 *  - The felt holds m = sat * felt_capacity uL. Darcy/capillary feed from the
 *    reservoir: dm/dt = min(capillary_feed, cap*(sat_max - sat)/recovery) - out.
 *    Long fast strokes drain it (lighter, streaky), pauses recover it.
 *  - Paper wicks ink out of the felt: film per pass ~ T0 * sat^1.3, more when
 *    slow (longer contact); a dwell flux bleeds while the tip rests and spreads
 *    over a meniscus halo whose radius grows ~ sqrt(dwell) (pause blots).
 *  - Geometry: bullet = spherical cap a = sqrt(2 R d) under compression
 *    d = F/compression; needle = sleeved disc; chisel = rounded rectangle along
 *    azimuth+90deg+rotation; brush = flexible tip trailing the motion.
 *    Wear mushrooms the tip.
 *  - Dry felt: deposit is gated by tooth (reach ~ sat^2) and broken into
 *    streaks by felt fibre channels fixed to the tip.
 */
#include "iw_internal.h"

/* ------------------------------------------------ Team E shared helpers */
static inline double e_sat(double x) { return x < 0 ? 0 : (x > 1 ? 1 : x); }
static inline double e_smooth(double x) { x = e_sat(x); return x * x * (3 - 2 * x); }
/* paper HEIGHT at a global pixel through a 2x2 direct-mapped tile cache
 * (footprints straddling tile seams do not thrash). */
typedef struct { iw_sim *s; int tx, ty; const float *h; int ktx[4], kty[4]; const float *kh[4]; } e_hcache;
static inline float e_height(e_hcache *c, int gx, int gy) {
    if (gx < 0 || gy < 0) return 0.0f;
    int tx = gx >> IW_TILE_SHIFT, ty = gy >> IW_TILE_SHIFT, slot = (tx & 1) | ((ty & 1) << 1);
    if (c->tx != -999 - 7) {                     /* first use: invalidate all slots */
        for (int k = 0; k < 4; ++k) { c->ktx[k] = -1; c->kty[k] = -1; c->kh[k] = NULL; }
        c->tx = -999 - 7;
    }
    if (c->ktx[slot] != tx || c->kty[slot] != ty) {
        iw_tile *t = iw_sim_tile_paper(c->s, tx, ty);
        c->ktx[slot] = tx; c->kty[slot] = ty; c->kh[slot] = t ? IW_PF(t, IW_P_HEIGHT) : NULL;
    }
    const float *h = c->kh[slot];
    return h ? h[((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1))] : 0.0f;
}
typedef struct { double m, v; int n; } e_tooth;
static void e_tooth_add(e_tooth *t, double h) {
    if (t->n < 100000) t->n++;
    double a = 1.0 / (t->n < 96 ? t->n : 96), d = h - t->m;
    t->m += a * d; t->v += a * (d * d - t->v);
}
static double e_tooth_sd(const e_tooth *t) { return sqrt(t->v > 0.01 ? t->v : 0.01); }
static void e_tooth_seed(e_tooth *t, iw_sim *s, double x_mm, double y_mm, uint64_t seed) {
    e_hcache hc = {.s = s, .tx = -999};
    for (int k = 0; k < 24; ++k) {
        double ox = (iw_hash_unit(seed, k, 1) - 0.5) * 2.0, oy = (iw_hash_unit(seed, k, 2) - 0.5) * 2.0;
        e_tooth_add(t, e_height(&hc, (int)floor((x_mm + ox) / s->px_mm), (int)floor((y_mm + oy) / s->px_mm)));
    }
}
/* ---------------------------------------------------------------------- */

enum { FT_BULLET = 0, FT_CHISEL, FT_NEEDLE, FT_BRUSH };

typedef struct {
    int shape; uint64_t seed, tool_seed;
    double d, cw, ct, cang, poros, feed, fcap, comp, trec, wear, dry, res_cap;
    double sat, res, dwell, mush, T0, kh, Jd;
    double bx, by, travel;
    double acc_dt, acc_dist, acc_mx, acc_my;
    e_tooth tooth;
    int ink_id; long stroke, nstamp;
    int pv_ok, pv_rect; double pv_cx, pv_cy, pv_ca, pv_sa, pv_A, pv_B, pv_rr;   /* previous stamp, px */
} felt_t;

/* coverage of an ellipse (A along angle, B across) or rounded rectangle, px units */
static inline double ft_cov(double qx, double qy, double ca, double sa, double Ap, double Bp, int rect, double rrp) {
    double u = qx * ca + qy * sa, vv = -qx * sa + qy * ca;
    if (rect) {
        double ex = fabs(u) - (Ap - rrp), ey = fabs(vv) - (Bp - rrp);
        double o = hypot(fmax(ex, 0), fmax(ey, 0)) + fmin(fmax(ex, ey), 0) - rrp;
        return e_sat(0.5 - o);
    }
    double r2 = (u * u) / (Ap * Ap) + (vv * vv) / (Bp * Bp);
    double m = Ap < Bp ? Ap : Bp;
    if (r2 < (1 - 1.0 / m) * (1 - 1.0 / m) && m > 1) return 1.0;
    if (r2 > (1 + 1.0 / m) * (1 + 1.0 / m) * 1.21) return 0.0;
    double r = sqrt(r2);
    if (r < 1e-6) return Bp < 0.7 ? Bp / 0.7 : 1.0;
    double g = sqrt(u * u / (Ap * Ap * Ap * Ap) + vv * vv / (Bp * Bp * Bp * Bp)) / r;
    double c = e_sat(0.5 - (r - 1) / (g + 1e-9));
    return Bp < 0.7 ? c * Bp / 0.7 : c;
}

static void *ft_create(iw_sim *s, const iw_kv *kv, int n) {
    felt_t *f = calloc(1, sizeof *f);
    f->shape = (int)iw_clamp(iw_kv_get(kv, n, "tip_shape", 0), 0, 3);
    f->d = iw_kv_get(kv, n, "tip_diameter", 0.4);
    f->cw = iw_kv_get(kv, n, "chisel_width", 5.0);
    f->ct = iw_kv_get(kv, n, "chisel_thickness", 1.5);
    f->cang = iw_kv_get(kv, n, "chisel_angle", 0.785);
    f->poros = iw_kv_get(kv, n, "porosity", 0.6);
    f->feed = iw_kv_get(kv, n, "capillary_feed", 0.3);
    f->fcap = iw_kv_get(kv, n, "felt_capacity", 1.0);
    f->comp = iw_kv_get(kv, n, "compression", 3.0);
    f->trec = iw_kv_get(kv, n, "saturation_recovery", 0.5);
    f->wear = iw_kv_get(kv, n, "wear", 0.1);
    f->dry = iw_kv_get(kv, n, "dryness", 0.0);
    f->res_cap = iw_kv_get(kv, n, "reservoir", 20.0);
    f->seed = f->tool_seed = iw_hash64(iw_sim_seed(s) ^ 0xFE17ull ^ ((uint64_t)s->ntools * 0x9E3779B97F4A7C15ull));
    f->T0 = (4.0 + 3.0 * log2(1.0 + f->fcap / 0.1)) * (0.6 + 0.7 * f->poros);
    f->kh = 0.10 + 0.09 * log2(1.0 + f->fcap / 0.05);
    f->Jd = (8.0 + 30.0 * f->poros) * f->fcap / (f->fcap + 0.2);
    f->ink_id = -1; f->bx = -1;
    return f;
}
static void ft_destroy(void *st) { free(st); }

static void ft_feed(felt_t *f, double dt) {
    if (dt <= 0 || f->ink_id < 0) return;
    double smax = 1.0 - 0.75 * f->dry;
    if (f->sat >= smax) return;
    double resf = e_sat(f->res / (0.03 * f->res_cap + 1e-9));
    double rate = fmin(f->feed * (1.0 - 0.8 * f->dry), f->fcap * (smax - f->sat) / f->trec) * resf;
    double q = fmin(rate * dt, f->res);
    q = fmin(q, (smax - f->sat) * f->fcap);
    f->res -= q; f->sat += q / f->fcap;
}

static void ft_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    (void)s; (void)depth; (void)wipe;
    felt_t *f = st;
    f->ink_id = ink->id;
    f->res = f->res_cap;
    f->sat = fmax(f->sat, (1.0 - 0.75 * f->dry) * e_sat(0.6 + dwell));
}
static void ft_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    felt_t *f = st;
    f->seed = f->tool_seed ^ s->stroke_key;
    f->stroke++;
    f->acc_dt = f->acc_dist = f->acc_mx = f->acc_my = 0;
    f->bx = -cos(s0->azimuth); f->by = -sin(s0->azimuth); f->pv_ok = 0;
    if (f->tooth.n < 24) e_tooth_seed(&f->tooth, s, s0->x, s0->y, f->seed ^ (uint64_t)f->stroke);
}

static int ft_footprint(void *st, iw_sim *s, const iw_sample *pv, const iw_sample *cu, double dt, iw_footprint *fp) {
    felt_t *f = st;
    double px = s->px_mm;
    double F = cu->F >= 0 ? cu->F : (cu->z <= 0 ? -cu->z * f->comp : 0);
    double dx = cu->x - pv->x, dy = cu->y - pv->y, dist = hypot(dx, dy);
    ft_feed(f, dt);
    if (F <= 0.003 || f->ink_id < 0) { f->acc_dt = f->acc_dist = f->acc_mx = f->acc_my = 0; f->pv_ok = 0; return 0; }
    if (f->shape == FT_BRUSH && dist > 1e-9 && dt > 0) {
        double k = 1.0 - exp(-dt / 0.02);
        f->bx += (-dx / dist - f->bx) * k; f->by += (-dy / dist - f->by) * k;
        double bn = hypot(f->bx, f->by); if (bn > 1e-9) { f->bx /= bn; f->by /= bn; }
    }
    f->acc_dt += dt; f->acc_dist += dist; f->acc_mx += dx; f->acc_my += dy;
    double v = dt > 1e-9 ? dist / dt : 0;
    if (v < 3.0) f->dwell += dt; else f->dwell *= exp(-dist / 0.3);
    /* geometry (mm): A = half-length along angle th, B = half-width; rect for chisel */
    double delta = F / f->comp, A, B, th = cu->azimuth, off = 0, rr = 0;
    int rect = 0;
    if (f->shape == FT_BULLET) {
        double R = 0.5 * f->d, a = sqrt(fmax(0.0, 2 * R * delta - delta * delta));
        a = fmin(fmax(a, 0.55 * R), 1.1 * R) + f->mush;
        A = a * (1 + 0.12 * sin(cu->tilt)); B = a;
    } else if (f->shape == FT_NEEDLE) {
        double R = 0.5 * f->d;
        A = B = R * (1 + 0.12 * e_sat(F / (f->comp * 0.08))) + 0.5 * f->mush;
    } else if (f->shape == FT_CHISEL) {
        rect = 1; th = cu->azimuth + 0.5 * M_PI + cu->rotation;
        A = 0.5 * f->cw + 0.2 * delta + f->mush; B = 0.5 * f->ct + 0.3 * delta + f->mush;
        rr = 0.18 * f->ct;
    } else {
        double sm = e_smooth(F / (f->comp * 2.5));
        double w = 0.12 + f->d * sm + f->mush;
        B = 0.5 * w; A = B + 0.2 + 1.2 * sm;
        th = atan2(f->by, f->bx); off = 0.55 * (A - B);
    }
    double travel_step = fmax(0.3 * px, 0.3 * fmin(A, B));
    int last = ((int)cu->flags & IW_S_LAST) != 0;
    if (f->acc_dist < travel_step && f->acc_dt < 0.005 && !last) return 0;
    double adt = f->acc_dt, adist = f->acc_dist, amx = f->acc_mx, amy = f->acc_my;
    f->acc_dt = f->acc_dist = f->acc_mx = f->acc_my = 0;
    double vs = adt > 1e-9 ? adist / adt : 0;
    f->nstamp++; f->travel += adist;
    f->mush += f->wear * adist * 1e-3 * e_sat(F / 1.5) * 0.25 * (rect ? f->ct : f->d);

    double ca = cos(th), sa = sin(th);
    double mx = adist > 1e-9 ? amx / adist : ca, my = adist > 1e-9 ? amy / adist : sa;
    double T = f->T0 * pow(f->sat, 1.3) * (0.55 + 0.45 / (1.0 + vs / 60.0));
    /* dwell bleed spreads over the meniscus halo, conserving the contact flux */
    double a_eq = rect ? sqrt(A * B * 4 / M_PI) : sqrt(A * B);
    double rh = a_eq + f->kh * sqrt(f->dwell * f->sat);
    double Jh = f->Jd * f->sat * adt * (a_eq * a_eq) / (rh * rh) * 1.5;
    double streak = e_sat(1.2 * f->dry + 0.9 * e_smooth((0.5 - f->sat) / 0.4));
    double thr = 0.2 + 0.5 * streak;
    double sd = e_tooth_sd(&f->tooth), htop = f->tooth.m + 1.8 * sd, soft = 0.3 * sd + 0.3;
    double reach = (1.5 + 45.0 * f->sat * f->sat) * (1 - 0.6 * f->dry) + 4.0 * delta + sd * (0.5 + 1.5 * f->sat);
    double hthr = htop - reach, hfloor = f->tooth.m - 3.5 * sd;
    double cx = cu->x / px + f->bx * off / px, cy = cu->y / px + f->by * off / px;
    double Ap = A / px, Bp = B / px, rhp = rh / px, rrp = rr / px;
    double R = fmax(fmax(Ap, Bp), rhp) + 2;
    int x0 = (int)floor(cx - R), y0 = (int)floor(cy - R), w = (int)ceil(2 * R) + 2;
    iw_fp_begin(fp, x0, y0, w, w);
    e_hcache hc = {.s = s, .tx = -999};
    double covsum = 0, V = 0;
    double ux = -my, uy = mx;                     /* lateral axis for streaks */
    for (int j = 0; j < w; ++j) {
        double qy = y0 + j + 0.5 - cy;
        for (int i = 0; i < w; ++i) {
            double qx = x0 + i + 0.5 - cx;
            double cov = ft_cov(qx, qy, ca, sa, Ap, Bp, rect, rrp);
            double halo = 0;
            if (f->dwell > 1e-3) { double rq2 = (qx * qx + qy * qy) / (rhp * rhp); if (rq2 < 1) halo = sqrt(1 - rq2); }
            if (cov <= 0 && halo <= 0) continue;
            double covp = f->pv_ok ? ft_cov(x0 + i + 0.5 - f->pv_cx, y0 + j + 0.5 - f->pv_cy, f->pv_ca, f->pv_sa,
                                            f->pv_A, f->pv_B, f->pv_rect, f->pv_rr) : 0;
            double nw = cov > covp ? cov - covp : 0;
            int k = j * w + i;
            double tf = 1.0;
            if (hthr > hfloor) tf = e_smooth((e_height(&hc, x0 + i, y0 + j) - hthr) / soft + 0.5);
            double sm = 1.0;
            if (streak > 0.01) {
                double l = (qx * ux + qy * uy) * px;
                double g = 0.5 + 0.5 * iw_value_noise2(f->seed, l / 0.035, f->travel / 2.0);
                sm = 1.0 - streak * (1.0 - e_smooth((g - thr) / 0.25));
            }
            double q = nw * tf * sm * T + halo * Jh * (0.3 + 0.7 * tf);
            if (cov > 0) {
                fp->pressure[k] = (float)cov; covsum += cov;
                if (nw > 0) { fp->pickup[k] = (float)(nw * 0.15); fp->drag[k] = (float)(nw * 0.08); }
            }
            if (q > 0) { fp->flow[k] = (float)q; V += q; }
        }
    }
    f->pv_ok = 1; f->pv_rect = rect; f->pv_cx = cx; f->pv_cy = cy; f->pv_ca = ca; f->pv_sa = sa;
    f->pv_A = Ap; f->pv_B = Bp; f->pv_rr = rrp;
    if (covsum > 0) iw_fp_scale(fp, 1, F / (covsum * px * px));
    fp->sx = amx; fp->sy = amy; fp->ink_id = f->ink_id;
    V *= px * px * 1e-3;
    double m = f->sat * f->fcap;
    if (V > m) { iw_fp_scale(fp, 0, m / V); V = m; }
    f->sat = (m - V) / f->fcap;
    return 1;
}
static void ft_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    (void)s; (void)fp;
    felt_t *f = st;
    f->sat = fmin(1.0, f->sat + picked / f->fcap);
}
static void ft_pen_up(void *st, iw_sim *s, const iw_sample *s1) {
    (void)s; (void)s1;
    felt_t *f = st;
    f->acc_dt = f->acc_dist = f->acc_mx = f->acc_my = 0; f->dwell = 0; f->pv_ok = 0;
}
static void ft_idle(void *st, iw_sim *s, double dt) { (void)s; ft_feed(st, dt); }
static int ft_query(void *st, const char *key, double *out) {
    felt_t *f = st;
    if (!strcmp(key, "reservoir")) { *out = f->res; return 1; }
    if (!strcmp(key, "saturation")) { *out = f->sat; return 1; }
    if (!strcmp(key, "wear")) { *out = f->mush; return 1; }
    if (!strcmp(key, "splay")) { *out = 0; return 1; }
    if (!strcmp(key, "dwell")) { *out = f->dwell; return 1; }
    return 0;
}

/* RFC-E1: blotting the tip on a rag drains the felt; the reservoir refills it
 * over saturation_recovery. */
static void ft_wipe(void *st, iw_sim *s, double a) { (void)s; ((felt_t *)st)->sat *= 1.0 - a; }
const iw_tool_vt iw_vt_felt = { "felt", ft_create, ft_destroy, ft_load, ft_pen_down,
                                ft_footprint, ft_after, ft_pen_up, ft_idle, ft_query, ft_wipe };
