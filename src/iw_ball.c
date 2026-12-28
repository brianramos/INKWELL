/* iw_ball.c -- rollerball and ballpoint. OWNER: Team E.
 *
 * Units: mm, uL, um film, N, s.  Model:
 *  - The ball rolls with the motion when friction lets it: roll efficiency
 *    1-exp(-F/F_roll), F_roll from rolling_friction. Revolutions = distance *
 *    eff / (pi d); flow = flow_per_rev * revolutions * supply, where supply
 *    starves above v_starve (set by viscosity, shear thinning, clearance).
 *    The deposit follows rotation: the film on the ball has a texture
 *    indexed by the ball angle.
 *  - Contact is a small ellipse (line width ~0.36-0.6 d, wider with force and
 *    clearance). Ballpoint paste leaves a grooved profile (darker edges).
 *  - Tooth: the rigid ball rides on peaks; ink reaches valleys only down to
 *    the ball sag + paper compression + wet film => grainy lines on rough
 *    paper. Skips are a hazard process: more at speed, on tooth and at low
 *    force; each skip lasts 0.15-1.5 mm.
 *  - Blobs: ink sitting on the ball while idle is released in the first
 *    ~0.4 mm (start blob). Ballpoint paste accumulates on the housing lip
 *    (goop) and is dropped at direction reversals or when it grows too big.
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

typedef struct {
    int paste; uint64_t seed, tool_seed;
    double d, clear, mu, fpr, cone, skip, blob, res_cap;
    double res, film, goop, revs, idle_t;
    double skip_left, skip_depth;
    double dirx, diry; int havedir;
    double travel;
    e_tooth tooth;
    int ink_id; long stroke, nst;
    double visc, shear;
    double acc_dt, acc_dist, acc_dx, acc_dy;
    long nblobs, nstart, nskip;
    int pv_ok; double pv_cx, pv_cy, pv_r;          /* previous contact disc, px */
} ball_t;

static void *bl_create_common(iw_sim *s, const iw_kv *kv, int n, int paste) {
    ball_t *b = calloc(1, sizeof *b);
    b->paste = paste;
    b->d = iw_kv_get(kv, n, "ball_diameter", 0.7);
    b->clear = iw_kv_get(kv, n, "socket_clearance", 0.003);
    b->mu = iw_kv_get(kv, n, "rolling_friction", 0.15);
    b->fpr = iw_kv_get(kv, n, "flow_per_rev", 0.0015);
    b->cone = iw_kv_get(kv, n, "cone_angle", 70 * M_PI / 180);
    b->skip = iw_kv_get(kv, n, "skip", 0.3);
    b->blob = iw_kv_get(kv, n, "blob", 0.3);
    b->res_cap = iw_kv_get(kv, n, "reservoir", 20.0);
    b->seed = b->tool_seed = iw_hash64(iw_sim_seed(s) ^ (paste ? 0xBA11ull : 0x5011ull) ^ ((uint64_t)s->ntools * 0x9E3779B97F4A7C15ull));
    b->ink_id = -1; b->idle_t = 5.0;
    return b;
}
static void *rb_create(iw_sim *s, const iw_kv *kv, int n) { return bl_create_common(s, kv, n, 0); }
static void *bp_create(iw_sim *s, const iw_kv *kv, int n) { return bl_create_common(s, kv, n, 1); }
static void bl_destroy(void *st) { free(st); }
static void bl_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    (void)s; (void)depth; (void)dwell; (void)wipe;
    ball_t *b = st;
    b->ink_id = ink->id; b->res = b->res_cap;
    b->visc = ink->viscosity; b->shear = ink->shear_index;
}
static void bl_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    ball_t *b = st;
    b->seed = b->tool_seed ^ s->stroke_key;
    b->stroke++; b->havedir = 0; b->skip_left = 0; b->pv_ok = 0;
    b->acc_dt = b->acc_dist = b->acc_dx = b->acc_dy = 0;
    if (b->tooth.n < 24) e_tooth_seed(&b->tooth, s, s0->x, s0->y, b->seed ^ (uint64_t)b->stroke);
    if (b->ink_id < 0 || b->res <= 0) return;
    /* ink that crept onto the exposed ball while idle: the start blob */
    double p = 0.2 + 0.7 * b->blob;
    if (iw_hash_unit(b->seed, (uint64_t)b->stroke, 101) < p) {
        double base = b->paste ? 0.0016 : 0.0035;
        double v = base * (0.3 + 1.4 * b->blob) * (0.4 + iw_hash_unit(b->seed, (uint64_t)b->stroke, 102))
                   * (0.35 + 0.65 * (1 - exp(-b->idle_t / 1.5))) * (1 + 40 * b->clear);
        v = fmin(v, b->res);
        b->film += v; b->res -= v;
        if (v > 0) b->nstart++;
    }
    b->idle_t = 0;
}

