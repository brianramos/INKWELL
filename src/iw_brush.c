/* iw_brush.c -- bristle-bundle brush. OWNER: Team E.
 *
 * Units: mm, uL, um film, N, s.  Model:
 *  - The head is NCL clumps of hair. Each clump has a rest lateral position
 *    across the head, a group (the clump bundle it sticks to when the brush
 *    dries and splits), a holding factor (absorbency scatter) and its own load.
 *  - The belly is a reservoir that feeds the clumps by capillarity
 *    (rate kf * hold_j * deficit * sqrt(belly fill)).
 *  - Contact: force F bends the head. press p = F/F_full (F_full from
 *    stiffness, diameter^2/length) sets the contact length Lc measured from
 *    the tip and the flattening of the hairs. The contact patch is the head
 *    profile (pointed tip -> belly -> ferrule) laid along the bend direction b,
 *    which trails the motion with a damped lag (tip trails, swings in turns).
 *  - Ink transfer per lateral position is the union of clump tracks. Track
 *    width shrinks with load and clumps pull into their groups as the brush
 *    dries => split bristle tracks. Film per pass grows with load, a dwell
 *    term bleeds while the brush rests. Every pixel is gated by tooth: the ink
 *    reaches R_j um below the local peak level (R ~ load^2.2, less at speed)
 *    => dry brush and flying white.
 *  - Stamps every ~5% of the contact length (>= 0.6 px) or 8 ms; deposits are
 *    distance/time weighted so results do not depend on sample density.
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
typedef struct { double m, v; int n; } e_tooth;      /* running tooth statistics (um) */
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

#define NCLMAX 64
#define NBIN 160
#define NPROF 64
#define RSPAN 1.25
#define NTAP 12
static const double TAPS[NTAP] = {0.03, 0.06, 0.1, 0.15, 0.22, 0.32, 0.45, 0.62, 0.85, 1.15, 1.5, 2.0};  /* mm upstream */

typedef struct {
    int ncl, hair; uint64_t seed, tool_seed;
    double carry, fringe;
    double L, D, stiff, belly, bsize, tipq, cap, split, spring, damping;
    double habs, hspring, F_full, kz, w_min, Wb;
    double r0[NCLMAX], grp[NCLMAX], hold[NCLMAX], load[NCLMAX], capj[NCLMAX], jit[NCLMAX];
    double Tj[NCLMAX], Rj[NCLMAX], rj[NCLMAX], kwj[NCLMAX], drawj[NCLMAX];
    double belly_ul, belly_cap;
    double bx, by, p_eff, splay;
    double acc_dt, acc_dist, acc_mx, acc_my;
    e_tooth tooth;
    int ink_id; long stroke, nstamp;
    float dens[NBIN], reach[NBIN];
    double sumTK[NBIN], binvol[NBIN];
    double chw[NPROF];
    float hairmod[NBIN], hairden[NBIN];   /* hair-group structure across the head (per stamp) */
    float level[NBIN], fall[NBIN], film[NBIN];   /* per-track contact: press level um, tip fall um/mm^2, meniscus um */
    double travel;
    int pv_ok; double pvTx, pvTy, pvbx, pvby, pvLp, pvchw[NPROF];   /* previous stamp, px */
} brush_t;

/* coverage of a contact teardrop at a pixel centre q (px, relative to its tip) */
static inline double br_cov(double qx, double qy, double bx, double by, double Lp, const double *chwp) {
    double sp = -(qx * bx + qy * by);
    if (sp < -1 || sp > Lp + 1) return 0;
    double kf = iw_clamp(sp / (Lp + 1e-9), 0, 1) * (NPROF - 1);
    int ki = (int)kf; if (ki > NPROF - 2) ki = NPROF - 2;
    double hw = chwp[ki] + (chwp[ki + 1] - chwp[ki]) * (kf - ki);
    double cl = e_sat((hw - fabs(qx * (-by) + qy * bx)) / 1.6 + 0.5);
    if (cl <= 0) return 0;
    return cl * e_sat(sp + 0.5) * e_sat(Lp - sp + 0.5);
}

static const double HAIR_ABS[6] = {1.0, 0.65, 1.35, 1.2, 0.9, 1.0};
static const double HAIR_SPRING[6] = {0.8, 0.9, 0.3, 0.25, 0.85, 0.6};

static double br_width(const brush_t *b, double q) {      /* head width at q (0 tip .. 1 ferrule) */
    double qb = iw_clamp(1.0 - b->belly, 0.08, 0.92);
    if (q <= 0) return b->w_min;
    if (q < qb) {
        double e = 0.8 + 1.2 * b->tipq;
        return b->w_min + (b->Wb - b->w_min) * pow(sin(0.5 * M_PI * q / qb), e);
    }
    if (q >= 1) return b->D;
    return b->Wb + (b->D - b->Wb) * e_smooth((q - qb) / (1 - qb));
}

static void *br_create(iw_sim *s, const iw_kv *kv, int n) {
    brush_t *b = calloc(1, sizeof *b);
    b->carry = e_sat(iw_kv_get(kv, n, "carry", 0));
    b->fringe = e_sat(iw_kv_get(kv, n, "fringe", 0));
    b->L = iw_kv_get(kv, n, "length", 14);
    b->D = iw_kv_get(kv, n, "diameter", 3.2);
    b->stiff = iw_kv_get(kv, n, "stiffness", 0.5);
    b->belly = iw_kv_get(kv, n, "belly", 0.55);
    b->bsize = iw_kv_get(kv, n, "belly_size", 1.15);
    b->tipq = iw_kv_get(kv, n, "tip", 0.85);
    b->hair = (int)iw_clamp(iw_kv_get(kv, n, "hair", 0), 0, 5);
    b->cap = iw_kv_get(kv, n, "capacity", 80);
    b->split = iw_kv_get(kv, n, "split", 0.3);
    b->spring = iw_kv_get(kv, n, "spring", 0.6);
    b->damping = iw_kv_get(kv, n, "damping", 0.5);
    double bristles = iw_kv_get(kv, n, "bristles", 600);
    b->habs = HAIR_ABS[b->hair]; b->hspring = HAIR_SPRING[b->hair];
    b->ncl = (int)iw_clamp(floor(1.5 * sqrt(bristles) + 0.5), 12, NCLMAX);
    b->seed = b->tool_seed = iw_hash64(iw_sim_seed(s) ^ 0xB2B5ull ^ ((uint64_t)s->ntools * 0x9E3779B97F4A7C15ull));
    b->Wb = b->D * b->bsize;
    b->w_min = 0.03 + 0.12 * (1 - b->tipq);
    b->F_full = (0.22 + 1.4 * b->stiff) * pow(b->D / 3.0, 2) * (14.0 / b->L) * (0.7 + 0.3 * b->hspring);
    if (b->F_full < 0.05) b->F_full = 0.05;
    b->kz = b->F_full / (0.3 * b->L);
    /* groups for splitting: 3..8 bundles at random centres */
    int ng = 3 + (int)(b->split * 4.0 + iw_hash_unit(b->seed, 7, 7) * 1.99);
    double gc[16];
    for (int g = 0; g < ng; ++g)
        gc[g] = -1 + (2.0 * g + 1) / ng + (iw_hash_unit(b->seed, 11, g) - 0.5) * 0.7 / ng;
    double hs = 0;
    for (int j = 0; j < b->ncl; ++j) {
        double r = -1 + (2.0 * j + 1) / b->ncl + (iw_hash_unit(b->seed, 3, j) - 0.5) * 0.8 / b->ncl;
        b->r0[j] = r;
        int g = (int)iw_clamp(floor((r + 1) * 0.5 * ng), 0, ng - 1);
        b->grp[j] = gc[g] * 0.92;
        b->hold[j] = 0.6 + 0.8 * iw_hash_unit(b->seed, 5, j);
        hs += b->hold[j];
    }
    b->belly_cap = 0.65 * b->cap;
    for (int j = 0; j < b->ncl; ++j) b->capj[j] = 0.35 * b->cap * b->hold[j] / hs;
    b->ink_id = -1; b->bx = -1; b->by = 0;
    return b;
}
static void br_destroy(void *st) { free(st); }