static int bl_footprint(void *st, iw_sim *s, const iw_sample *pv, const iw_sample *cu, double dt, iw_footprint *fp) {
    ball_t *b = st;
    double px = s->px_mm;
    double F = cu->F >= 0 ? cu->F : (cu->z <= 0 ? -cu->z * 40.0 : 0);
    if (F <= 0.005 || b->ink_id < 0) { b->pv_ok = 0; b->acc_dt = b->acc_dist = b->acc_dx = b->acc_dy = 0; return 0; }
    {
        double ddx = cu->x - pv->x, ddy = cu->y - pv->y;
        b->acc_dx += ddx; b->acc_dy += ddy; b->acc_dist += sqrt(ddx * ddx + ddy * ddy); b->acc_dt += dt;
        double wl = b->d * (b->paste ? 0.4 : 0.6);
        int last = ((int)cu->flags & IW_S_LAST) != 0, first = !b->pv_ok;
        if (!first && !last && b->acc_dist < fmax(0.3 * px, 0.15 * wl) && b->acc_dt < 0.004) return 0;
    }
    double dx = b->acc_dx, dy = b->acc_dy, dist = b->acc_dist;
    dt = b->acc_dt;
    b->acc_dt = b->acc_dist = b->acc_dx = b->acc_dy = 0;
    double v = dt > 1e-9 ? dist / dt : 0;
    b->nst++;
    /* rolling: friction drives the ball; deposit follows the rotation */
    double F_roll = 0.03 + 0.25 * b->mu;
    double eff = 1.0 - exp(-F / F_roll);
    double drev = dist * eff / (M_PI * b->d);
    b->revs += drev; b->travel += dist;
    double vis = b->visc > 0 ? b->visc : (b->paste ? 12000 : 30);
    double v_starve = (b->paste ? 420.0 : 900.0) * pow(vis / (b->paste ? 12000.0 : 30.0), -0.15)
                      * (0.6 + 0.4 / fmax(b->shear, 0.2)) * (1 + 60 * b->clear) * 0.7;
    double supply = 1.0 / (1.0 + pow(v / v_starve, 2));
    double ring = 1.0 + 0.12 * iw_value_noise2(b->seed, b->revs * 7.0, 0.5);   /* ball surface texture */
    double V_line = fmin(b->fpr * drev * supply * ring, b->res);
    /* direction reversal => goop release */
    double V_blob = 0;
    if (dist > 1e-6) {
        double ux = dx / dist, uy = dy / dist;
        if (b->havedir) {
            double cosang = ux * b->dirx + uy * b->diry;
            if (b->paste && cosang < -0.2 && b->goop > 1e-5) { V_blob += 0.75 * b->goop; b->goop *= 0.25; b->nblobs++; }
            double k = 1.0 - exp(-dist / 0.25);
            b->dirx += (ux - b->dirx) * k; b->diry += (uy - b->diry) * k;
            double nn = hypot(b->dirx, b->diry); if (nn > 1e-9) { b->dirx /= nn; b->diry /= nn; }
        } else { b->dirx = ux; b->diry = uy; b->havedir = 1; }
    }
    { double g = fmin(b->res, dist * b->blob * (b->paste ? 6e-6 : 1e-6) * (0.5 + F)); b->goop += g; b->res -= g; }
    double gmax = b->paste ? 0.0012 : 0.002;
    if (b->goop > gmax * (0.6 + 0.8 * iw_hash_unit(b->seed, (uint64_t)b->nst, 33))) { V_blob += 0.8 * b->goop; b->goop *= 0.2; b->nblobs++; }
    /* start blob film on the ball */
    if (b->film > 0) {
        double rel = b->film * (1.0 - exp(-dist / 0.35 - dt / 0.06));
        V_blob += rel; b->film -= rel;
    }
    V_blob = fmin(V_blob, b->res + b->film + 1e-3);
    /* skipping hazard */
    double sd = e_tooth_sd(&b->tooth);
    double gate = 1.0;
    if (b->skip_left > 0) {
        b->skip_left -= dist; gate = b->skip_depth;
    } else if (dist > 0) {
        /* per-mm hazard: starvation bounce at speed, bouncing over tooth (worse when fast),
         * and the ball sliding instead of rolling at very low force */
        double lam = b->skip * ((b->paste ? 0.25 : 0.35) * (v / 250.0) * (v / 250.0)
                                + 0.08 * (sd / 5.0) * (1.0 + v / 200.0) + 2.5 * exp(-F / 0.06));
        if (iw_hash_unit(b->seed, (uint64_t)b->nst, 21) < 1.0 - exp(-lam * dist)) {
            double u = iw_hash_unit(b->seed, (uint64_t)b->nst, 22);
            b->skip_left = (0.1 + 0.8 * u * u) * (1.0 + v / 600.0);
            b->skip_depth = 0.12 * iw_hash_unit(b->seed, (uint64_t)b->nst, 23);
            b->nskip++;
            gate = b->skip_depth;
        }
    }
    if (V_line <= 0 && V_blob <= 0) return 0;
    /* geometry */
    double w = b->d * (b->paste ? 0.36 + 0.12 * e_smooth(F / 2.0) : 0.55 + 0.12 * e_smooth(F / 2.0)) + 8 * b->clear;
    double A = 0.5 * w * (1 + 0.08 * sin(cu->tilt)), B = 0.5 * w, th = cu->azimuth;
    /* the rigid ball rides the peaks; paper compression under the ball (softer when rougher)
     * and the wet film let the ink reach down into the valleys */
    double reach = b->paste ? 0.8 + sd * (1.5 + 1.6 * e_sat(F / 1.2)) * (1 + 60 * b->clear)
                            : 2.0 + sd * (1.8 + 1.2 * e_sat(F / 1.2)) + 1.5 * supply;
    double htop = b->tooth.m + 1.6 * sd, soft = 0.25 * sd + 0.25;
    double cx = cu->x / px, cy = cu->y / px;
    double Ap = A / px, Bp = B / px;
    double rb = 0;
    if (V_blob > 0) rb = sqrt(V_blob / (M_PI * (b->paste ? 0.007 : 0.010))) ;   /* mm, film ~7-10 um */
    double rbp = rb / px;
    double Rr = fmax(fmax(Ap, Bp), rbp) + 2;
    int x0 = (int)floor(cx - Rr), y0 = (int)floor(cy - Rr), wpx = (int)ceil(2 * Rr) + 2;
    iw_fp_begin(fp, x0, y0, wpx, wpx);
    double ca = cos(th), sa = sin(th);
    double lx = -b->diry, ly = b->dirx;            /* lateral axis */
    e_hcache hc = {.s = s, .tx = -999};
    double S_line = 0, S_full = 0, S_blob = 0, covsum = 0;
    float *tmp = fp->drag;                        /* use drag as blob scratch, rewritten below */
    for (int j = 0; j < wpx; ++j) {
        double qy = y0 + j + 0.5 - cy;
        for (int i = 0; i < wpx; ++i) {
            double qx = x0 + i + 0.5 - cx;
            int k = j * wpx + i;
            double u = qx * ca + qy * sa, vv = -qx * sa + qy * ca;
            double r2 = u * u / (Ap * Ap) + vv * vv / (Bp * Bp), cov;
            if (r2 > 1.9) cov = 0;
            else {
                double r = sqrt(r2);
                if (r < 1e-6) cov = 1;
                else {
                    double g = sqrt(u * u / (Ap * Ap * Ap * Ap) + vv * vv / (Bp * Bp * Bp * Bp)) / r;
                    cov = e_sat(0.5 - (r - 1) / (g + 1e-9));
                }
                if (Bp < 0.7) cov *= Bp / 0.7;
            }
            double bl = 0;
            if (rbp > 0) { double rq = sqrt(qx * qx + qy * qy) / rbp; bl = rq < 1.15 ? e_sat((1.15 - rq) / 0.3) * (1 - 0.3 * rq * rq) : 0; }
            tmp[k] = (float)bl; S_blob += bl;
            if (cov <= 0) continue;
            double tf = 1.0;
            if (htop - reach > b->tooth.m - 3.5 * sd) tf = e_smooth((e_height(&hc, x0 + i, y0 + j) - (htop - reach)) / soft + 0.5);
            double lat = fabs(qx * lx + qy * ly) / Bp; if (lat > 1) lat = 1;
            double l2 = lat * lat;
            double prof = b->paste ? 0.65 + 0.7 * l2 * l2 : 1.0 - 0.15 * l2;
            double q = cov * tf * prof * gate;
            fp->flow[k] = (float)q; S_line += q; S_full += cov * prof;
            fp->pressure[k] = (float)cov; covsum += cov;
        }
    }
    double k2ul = px * px * 1e-3;
    double sl = S_full > 0 ? V_line / (S_full * k2ul) : 0;   /* ink not laid stays on the ball */
    double sb = S_blob > 0 ? V_blob / (S_blob * k2ul) : 0;
    double used = 0;
    double rpv = b->pv_r;
    for (int j = 0; j < wpx; ++j)
        for (int i = 0; i < wpx; ++i) {
            int k = j * wpx + i;
            double q = fp->flow[k] * sl + tmp[k] * sb;
            fp->flow[k] = (float)q; used += q;
            double c = fp->pressure[k], cp = 0;
            if (b->pv_ok && c > 0) { double ex = x0 + i + 0.5 - b->pv_cx, ey = y0 + j + 0.5 - b->pv_cy; cp = e_sat(rpv - sqrt(ex * ex + ey * ey) + 0.5); }
            double nw = c > cp ? c - cp : 0;
            fp->drag[k] = (float)(nw * 0.12);
            fp->pickup[k] = (float)(nw * 0.05);
        }
    b->pv_ok = 1; b->pv_cx = cx; b->pv_cy = cy; b->pv_r = 0.5 * (Ap + Bp);
    used *= k2ul;
    b->res = fmax(0.0, b->res - (S_full > 0 ? V_line * S_line / S_full : 0));
    if (covsum > 0) iw_fp_scale(fp, 1, F / (covsum * px * px));
    fp->sx = dx; fp->sy = dy; fp->ink_id = b->ink_id;
    return used > 0;
}
static void bl_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    (void)s; (void)fp;
    ball_t *b = st; b->film += picked * 0.5;
}
static void bl_pen_up(void *st, iw_sim *s, const iw_sample *s1) { (void)st; (void)s; (void)s1; }
static void bl_idle(void *st, iw_sim *s, double dt) { (void)s; ball_t *b = st; b->idle_t += dt; }
static int bl_query(void *st, const char *key, double *out) {
    ball_t *b = st;
    if (!strcmp(key, "reservoir")) { *out = b->res; return 1; }
    if (!strcmp(key, "revolutions")) { *out = b->revs; return 1; }
    if (!strcmp(key, "goop")) { *out = b->goop; return 1; }
    if (!strcmp(key, "blobs")) { *out = (double)b->nblobs; return 1; }
    if (!strcmp(key, "start_blobs")) { *out = (double)b->nstart; return 1; }
    if (!strcmp(key, "skips")) { *out = (double)b->nskip; return 1; }
    if (!strcmp(key, "saturation")) { *out = b->res / (b->res_cap + 1e-12); return 1; }
    if (!strcmp(key, "splay") || !strcmp(key, "wear")) { *out = 0; return 1; }
    return 0;
}

/* RFC-E1: wiping the point removes the goop on the housing lip and the ball film */
static void bl_wipe(void *st, iw_sim *s, double a) {
    (void)s;
    ball_t *b = st;
    b->goop *= 1.0 - a; b->film *= 1.0 - a;
}
const iw_tool_vt iw_vt_rollerball = { "rollerball", rb_create, bl_destroy, bl_load, bl_pen_down,
                                      bl_footprint, bl_after, bl_pen_up, bl_idle, bl_query, bl_wipe };
const iw_tool_vt iw_vt_ballpoint  = { "ballpoint", bp_create, bl_destroy, bl_load, bl_pen_down,
                                      bl_footprint, bl_after, bl_pen_up, bl_idle, bl_query, bl_wipe };