static void br_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    (void)s;
    brush_t *b = st;
    double q = e_sat(depth / (0.8 * b->L));
    double soak = 1.0 - exp(-dwell / (0.12 + 0.25 * b->habs));
    double frac = (0.15 + 0.85 * q) * (0.35 + 0.65 * soak) * (1.0 - 0.6 * e_sat(wipe));
    double total = b->cap * frac, cl = 0;
    for (int j = 0; j < b->ncl; ++j) cl += b->capj[j];
    double fc = fmin(1.0, total / (cl + 1e-12));             /* the tip charges first */
    for (int j = 0; j < b->ncl; ++j) { b->load[j] = b->capj[j] * fc; total -= b->load[j]; }
    b->belly_ul = iw_clamp(total, 0, b->belly_cap);
    b->ink_id = ink->id;
}

static void br_pen_down(void *st, iw_sim *s, const iw_sample *s0) {
    brush_t *b = st;
    b->seed = b->tool_seed ^ s->stroke_key;
    b->stroke++;
    b->bx = -cos(s0->azimuth); b->by = -sin(s0->azimuth);
    {   /* landing while already moving: the hairs already trail the motion */
        double v = sqrt(s0->vx * s0->vx + s0->vy * s0->vy);
        if (v > 1.0) {
            double wv = 3.0 * v / (v + 6.0), wa = 0.15 + sin(s0->tilt);
            double tx = wa * b->bx - wv * s0->vx / v, ty = wa * b->by - wv * s0->vy / v, tn = sqrt(tx * tx + ty * ty);
            if (tn > 1e-9) { b->bx = tx / tn; b->by = ty / tn; }
        }
    }
    b->p_eff = 0; b->acc_dt = b->acc_dist = b->acc_mx = b->acc_my = 0; b->pv_ok = 0;
    if (b->tooth.n < 24) e_tooth_seed(&b->tooth, s, s0->x, s0->y, b->seed ^ (uint64_t)b->stroke);
}

static void br_feed(brush_t *b, double dt) {
    if (dt <= 0 || b->belly_ul <= 0) return;
    double bf = sqrt(e_sat(b->belly_ul / (b->belly_cap + 1e-12)));
    for (int j = 0; j < b->ncl && b->belly_ul > 0; ++j) {
        double need = b->capj[j] - b->load[j];
        if (need <= 0) continue;
        double f = need * (1.0 - exp(-dt * 5.0 * b->hold[j] * b->habs * bf));
        if (f > b->belly_ul) f = b->belly_ul;
        b->load[j] += f; b->belly_ul -= f;
    }
}

static inline double br_kernel(double u) {
    u = fabs(u);
    return u <= 0.45 ? 1.0 : (u >= 1 ? 0.0 : 1.0 - e_smooth((u - 0.45) / 0.55));
}

static int br_footprint(void *st, iw_sim *s, const iw_sample *pv, const iw_sample *cu, double dt, iw_footprint *fp) {
    brush_t *b = st;
    double px = s->px_mm;
    double F = cu->F >= 0 ? cu->F : (cu->z <= 0 ? -cu->z * b->kz : 0);
    double dx = cu->x - pv->x, dy = cu->y - pv->y, dist = hypot(dx, dy);
    double v = dt > 1e-9 ? dist / dt : 0;
    /* bend direction b: away from the hand at rest, trailing the motion */
    {
        double wa = 0.15 + sin(cu->tilt), wv = 3.0 * v / (v + 6.0);
        double tx = -wa * cos(cu->azimuth), ty = -wa * sin(cu->azimuth);
        if (dist > 1e-9) { tx -= wv * dx / dist; ty -= wv * dy / dist; }
        double tn = hypot(tx, ty);
        if (tn > 1e-9 && dt > 0) {
            double k = 1.0 - exp(-dt / (0.004 + 0.03 * b->damping));
            b->bx += (tx / tn - b->bx) * k; b->by += (ty / tn - b->by) * k;
            double bn = hypot(b->bx, b->by);
            if (bn < 1e-6) { b->bx = tx / tn; b->by = ty / tn; } else { b->bx /= bn; b->by /= bn; }
        }
    }
    if (dt > 0) {
        double pt = F / b->F_full;
        /* pressing loads the head elastically (lag); lifting shortens the contact geometrically */
        double tau_p = pt > b->p_eff ? 0.002 + 0.008 * b->damping : 0.0008 + 0.0015 * b->damping;
        b->p_eff += (pt - b->p_eff) * (1.0 - exp(-dt / tau_p));
        double sp_t = e_smooth((b->p_eff - 0.9) / 1.2) * (1.0 - 0.7 * b->hspring * b->spring);
        if (sp_t > b->splay) b->splay += (sp_t - b->splay) * (1.0 - exp(-dt / 0.05));
        else b->splay *= exp(-dt * (0.3 + 6.0 * b->hspring * b->spring));
    }
    br_feed(b, dt);
    if (F <= 0.002 || b->ink_id < 0) { b->acc_dt = b->acc_dist = b->acc_mx = b->acc_my = 0; b->pv_ok = 0; return 0; }
    b->acc_dt += dt; b->acc_dist += dist; b->acc_mx += dx; b->acc_my += dy;
    double c = 1.0 - exp(-1.8 * fmax(b->p_eff, 0.0));
    double Lc = b->L * fmin(0.95, 0.03 + 0.8 * c);
    int last = ((int)cu->flags & IW_S_LAST) != 0;
    if (b->acc_dist < fmax(0.6 * px, fmin(0.05 * Lc, 0.4)) && b->acc_dt < 0.006 && !last) return 0;

    double adt = b->acc_dt, adist = b->acc_dist, amx = b->acc_mx, amy = b->acc_my;
    b->acc_dt = b->acc_dist = b->acc_mx = b->acc_my = 0;
    s->brush_contact_dt = adt;
    if (adist > 1e-8) s->brush_carry = b->carry;
    double vs = adt > 1e-9 ? adist / adt : 0;
    b->nstamp++;

    /* contact profile (half-widths, mm) from the tip (k=0) to the front (k=NPROF-1) */
    double fl = 1.0 + (0.2 + 0.55 * c) * (1.0 - 0.5 * b->stiff) + 0.5 * b->splay;
    /* Hair groups fan out and recover unevenly as the head travels. Modify
     * the contact BEFORE volume allocation, never the scanned image. Keep the
     * same asymmetric profile in the previous-stamp coverage calculation. */
    double sweep = 0, flare = 0;
    if (b->fringe > 0) {
        double arc = (b->travel + adist) / fmax(1.0, b->D);
        double width = b->fringe * (0.25 + 0.75*c);
        sweep = width * b->D * (0.105 * iw_value_noise2(b->seed ^ 0x5812ULL, arc, 3.1)
              + 0.035 * iw_value_noise2(b->seed ^ 0x149aULL, 3.7*arc, 7.3));
        flare = width * (0.17 * iw_value_noise2(b->seed ^ 0x5827ULL, 1.4*arc, 9.5)
              + 0.085 * iw_value_noise2(b->seed ^ 0x421aULL, 5*arc, 4.2));
    }
    double hwmax = 0;
    for (int k = 0; k < NPROF; ++k) {
        double u = (double)k / (NPROF - 1), sm = u * Lc;
        double front = sqrt(fmax(0.0, 1.0 - pow(u, 4)));
        double w = 0.5 * br_width(b, sm / b->L) * fl * front;
        if (k == 0) w = 0.5 * b->w_min * (1 + b->splay * 4);
        if (b->fringe > 0) w *= (1.0 + flare * sin(M_PI*u));
        b->chw[k] = w; if (w > hwmax) hwmax = w;
    }
    if (b->chw[NPROF - 1] < 0.5 * b->w_min) b->chw[NPROF - 1] = 0.5 * b->w_min;

    /* clump configuration */
    double xs = 0.22 + 0.35 * b->split, xavg = 0, Tmax = 20.0;
    double sd = e_tooth_sd(&b->tooth);
    for (int j = 0; j < b->ncl; ++j) {
        double x = e_sat(b->load[j] / (b->capj[j] + 1e-12));
        xavg += x / b->ncl;
        double pull = e_smooth((xs - x) / xs) * (0.35 + 0.65 * b->split) * (1.0 - 0.4 * e_sat(b->p_eff - 0.6));
        b->jit[j] += (iw_hash_unit(b->seed ^ (uint64_t)b->nstamp, j, 9) - 0.5) * 0.25 / b->ncl;
        b->jit[j] = iw_clamp(b->jit[j], -0.7 / b->ncl, 0.7 / b->ncl);
        b->rj[j] = (b->r0[j] + b->jit[j]) * (1 - pull) + b->grp[j] * pull;
        b->kwj[j] = (1.0 / b->ncl) * (1.3 + 2.6 * pow(x, 0.7)) * (1.0 - 0.55 * pull);
        b->Tj[j] = Tmax * pow(x, 0.85) / (0.8 + 0.2 * b->habs);
        b->Rj[j] = (3.0 + 400.0 * pow(x, 2.2)) / (1.0 + vs / 400.0) + 8.0 * e_sat(b->p_eff) * (1.0 - b->stiff);
        b->drawj[j] = 0;
    }
    double prod[NBIN], sK[NBIN], sRK[NBIN];
    for (int k = 0; k < NBIN; ++k) { prod[k] = 1; sK[k] = 0; sRK[k] = 0; b->sumTK[k] = 0; b->binvol[k] = 0; }
    const double bw = 2 * RSPAN / NBIN;
    for (int j = 0; j < b->ncl; ++j) {
        int k0 = (int)floor((b->rj[j] - b->kwj[j] + RSPAN) / bw), k1 = (int)ceil((b->rj[j] + b->kwj[j] + RSPAN) / bw);
        if (k0 < 0) k0 = 0; if (k1 > NBIN - 1) k1 = NBIN - 1;
        for (int k = k0; k <= k1; ++k) {
            double K = br_kernel((-RSPAN + (k + 0.5) * bw - b->rj[j]) / b->kwj[j]);
            if (K <= 0) continue;
            prod[k] *= (1 - 0.999 * K); sK[k] += K; sRK[k] += K * b->Rj[j]; b->sumTK[k] += K * b->Tj[j];
        }
    }
    /* Each lateral bin is a bristle track. Hair groups (correlated over a few bins, drifting
     * slowly along the stroke) set how deep each track's tips are pressed (level) and how fast
     * a tip falls back after clearing a peak: f(d) = 1/2 a (d/v)^2. */
    b->travel += adist;
    /* a bent, pressed bristle tip snaps back toward the paper at several g */
    double vfl = fmax(vs, 1.0), acc0 = 30000.0 * (0.3 + e_sat(b->p_eff)) * (0.5 + b->stiff);
    double press = 0.35 + 0.65 * e_sat(1.5 * b->p_eff);
    double htop0 = b->tooth.m + 1.8 * sd;
    for (int k = 0; k < NBIN; ++k) {
        /* bristle identity: ~1.6 bins (one hair group) wide, persisting ~25 mm along the stroke.
         * Most tips ride high and only kiss the crests; a few long or pressed ones dig into
         * the valleys and draw near-continuous lines. */
        double nq = 0.6 * iw_value_noise2(b->seed ^ 0x4A1Bull, k / 5.0, b->travel / 25.0)
                  + 0.4 * iw_value_noise2(b->seed ^ 0x5C3Dull, k / 1.7, b->travel / 10.0);
        double q = e_sat((0.5 + 0.5 * nq - 0.15) / 0.7);
        double u = 0.1 + 3.4 * q * q * q;
        double R = sK[k] > 0 ? sRK[k] / sK[k] : 0.0;
        double w = e_sat(1.5 - R / (3.0 * sd + 15.0));           /* structure matters when starved */
        double Reff = R * (1.0 + (u - 1.0) * w);
        b->dens[k] = sK[k] > 0 ? (float)((1 - prod[k]) * b->sumTK[k] / sK[k] * (1.0 + (0.85 + 0.3 * q - 1.0) * w)) : 0.0f;
        b->reach[k] = (float)(Reff * press);
        /* starved short tips ride above even the crests: white lines through the hills */
        b->level[k] = (float)(htop0 + w * sd * 0.9 * (1.0 - u / 1.2) - b->reach[k]);
        b->fall[k] = (float)(500.0 * acc0 * (0.5 + q) / (vfl * vfl));
        b->film[k] = (float)(1.0 + 0.1 * R);
    }

    /* geometry in pixels */
    double cx = cu->x / px, cy = cu->y / px, Lp = Lc / px;
    cx -= b->by * sweep / px;
    cy += b->bx * sweep / px;
    double Tx = cx + b->bx * 0.62 * Lp, Ty = cy + b->by * 0.62 * Lp;   /* the tip */
    double Fx = Tx - b->bx * Lp, Fy = Ty - b->by * Lp;                 /* the front */
    double hm = hwmax / px + 2;
    int x0 = (int)floor(fmin(Tx, Fx) - hm), x1 = (int)ceil(fmax(Tx, Fx) + hm);
    int y0 = (int)floor(fmin(Ty, Fy) - hm), y1 = (int)ceil(fmax(Ty, Fy) + hm);
    iw_fp_begin(fp, x0, y0, x1 - x0 + 1, y1 - y0 + 1);
    double mx = adist > 1e-9 ? amx / adist : -b->bx, my = adist > 1e-9 ? amy / adist : -b->by;
    double dwell = 6.0 * b->habs * adt / Tmax;
    double soft = 0.1 * sd + 0.6, hfloor = b->tooth.m - 3.5 * sd, zrange = 5.0 * sd + 10.0;
    double valley = 1.0 + 0.6 * sd / Tmax;             /* rough paper: the film also fills the valleys */
    e_hcache hc = {.s = s, .tx = -999}, hc1 = {.s = s, .tx = -999};
    double chwp[NPROF];
    for (int k = 0; k < NPROF; ++k) chwp[k] = b->chw[k] / px;
    double covsum = 0;
    double pick = 0.08 + 0.35 * (1 - xavg);
    double Rl = hwmax / px + 2.0, ihwm = 1.0 / fmax(hwmax / px, 0.5);
    for (int j = 0; j < fp->h; ++j) {
        double qy = y0 + j + 0.5 - Ty;
        /* x-interval where -1 <= sp <= Lp+1 and |l| <= Rl (the oriented box) */
        double xa = -1e30, xb = 1e30;
        if (fabs(b->bx) > 1e-9) {          /* sp = -(qx bx + qy by) */
            double u1 = (-(-1.0) - qy * b->by) / b->bx, u2 = (-(Lp + 1.0) - qy * b->by) / b->bx;
            xa = fmax(xa, fmin(u1, u2)); xb = fmin(xb, fmax(u1, u2));
        } else if (-(qy * b->by) < -1 || -(qy * b->by) > Lp + 1) continue;
        if (fabs(b->by) > 1e-9) {          /* l = -qx by + qy bx */
            double u1 = (qy * b->bx - Rl) / b->by, u2 = (qy * b->bx + Rl) / b->by;
            xa = fmax(xa, fmin(u1, u2)); xb = fmin(xb, fmax(u1, u2));
        } else if (fabs(qy * b->bx) > Rl) continue;
        int i0 = (int)floor(xa + Tx - x0 - 0.5) - 1, i1 = (int)ceil(xb + Tx - x0 - 0.5) + 1;
        if (i0 < 0) i0 = 0; if (i1 > fp->w - 1) i1 = fp->w - 1;
        for (int i = i0; i <= i1; ++i) {
            double qx = x0 + i + 0.5 - Tx;
            double sp = -(qx * b->bx + qy * b->by);
            if (sp < -1 || sp > Lp + 1) continue;
            double kf = iw_clamp(sp / (Lp + 1e-9), 0, 1) * (NPROF - 1);
            int ki = (int)kf; if (ki > NPROF - 2) ki = NPROF - 2;
            double hw = chwp[ki] + (chwp[ki + 1] - chwp[ki]) * (kf - ki);
            double l = qx * (-b->by) + qy * b->bx;
            double edge = hw - fabs(l);
            if (edge < -2.6) continue;
            if (edge < 2.6) {                    /* hair tips catch the paper peaks at the edge */
                double z = (e_height(&hc, x0 + i, y0 + j) - b->tooth.m) / sd;
                edge += iw_clamp(0.9 * z, -1.6, 1.6);
            }
            double cl = e_sat(edge / 1.6 + 0.5);
            if (cl <= 0) continue;
            double cov = cl * e_sat(sp + 0.5) * e_sat(Lp - sp + 0.5);
            if (cov <= 0) continue;
            double covp = b->pv_ok ? br_cov(x0 + i + 0.5 - b->pvTx, y0 + j + 0.5 - b->pvTy, b->pvbx, b->pvby, b->pvLp, b->pvchw) : 0;
            double nw = cov > covp ? cov - covp : 0;  /* newly swept */
            int bi = (int)((l * ihwm + RSPAN) / bw);   /* tracks at fixed offsets across the stroke */
            if (bi < 0) bi = 0; if (bi >= NBIN) bi = NBIN - 1;
            int k = j * fp->w + i;
            fp->pressure[k] = (float)cov; covsum += cov;
            if (nw > 0) { fp->pickup[k] = (float)(nw * pick); fp->drag[k] = (float)(nw * 0.2); }
            /* A moving hair shears the liquid under the belly too. The
             * exponential weights the contact by distance, not stamp count. */
            if (s->brush_carry > 0)
                fp->drag[k] += (float)(cov*b->carry*(1.0-exp(-adist/0.55))*0.82);
            double d = b->dens[bi], gain = nw + cov * dwell;
            if (d <= 0 || gain < 1e-4) continue;
            double thr = b->level[bi], tf = 1.0;
            if (thr > hfloor) {                        /* starved: the tooth decides where each tip lands */
                int gx = x0 + i, gy = y0 + j;
                double h0 = e_height(&hc, gx, gy), z = thr, kfall = b->fall[bi];
                for (int t = 0; t < NTAP; ++t) {      /* tip height after flying from upstream peaks */
                    double dd = TAPS[t], pen = kfall * dd * dd;
                    if (pen > zrange) break;
                    double hu = e_height(&hc1, (int)floor(gx + 0.5 - mx * dd / px), (int)floor(gy + 0.5 - my * dd / px)) - pen;
                    if (hu > z) z = hu;
                }
                tf = e_smooth((h0 + b->film[bi] - z) / soft + 0.5);
            }
            double f = tf * d * gain * valley;
            if (f <= 0) continue;
            fp->flow[k] = (float)f; b->binvol[bi] += f;
        }
    }
    b->pv_ok = 1; b->pvTx = Tx; b->pvTy = Ty; b->pvbx = b->bx; b->pvby = b->by; b->pvLp = Lp;
    memcpy(b->pvchw, chwp, sizeof chwp);
    double area = covsum * px * px;
    if (area > 0) iw_fp_scale(fp, 1, F / area);
    fp->sx = amx; fp->sy = amy; fp->ink_id = b->ink_id;
    /* attribute volume to clumps, enforce conservation */
    double V = 0, over = 0, k2ul = px * px * 1e-3;
    for (int k = 0; k < NBIN; ++k) V += b->binvol[k];
    V *= k2ul;
    if (V <= 0) return 1;
    for (int j = 0; j < b->ncl; ++j) {
        int k0 = (int)floor((b->rj[j] - b->kwj[j] + RSPAN) / bw), k1 = (int)ceil((b->rj[j] + b->kwj[j] + RSPAN) / bw);
        if (k0 < 0) k0 = 0; if (k1 > NBIN - 1) k1 = NBIN - 1;
        double dsum = 0;
        for (int k = k0; k <= k1; ++k) {
            if (b->binvol[k] <= 0 || b->sumTK[k] <= 0) continue;
            double K = br_kernel((-RSPAN + (k + 0.5) * bw - b->rj[j]) / b->kwj[j]);
            dsum += b->binvol[k] * K * b->Tj[j] / b->sumTK[k];
        }
        dsum *= k2ul;
        double take = fmin(dsum, b->load[j]);
        over += dsum - take; b->load[j] -= take;
    }
    if (over > 0) iw_fp_scale(fp, 0, fmax(0.0, (V - over) / V));
    return 1;
}

static void br_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) {
    (void)s; (void)fp;
    brush_t *b = st;
    if (picked <= 0) return;                  /* picked-up ink soaks into the hairs */
    for (int j = 0; j < b->ncl; ++j) b->load[j] += picked / b->ncl;
}
static void br_pen_up(void *st, iw_sim *s, const iw_sample *s1) {
    (void)s; (void)s1;
    brush_t *b = st;
    b->acc_dt = b->acc_dist = b->acc_mx = b->acc_my = 0; b->pv_ok = 0;
}
static void br_idle(void *st, iw_sim *s, double dt) {
    (void)s;
    brush_t *b = st;
    br_feed(b, dt);
    double ev = 0.002 * b->L * b->D * dt / b->ncl;      /* uL lost per clump to the air */
    for (int j = 0; j < b->ncl; ++j) b->load[j] = fmax(0.0, b->load[j] - ev);
    b->splay *= exp(-dt * (0.3 + 6.0 * b->hspring * b->spring));
    b->p_eff = 0;
}
static int br_query(void *st, const char *key, double *out) {
    brush_t *b = st;
    double tot = b->belly_ul, cl = 0;
    for (int j = 0; j < b->ncl; ++j) { tot += b->load[j]; cl += b->capj[j]; }
    if (!strcmp(key, "reservoir")) { *out = tot; return 1; }
    if (!strcmp(key, "saturation")) { *out = tot / b->cap; return 1; }
    if (!strcmp(key, "splay")) { *out = b->splay; return 1; }
    if (!strcmp(key, "wear")) { *out = 0; return 1; }
    if (!strcmp(key, "belly")) { *out = b->belly_ul; return 1; }
    if (!strcmp(key, "clumps")) { *out = b->ncl; return 1; }
    if (!strcmp(key, "F_full")) { *out = b->F_full; return 1; }
    if (!strcmp(key, "tip_load")) { double t = 0; for (int j = 0; j < b->ncl; ++j) t += b->load[j]; *out = t / cl; return 1; }
    return 0;
}

/* RFC-E1 rag wipe: the rag strokes the head toward the tip, so the tip clumps
 * give up their ink first and the belly only partly: wipe 0.9 leaves a dry brush. */
static void br_wipe(void *st, iw_sim *s, double a) {
    (void)s;
    brush_t *b = st;
    if (b->ink_id < 0) return;
    for (int j = 0; j < b->ncl; ++j) b->load[j] *= 1.0 - a;
    b->belly_ul *= 1.0 - 0.7 * a;
}
const iw_tool_vt iw_vt_brush = { "brush", br_create, br_destroy, br_load, br_pen_down,
                                 br_footprint, br_after, br_pen_up, br_idle, br_query, br_wipe };
