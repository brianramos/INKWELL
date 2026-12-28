/* iw_fluid.c -- wet layer physics. OWNER: Team C (ink & fluids).
 *
 * State per pixel (ARCHITECTURE.md 5.2):
 *   FILM h (um) free surface liquid, total volume incl. dissolved/suspended solids
 *   AUX0 Sd (um) solids carried in the film (binder + pigment volume)
 *   FILM_PIG / FILM_DYE (OD) colorant in the film
 *   ABS A (um) liquid inside the sheet; ABS_PIG / ABS_DYE mobile colorant in it
 *   DEP_PIG (OD) colorant settled on the surface; STAIN (OD) colorant fixed in fibers
 *   BINDER (um) dry solids layer; TDEP (s) last wet event (deposit or dry-out)
 *   AUX1 per-pixel capillary conductivity of the pore network (cached, ~1 mean)
 *
 * Physics per substep, on ACTIVE tiles only, two-phase (gather/compute into
 * scratch, then write back) so neighbouring tiles see a consistent old state
 * and face fluxes are bitwise antisymmetric (exact volume conservation):
 *   1. thin-film levelling   dh/dt = div( gamma h^3/(3 mu(phi) l^2) grad(h+H) )
 *      upwind mobility, contact-line pinning on sized paper (h_pin ~ gamma*sizing),
 *      Krieger-Dougherty viscosity rise as solids concentrate (gelling)
 *   2. capillary wicking in the sheet (Richards-like): flux ~ K(x) G(dir) kr(s) ds,
 *      K = lognormal pore network streaked along fibers (ORIENT, FIBER),
 *      G = 1 + a cos 2(phi - theta) (the K tensor), entry thresholds -> fingering
 *   3. colorant advection with both flows; deep-bed filtration of pigment by pore
 *      size (particle_size vs pore radius), dye adsorption (chromatography)
 *   4. Lucas-Washburn uptake A' = sqrt(A^2 + S^2 dt), S from ABSORB, sizing (gamma-
 *      dependent: alcohol ignores sizing), viscosity; capped by CAPACITY
 *   5. evaporation, enhanced at the contact line (5x5 wet fraction) -> outward
 *      replenishing flow -> coffee-ring edge darkening; slower from the pores
 *   6. pigment settling (fast in thin films), dry-out at phi_dry -> deposit + binder
 * Tack/cure, pickup, smear, re-wetting and blotting act in iw_fluid_apply/blot.
 * Slow processes (cure, iron-gall ageing, pore drying) are analytic in time, so
 * tiles deactivate as soon as nothing flows.                                  */
#include "iw_internal.h"
#ifdef _OPENMP
#include <omp.h>
#endif

/* ---- ink private constants in iw_ink.extra[] (same indices in iw_optics.c) */
enum { X_E = 0, X_EABS, X_MOB, X_HPIN, X_SFAC, X_SSENS, X_SOLID, X_DP, X_KSET, X_KADS,
       X_TCURE, X_GLOSS, X_DARK, X_PIG, X_DYE, X_WICK };

_Static_assert((int)X_TCURE == (int)IW_X_CURE, "cure index mismatch");
static const double CURE_T[7]  = {1.0, 4.0, 25.0, 8.0, 400.0, 60.0, 12.0};
static const double GLOSS_B[7] = {0.15, 0.9, 0.5, 0.8, 0.65, 0.75, 0.3};

void iw_ink_parse(iw_ink *k, const iw_kv *kv, int n) {
    k->viscosity = iw_kv_get(kv, n, "viscosity", 10);
    k->surface_tension = iw_kv_get(kv, n, "surface_tension", 45);
    k->density = iw_kv_get(kv, n, "density", 1.05);
    k->pigment_load = iw_kv_get(kv, n, "pigment_load", 0.08);
    k->particle_um = iw_kv_get(kv, n, "particle_size", 0.0002) * 1000.0;   /* mm -> um */
    k->dye_fraction = iw_kv_get(kv, n, "dye_fraction", 0.0);
    k->binder_load = iw_kv_get(kv, n, "binder_load", 0.04);
    k->binder_type = iw_kv_get(kv, n, "binder", 1);
    k->drying_rate = iw_kv_get(kv, n, "drying_rate", 0.6);
    k->tack = iw_kv_get(kv, n, "tack", 0.4);
    k->optical_density = iw_kv_get(kv, n, "optical_density", 2.2);
    k->od_per_um = iw_kv_get(kv, n, "od_per_um", 0.45);
    k->tint[0] = iw_kv_get(kv, n, "tint_r", 1); k->tint[1] = iw_kv_get(kv, n, "tint_g", 1);
    k->tint[2] = iw_kv_get(kv, n, "tint_b", 1);
    k->age_tau = iw_kv_get(kv, n, "age_tau", 0);
    k->age_tint[0] = iw_kv_get(kv, n, "age_tint_r", k->tint[0]);
    k->age_tint[1] = iw_kv_get(kv, n, "age_tint_g", k->tint[1]);
    k->age_tint[2] = iw_kv_get(kv, n, "age_tint_b", k->tint[2]);
    k->waterfast = iw_kv_get(kv, n, "waterfast", 0.9);
    k->shear_index = iw_kv_get(kv, n, "shear_index", 1.0);
    double vol = iw_kv_get(kv, n, "volatility", 0.5);
    int b = (int)iw_clamp(k->binder_type, 0, 6);
    double mu = fmax(0.3, k->viscosity), g = k->surface_tension;
    double *X = k->extra;
    X[X_E] = k->drying_rate;
    X[X_EABS] = k->drying_rate * (0.2 + 0.45 * vol);
    X[X_MOB] = 14.8 * g / mu;                         /* um^2/s per um^3 of film */
    X[X_HPIN] = 0.85 * g / 50.0 * iw_kv_get(kv, n, "pinning", 1.0);  /* tan(advancing angle) */
    X[X_SFAC] = iw_clamp(sqrt((g / 50.0) * (5.0 / mu)), 0.004, 3.0);
    X[X_SSENS] = iw_clamp((g - 22.0) / 23.0, 0.0, 1.0);
    X[X_SOLID] = iw_clamp(k->binder_load + k->pigment_load, 0.0, 0.55);
    X[X_DP] = fmax(0.005, k->particle_um);
    /* Stokes sedimentation is negligible for sub-micron pigment: deposition happens
     * when the film thins to particle scale (contact line, dry-out); see deposit_rate */
    X[X_KSET] = 0.003 * iw_clamp((k->particle_um / 0.2) * (k->particle_um / 0.2), 0.05, 400.0);
    X[X_KADS] = iw_kv_get(kv, n, "dye_affinity", 1.0);
    double ct = iw_kv_get(kv, n, "cure_time", -1);
    X[X_TCURE] = ct > 0 ? ct : CURE_T[b];
    double gl = iw_kv_get(kv, n, "gloss", -1);
    X[X_GLOSS] = gl >= 0 ? gl : GLOSS_B[b];
    X[X_DARK] = iw_kv_get(kv, n, "age_darken", 0.0);
    X[X_PIG] = k->od_per_um * (1.0 - k->dye_fraction);
    X[X_DYE] = k->od_per_um * k->dye_fraction;
    X[X_WICK] = iw_kv_get(kv, n, "wicking", 1.0);
}

/* ------------------------------------------------------------ private state */
#define HB 2
#define TW (IW_TILE + 2 * HB)
#define TN (TW * TW)
#define EPS_H 1e-4f
#define SR 0.12f                 /* residual (immobile) saturation           */
#define LF_CAP 0.15f             /* film levelling: per axis face (diagonals half) */
#define LW_CAP 0.15f             /* wicking (8-neighbour, weights sum 6) explicit limit */
#define MAXTH 8

enum { H_H, H_P, H_DY, H_SD, H_A, H_AP, H_AD, H_IK, H_K, H_HP, H_CP, H_OC, H_OS, H_SZ, H_AB,
       P_ETA, P_LF, P_HPIN, P_SAT, P_KR, P_THR, P_WL, P_CAPF, P_NEAR, NHALO };
enum { O_H, O_P, O_DY, O_SD, O_A, O_AP, O_AD, O_DP, O_ST, O_B, O_TD, O_IK, NOUT };

typedef struct {
    double evap, solid, lift;
    float  lam_f, lam_w, maxflux, maxfilm, maxabs, maxfj;
    int    npud, nadv, nadva;
    int    x0, y0, x1, y1, empty;
} tstat_t;

/* Scheduling (multi-rate, conservative):
 *   HOT tiles (ink landed < HOT_HOLD s ago, or fast fronts) step every HOT_DT;
 *   all other active tiles step together every COLD_DT. A face between two tiles
 *   is open only if both step in the same call from the same t_last, so every
 *   cross-tile flux is computed identically on both sides (exact conservation);
 *   otherwise it is closed for that step.                                     */
#define HOT_DT   0.04             /* fine cadence while ink lands            */
#define FAST_DT  0.02             /* ... while a wicking front is moving     */
#define COLD_DT  0.25             /* everything else that is still wet       */
#define HOT_HOLD 0.12
#define THIN_H   2.0f             /* quiet films thinner than this finish analytically */
#define LAZY_DT  1.0              /* thin films integrate locally at least this often */
#define THICK_H  6.0f
#define PUDDLE_H 20.0f            /* films this thick ...                                    */
#define PUDDLE_N 400              /* ... over this many interior (5x5-wet) pixels make a puddle: it flows until dry */
#define NSUB_MAX 8
#define PAR_MIN  8                /* fewer tiles than this: one thread (barriers cost more under load) */
#define KLAT     120.0            /* in-plane / through-plane capillary conductance (fibrous sheets) */             /* thinner quiet films dry with local steps (no flow) */

typedef struct {
    int ntx, nty;
    uint8_t *init;
    double *hot_until;
    uint32_t *stamp;
    double *tl0;
    iw_tile **act; int act_cap;
    iw_tile **run; int run_cap;
    uint8_t *open, *local, *puddle, *nsubt;
    float *lam_rate, *lamf_rate;
    int *bits; int bits_cap;
    uint32_t *link, *linkhot;
    int fast;
    float *out; size_t out_cap;
    tstat_t *ts; int ts_cap;
    float *halo[MAXTH];
    float *mv; int mv_cap;
    uint32_t call;
    int nsub, quality;
    long cold_count;
    double t_hot_next, t_cold_next;
    double evap, solid, blot, deposited, picked, lifted;   /* um * px     */
    long nreal, tile_steps, hot_steps, lazy_int, ext_rate, extra_sub, cold_full;
    double wall;
    iw_ink dflt;
} fluid_t;

static void fluid_free(void *p) {
    fluid_t *F = p; if (!F) return;
    free(F->bits); free(F->link); free(F->linkhot); free(F->local); free(F->puddle); free(F->nsubt); free(F->lam_rate); free(F->lamf_rate); free(F->init); free(F->hot_until); free(F->stamp); free(F->tl0); free(F->open);
    free(F->act); free(F->run); free(F->out); free(F->ts); free(F->mv);
    for (int i = 0; i < MAXTH; ++i) free(F->halo[i]);
    free(F);
}

static fluid_t *fluid_get(iw_sim *s) {
    fluid_t *F = s->fluid_priv;
    if (F) return F;
    F = calloc(1, sizeof *F);
    size_t nt = (size_t)s->ntx * s->nty;
    F->ntx = s->ntx; F->nty = s->nty;
    F->init = calloc(nt, 1);
    F->hot_until = calloc(nt, sizeof(double));
    F->stamp = calloc(nt, sizeof(uint32_t));
    F->tl0 = calloc(nt, sizeof(double));
    F->local = calloc(nt, 1);
    F->puddle = calloc(nt, 1);
    F->lam_rate = calloc(nt, sizeof(float));
    F->lamf_rate = calloc(nt, sizeof(float));
    F->nsubt = calloc(nt, 1);
    F->link = calloc(nt, sizeof(uint32_t));
    F->linkhot = calloc(nt, sizeof(uint32_t));
    F->nsub = 1;
    const char *q = getenv("INKWELL_QUALITY");
    F->quality = (q && (!strcmp(q, "draft") || !strcmp(q, "0"))) ? 0 : 1;
    iw_ink_parse(&F->dflt, NULL, 0);
    F->dflt.id = -1;
    s->fluid_priv = F; s->fluid_free = fluid_free;
    return F;
}

/* Quality (see RFC-C2): 0 = draft (deposit + absorption, resolved at once; no
 * fluid steps), 1 = final (full wet physics). Default 1, or $INKWELL_QUALITY. */
void iw_fluid_set_quality(iw_sim *s, int q) { fluid_get(s)->quality = q <= 0 ? 0 : 1; }
int  iw_fluid_get_quality(iw_sim *s) { return fluid_get(s)->quality; }

/* timing: out[8] = {seconds in iw_fluid_step, real calls, tile-steps, quality,
 *                    hot tile-steps, lazy integrations, hot extensions by fast fronts, 0} */
void iw_fluid_timing(iw_sim *s, double *out) {
    fluid_t *F = fluid_get(s);
    out[0] = F->wall; out[1] = (double)F->nreal; out[2] = (double)F->tile_steps; out[3] = F->quality;
    out[4] = (double)F->hot_steps; out[5] = (double)F->lazy_int; out[6] = (double)F->ext_rate; out[7] = (double)F->extra_sub;
}

static inline const iw_ink *ink_or(const iw_sim *s, const fluid_t *F, int id) {
    return (id >= 0 && id < s->ninks) ? &s->inks[id] : &F->dflt;
}

/* Debug/accounting hook (not in inkwell.h; see RFC log): out[0..5] = deposited,
 * evaporated (incl. solids left as dry layer), blotted, picked, lifted (um*px), nsub. */
void iw_fluid_stats(iw_sim *s, double *out) {
    fluid_t *F = fluid_get(s);
    out[0] = F->deposited; out[1] = F->evap + F->solid; out[2] = F->blot;
    out[3] = F->picked; out[4] = F->lifted; out[5] = F->nsub; out[6] = F->quality; out[7] = (double)F->tile_steps;
}

/* ---- per-pixel capillary heterogeneity (K = pore-network conductivity, ~1) */
/* residual saturation: fiber channels (high K) conduct at low saturation,
 * sizing (hydrophobic) raises the saturation needed before liquid moves on.  */
static inline float sr_px(float K, float sz) {
    float f = 1.5f - 0.5f * K; f = f < 0.25f ? 0.25f : (f > 1.5f ? 1.5f : f);
    return SR * f * (0.4f + 0.6f * sz);
}
/* pore entry: a dry pixel is invaded only past this upstream saturation    */
static inline float thr_px(float K, float sz) {
    float f = 1.4f - K; f = f < 0.f ? 0.f : (f > 1.2f ? 1.2f : f);
    return sr_px(K, sz) + 0.12f * f / 1.2f;
}
/* pigment deposition from the film (1/s): negligible bulk sedimentation, fast
 * once the liquid thins toward particle scale (contact line, last stage).  */
static inline double deposit_rate(const double *X, double hliq) {
    double z = hliq / 1.5; if (z < 0) z = 0;
    return X[X_KSET] + 2.0 / (1.0 + z * z * z);
}

/* ------------------------------------------------------ pore-network field */
/* Capillary conductivity multiplier of the pore network (AUX1): lognormal,
 * streaked along the local fiber direction (orientation tensor), modulated by
 * FIBER density. Pure function of global position + paper -> seamless.      */
static void tile_init_k(iw_sim *s, iw_tile *t) {
    float *K = IW_WF(t, IW_W_AUX1);
    const float *Oc = IW_PF(t, IW_P_ORIENT_C), *Os = IW_PF(t, IW_P_ORIENT_S);
    const float *Fb = IW_PF(t, IW_P_FIBER);
    uint64_t seed = iw_hash64(iw_sim_seed(s) ^ 0xC0FFEE11ULL);
    double px = s->px_mm;
    for (int j = 0; j < IW_TILE; ++j)
        for (int i = 0; i < IW_TILE; ++i) {
            int li = j * IW_TILE + i;
            double x = (t->tx * IW_TILE + i + 0.5) * px, y = (t->ty * IW_TILE + j + 0.5) * px;
            double th = 0.5 * atan2(Os[li], Oc[li]);
            double acc = 0, ws = 0;
            for (int b = 0; b < 4; ++b) {
                double ph = b * (M_PI / 4);
                double c = cos(2 * (th - ph));
                double w = c > 0 ? c * c * c * c : 0;
                if (w < 1e-3) continue;
                double cu = cos(ph), su = sin(ph);
                double u = x * cu + y * su, v = -x * su + y * cu;
                double nz = 0.7 * iw_value_noise2(seed + b, u / 0.6, v / 0.07)
                          + 0.3 * iw_value_noise2(seed + 11 + b, u / 0.2, v / 0.045);
                acc += w * nz; ws += w;
            }
            double streak = ws > 0 ? acc / ws : 0;
            double iso = iw_value_noise2(seed + 99, x / 0.09, y / 0.09);
            double fib = Fb[li] > 0.05f ? Fb[li] : 0.05;
            double k = exp(2.0 * (0.7 * streak + 0.3 * iso)) * pow(fib, 1.5) / 1.2;
            K[li] = (float)iw_clamp(k, 0.05, 8.0);
        }
}

static void ensure_init(iw_sim *s, fluid_t *F, iw_tile *t) {
    size_t ti = (size_t)t->ty * s->ntx + t->tx;
    if (!F->init[ti]) { tile_init_k(s, t); F->init[ti] = 1; }
}

/* sqrt(A) decreases linearly when dA/dt = -E sqrt(A/C) (pore drying)     */
static inline double pore_dry(double A, double C, double E, double el) {
    if (A <= 0 || el <= 0) return A;
    double r = sqrt(A) - E * el / (2.0 * sqrt(C > 1 ? C : 1));
    return r > 0 ? r * r : 0;
}

/* Time for a film's remaining liquid `liq` to vanish by Lucas-Washburn uptake
 * into a sheet already holding `a` (um) plus evaporation E (um/s):
 *   (sqrt(a^2 + S^2 tau) - a) + E tau = liq,  a quadratic in u = sqrt(a^2 + S^2 tau). */
static double dry_time(double a, double S, double E, double liq) {
    if (liq <= 0) return 0;
    if (E < 1e-9) E = 1e-9;
    if (S < 1e-6) return liq / E;
    double k = E / (S * S);
    double c = a + k * a * a + liq;
    double u = (-1.0 + sqrt(1.0 + 4.0 * k * c)) / (2.0 * k);
    double tau = (u * u - a * a) / (S * S);
    return tau > 0 ? tau : 0;
}

/* Local (lazy) integration of one tile from t->t_last to `now`: no lateral flow,
 * only per-pixel processes, integrated in closed form over any interval:
 * Lucas-Washburn uptake vs evaporation (E x^2 + S x = liq gives the dry-out time
 * x^2 when the film runs out inside the interval), pigment settling, dye
 * adsorption, pigment capture and pore drying. Touches only tile t, so it is
 * safe inside the parallel render (stats go through atomics).               */
static double pore_radius_d(float pa, float ab, float sz);
void iw__fluid_integrate_local(iw_sim *s, iw_tile *t, double now) {
    fluid_t *F = s->fluid_priv;
    if (!F || !(t->flags & IW_TF_WET)) return;
    double el = now - t->t_last;
    if (el <= 0) return;
    float *Hf = IW_WF(t, IW_W_FILM), *Fp = IW_WF(t, IW_W_FILM_PIG), *Fd = IW_WF(t, IW_W_FILM_DYE);
    float *Sd = IW_WF(t, IW_W_AUX0), *A = IW_WF(t, IW_W_ABS), *Ap = IW_WF(t, IW_W_ABS_PIG);
    float *Ad = IW_WF(t, IW_W_ABS_DYE), *Dp = IW_WF(t, IW_W_DEP_PIG), *St = IW_WF(t, IW_W_STAIN);
    float *B = IW_WF(t, IW_W_BINDER), *Td = IW_WF(t, IW_W_TDEP), *Ik = IW_WF(t, IW_W_INK);
    const float *Ab = IW_PF(t, IW_P_ABSORB), *Sz = IW_PF(t, IW_P_SIZING), *Cp = IW_PF(t, IW_P_CAPACITY);
    const float *paux = IW_PF(t, IW_P_AUX0);
    double ev = 0, so = 0;
    float maxh = 0;
    uint8_t wetm[IW_TILE_PX];                       /* snapshot: order-independent edges */
    for (int i = 0; i < IW_TILE_PX; ++i) wetm[i] = Hf[i] > 1e-3f;
    for (int i = 0; i < IW_TILE_PX; ++i) {
        if (Hf[i] <= 0 && A[i] <= 0 && Ap[i] <= 0 && Ad[i] <= 0) continue;
        const double *X = ink_or(s, F, (int)Ik[i])->extra;
        double C = Cp[i] > 1 ? Cp[i] : 1;
        double h = Hf[i], a = A[i], tleft = el;
        if (h > EPS_H) {
            double liq = h - Sd[i];
            double S = Ab[i] * X[X_SFAC] * (1.0 - 0.97 * Sz[i] * X[X_SSENS]);
            /* same contact-line evaporation enhancement as the stepped path (5x5 wet
             * fraction, here within the tile), so both paths dry a line alike    */
            int ix = i & (IW_TILE - 1), iy = i >> IW_TILE_SHIFT, nv = 0, nwt = 0;
            for (int b2 = -2; b2 <= 2; ++b2) {
                int yy = iy + b2; if (yy < 0 || yy >= IW_TILE) continue;
                for (int a2 = -2; a2 <= 2; ++a2) {
                    int xx = ix + a2; if (xx < 0 || xx >= IW_TILE) continue;
                    ++nv; nwt += wetm[yy * IW_TILE + xx];
                }
            }
            double edge = iw_clamp((nv - nwt) / (0.4 * nv), 0, 1);
            double E = X[X_E] * (1.0 + 2.5 * edge); if (E < 1e-6) E = 1e-6;
            double rp = pore_radius_d(paux[i], Ab[i], Sz[i]), pass = exp(-15.0 * X[X_DP] / (2.0 * rp));
            double tdry = dry_time(a, S, E, liq);
            double tau = tdry < el ? tdry : el;
            double dA = sqrt(a * a + S * S * tau) - a;
            if (dA > liq) dA = liq; if (dA > C - a) dA = C - a; if (dA < 0) dA = 0;
            double fr = h > 0 ? dA / h : 0;
            double pin = Fp[i] * fr * pass, din = Fd[i] * fr;
            Fp[i] -= (float)pin; Fd[i] -= (float)din; a += dA; Ap[i] += (float)pin; Ad[i] += (float)din;
            if (tdry <= el) {                                   /* dries inside the interval */
                ev += liq > dA ? liq - dA : 0; so += Sd[i];
                Dp[i] += Fp[i] + Fd[i]; B[i] += Sd[i];
                Hf[i] = Fp[i] = Fd[i] = Sd[i] = 0;
                Td[i] = (float)(t->t_last + tdry);
                tleft = el - tdry;
                h = 0;
            } else {
                double e = E * el; if (e > liq - dA) e = liq - dA; if (e < 0) e = 0;
                ev += e;
                h -= dA + e;
                double kd = deposit_rate(X, h - Sd[i]) * el;
                double d = Fp[i] * kd / (1.0 + kd); Fp[i] -= (float)d; Dp[i] += (float)d;
                Hf[i] = (float)h;
                tleft = 0;
                if (h > maxh) maxh = (float)h;
            }
        }
        if (Ad[i] > 0) { double d = Ad[i] * (1.0 - exp(-X[X_KADS] * el)); Ad[i] -= (float)d; St[i] += (float)d; }
        if (Ap[i] > 0) { double d = Ap[i] * (1.0 - exp(-0.25 * el)); Ap[i] -= (float)d; St[i] += (float)d; }
        if (a > 0 && tleft > 0 && h <= EPS_H) {
            double a2 = pore_dry(a, C, X[X_EABS], tleft);
            ev += a - a2; a = a2;
            if (a < 1e-3) { ev += a; a = 0; St[i] += Ap[i] + Ad[i]; Ap[i] = Ad[i] = 0; }
        }
        A[i] = (float)a;
    }
    #pragma omp atomic
    F->evap += ev;
    #pragma omp atomic
    F->solid += so;
    t->t_last = now;
    t->max_film = maxh;
    t->flags |= IW_TF_DIRTY;
}

/* any flow worth simulating here? thick film, or liquid that will (or does)
 * fill the pores past the residual saturation, so wicking and feathering run */
static int needs_flow(iw_sim *s, fluid_t *F, iw_tile *t) {
    const float *Hf = IW_WF(t, IW_W_FILM), *Sd = IW_WF(t, IW_W_AUX0), *A = IW_WF(t, IW_W_ABS);
    const float *Ik = IW_WF(t, IW_W_INK), *K = IW_WF(t, IW_W_AUX1);
    const float *Ab = IW_PF(t, IW_P_ABSORB), *Sz = IW_PF(t, IW_P_SIZING), *Cp = IW_PF(t, IW_P_CAPACITY);
    size_t ti = (size_t)t->ty * s->ntx + t->tx;
    int puddle = F->puddle[ti];
    for (int i = 0; i < IW_TILE_PX; ++i) {
        double C = Cp[i] > 1 ? Cp[i] : 1;
        double srk = sr_px(K[i] > 0 ? K[i] : 1.f, Sz[i]);
        if (A[i] > srk * C) return 1;
        if (Hf[i] <= EPS_H) continue;
        if (puddle || Hf[i] >= THICK_H) return 1;
        const double *X = ink_or(s, F, (int)Ik[i])->extra;
        double liq = Hf[i] - Sd[i];
        double S = Ab[i] * X[X_SFAC] * (1.0 - 0.97 * Sz[i] * X[X_SSENS]);
        double E = X[X_E] > 1e-6 ? X[X_E] : 1e-6;
        double tdr = dry_time(A[i], S, E, liq);
        double up = sqrt((double)A[i] * A[i] + S * S * tdr) - A[i];
        double apred = A[i] + (up < liq ? up : liq);
        if (apred > srk * C) return 1;
    }
    return 0;
}

/* bring a tile's state up to `now` and make it steppable */
static void wake_tile_to(iw_sim *s, fluid_t *F, iw_tile *t, double now) {
    ensure_init(s, F, t);
    size_t ti = (size_t)t->ty * s->ntx + t->tx;
    if (!(t->flags & IW_TF_ACTIVE) || F->local[ti]) iw__fluid_integrate_local(s, t, now);
    if (t->t_last < now && !(t->flags & IW_TF_ACTIVE)) t->t_last = now;
    F->local[ti] = 0;
    iw_sim_mark_active(s, t);
}
static void wake_tile(iw_sim *s, fluid_t *F, iw_tile *t) { wake_tile_to(s, F, t, s->t_fluid); }
static double pore_radius_d(float pa, float ab, float sz) {
    if (pa > 0.05f && pa < 100.f) return pa;
    double r = 0.6 + ab / 12.0 * (1.0 - 0.7 * sz);
    return r < 0.3 ? 0.3 : (r > 15.0 ? 15.0 : r);
}

/* ------------------------------------------------------------------ halos */
static void gather(iw_sim *s, iw_tile *t, int kind, int field, float fill, float *out, int r0, int r1) {
    for (int jj = r0; jj < r1; ++jj) {
        int ly = jj - HB, dty = ly < 0 ? -1 : (ly >= IW_TILE ? 1 : 0);
        ly -= dty * IW_TILE;
        float *row = out + jj * TW;
        for (int dtx = -1; dtx <= 1; ++dtx) {
            int x0 = dtx < 0 ? 0 : (dtx == 0 ? HB : HB + IW_TILE);
            int nx = dtx == 0 ? IW_TILE : HB;
            int lx0 = dtx < 0 ? IW_TILE - HB : 0;
            iw_tile *nb = iw_sim_tile(s, t->tx + dtx, t->ty + dty);
            const float *src = NULL;
            if (nb) {
                if (kind == 0 && (nb->flags & IW_TF_PAPER)) src = IW_PF(nb, field);
                if (kind == 1 && (nb->flags & IW_TF_WET)) src = IW_WF(nb, field);
            }
            if (src) memcpy(row + x0, src + ly * IW_TILE + lx0, (size_t)nx * sizeof(float));
            else for (int i = 0; i < nx; ++i) row[x0 + i] = fill;
        }
    }
}

/* ------------------------------------------------------------ face fluxes */
typedef struct { float J, P, Dy, Sd; } ff_t;

/* film flux a->b (a before b in global raster order): upwind mobility, pinning */
static inline ff_t film_face(float *const *W, int a, int b, float wd) {
    ff_t r = {0, 0, 0, 0};
    const float *h = W[H_H], *eta = W[P_ETA], *lf = W[P_LF], *hp = W[P_HPIN];
    float d = eta[a] - eta[b];
    int u = d >= 0 ? a : b, w = d >= 0 ? b : a;
    float hu = h[u];
    if (hu <= EPS_H || d == 0) return r;
    if (h[w] <= 1e-3f) {                                       /* advancing contact line */
        /* line tension: a dry pixel already hugged by liquid (a notch) is easy to
         * wet, a finger tip is hard: fronts stay wavy instead of fingering      */
        int nw = 0;
        for (int b2 = -1; b2 <= 1; ++b2)
            for (int a2 = -1; a2 <= 1; ++a2) nw += h[w + b2 * TW + a2] > 1e-3f;
        float lt = 1.45f - 0.15f * (float)nw;
        if (hu < hp[u] * (lt < 0.4f ? 0.4f : lt)) return r;
    }
    /* 8-neighbour stencil (diagonals at half weight): caps keep the total possible
     * outflow of a pixel <= 0.9 of its film -> stable, positive, conservative */
    float cap = LF_CAP * wd;
    float lam = lf[u] * wd; if (lam > cap) lam = cap;
    float J = lam * fabsf(d);
    if (J > cap * hu) J = cap * hu;
    float f = J / hu, sg = d >= 0 ? 1.f : -1.f;
    r.J = sg * J; r.P = sg * f * W[H_P][u]; r.Dy = sg * f * W[H_DY][u]; r.Sd = sg * f * W[H_SD][u];
    return r;
}

typedef struct { float J, Ap, Ad, cap; int up; } wf_t;
/* in-sheet capillary flux a->b; G = directional conductivity, wd = stencil weight */
static inline wf_t wick_face(float *const *W, int a, int b, float G, float wd, float *lam_out,
                             const iw_sim *s, const fluid_t *F) {
    wf_t r = {0, 0, 0, 0, -1};
    const float *A = W[H_A], *sat = W[P_SAT];
    float d = sat[a] - sat[b];
    if (d == 0) return r;
    int u = d >= 0 ? a : b, w = d >= 0 ? b : a;
    if (A[u] <= 1e-3f || W[P_KR][u] <= 0) return r;
    if (sat[w] < 0.03f && sat[u] < W[P_THR][w]) return r;     /* pore entry pressure */
    float Kf = sqrtf(W[H_K][a] * W[H_K][b]);
    float lam = 0.5f * (W[P_WL][a] + W[P_WL][b]) * Kf * G * wd * W[P_KR][u];
    if (lam > *lam_out) *lam_out = lam;
    if (lam > LW_CAP) lam = LW_CAP;
    float Cm = fminf(W[H_CP][a], W[H_CP][b]);
    float J = lam * fabsf(d) * Cm;
    if (J > 0.12f * A[u]) J = 0.12f * A[u];
    if (J <= 0) return r;
    float f = J / A[u], sg = d >= 0 ? 1.f : -1.f;
    float ap = f * W[H_AP][u];
    /* deep-bed filtration: fraction captured on arrival, set by particle/pore */
    const iw_ink *ik = ink_or(s, F, (int)W[H_IK][u]);
    float x = W[P_CAPF][w] * (float)ik->extra[X_DP];
    r.cap = ap * (x / (1.f + x));
    r.J = sg * J; r.Ap = sg * ap; r.Ad = sg * f * W[H_AD][u]; r.up = u;
    return r;
}

static inline float pore_radius(float pa, float ab, float sz) {
    if (pa > 0.05f && pa < 100.f) return pa;
    float r = 0.6f + ab / 12.f * (1.f - 0.7f * sz);
    return r < 0.3f ? 0.3f : (r > 15.f ? 15.f : r);
}

static const int OUT_FIELD[NOUT] = {IW_W_FILM, IW_W_FILM_PIG, IW_W_FILM_DYE, IW_W_AUX0, IW_W_ABS,
    IW_W_ABS_PIG, IW_W_ABS_DYE, IW_W_DEP_PIG, IW_W_STAIN, IW_W_BINDER, IW_W_TDEP, IW_W_INK};

/* ------------------------------------------------------- per-tile compute */
/* open[9]: whether faces into neighbour tile (dx,dy) carry flux this step,
 * indexed (dy+1)*3 + dx+1. dt is this tile's own interval.                  */
static void tile_compute(iw_sim *s, fluid_t *F, iw_tile *t, float *hal, float *out, tstat_t *ts,
                         double dt, double now, const uint8_t *open, int local) {
    float *W[NHALO];
    for (int f = 0; f < NHALO; ++f) W[f] = hal + (size_t)f * TN;
    memset(ts, 0, sizeof *ts);
    gather(s, t, 1, IW_W_FILM, 0, W[H_H], 0, TW);
    gather(s, t, 1, IW_W_ABS, 0, W[H_A], 0, TW);
    /* liquid bbox inside the halo, and a 3x3-dilated liquid mask (P_NEAR) */
    int bx0 = TW, by0 = TW, bx1 = -1, by1 = -1;
    uint8_t *wm = (uint8_t *)W[P_NEAR], *nm = wm + TN;        /* 2*TN bytes fit in one plane */
    for (int jj = 0; jj < TW; ++jj) {
        const float *hr = W[H_H] + jj * TW, *ar = W[H_A] + jj * TW;
        uint8_t *wr = wm + jj * TW;
        for (int ii = 0; ii < TW; ++ii) {
            int w = hr[ii] > EPS_H || ar[ii] > 1e-3f;
            wr[ii] = (uint8_t)w;
            if (w) {
                if (ii < bx0) bx0 = ii; if (ii > bx1) bx1 = ii;
                if (jj < by0) by0 = jj; if (jj > by1) by1 = jj;
            }
        }
    }
    if (bx1 >= 0) {
        for (int jj = 0; jj < TW; ++jj) {                      /* horizontal dilation */
            const uint8_t *wr = wm + jj * TW; uint8_t *nr = nm + jj * TW;
            nr[0] = wr[0] | wr[1]; nr[TW - 1] = wr[TW - 1] | wr[TW - 2];
            for (int ii = 1; ii < TW - 1; ++ii) nr[ii] = wr[ii - 1] | wr[ii] | wr[ii + 1];
        }
        for (int jj = 0; jj < TW; ++jj) {                      /* vertical dilation */
            const uint8_t *a = nm + (jj > 0 ? jj - 1 : jj) * TW, *b = nm + jj * TW;
            const uint8_t *c = nm + (jj < TW - 1 ? jj + 1 : jj) * TW;
            uint8_t *o = wm + jj * TW;
            for (int ii = 0; ii < TW; ++ii) o[ii] = a[ii] | b[ii] | c[ii];
        }
    }
    if (bx1 < 0) { ts->empty = 1; return; }
    int ci0 = bx0 - 1 < HB ? HB : bx0 - 1, ci1 = bx1 + 2 > HB + IW_TILE ? HB + IW_TILE : bx1 + 2;
    int cj0 = by0 - 1 < HB ? HB : by0 - 1, cj1 = by1 + 2 > HB + IW_TILE ? HB + IW_TILE : by1 + 2;
    if (ci0 >= ci1 || cj0 >= cj1) { ts->empty = 1; return; }
    ts->x0 = ci0 - HB; ts->x1 = ci1 - HB; ts->y0 = cj0 - HB; ts->y1 = cj1 - HB;
    int pi0 = ci0 - 2 < 0 ? 0 : ci0 - 2, pi1 = ci1 + 2 > TW ? TW : ci1 + 2;
    int pj0 = cj0 - 2 < 0 ? 0 : cj0 - 2, pj1 = cj1 + 2 > TW ? TW : cj1 + 2;
    if (local) { pj0 = cj0; pj1 = cj1; }       /* only the tile's own rows: no fluxes */
    gather(s, t, 1, IW_W_FILM_PIG, 0, W[H_P], pj0, pj1);
    gather(s, t, 1, IW_W_FILM_DYE, 0, W[H_DY], pj0, pj1);
    gather(s, t, 1, IW_W_AUX0, 0, W[H_SD], pj0, pj1);
    gather(s, t, 1, IW_W_ABS_PIG, 0, W[H_AP], pj0, pj1);
    gather(s, t, 1, IW_W_ABS_DYE, 0, W[H_AD], pj0, pj1);
    gather(s, t, 1, IW_W_INK, -1, W[H_IK], pj0, pj1);
    gather(s, t, 0, IW_P_CAPACITY, 50, W[H_CP], pj0, pj1);
    if (!local) {
        gather(s, t, 1, IW_W_AUX1, 1, W[H_K], pj0, pj1);
        gather(s, t, 0, IW_P_HEIGHT, 0, W[H_HP], pj0, pj1);
        gather(s, t, 0, IW_P_ORIENT_C, 0, W[H_OC], pj0, pj1);
        gather(s, t, 0, IW_P_ORIENT_S, 0, W[H_OS], pj0, pj1);
        gather(s, t, 0, IW_P_SIZING, 0.7f, W[H_SZ], pj0, pj1);
        gather(s, t, 0, IW_P_ABSORB, 5, W[H_AB], pj0, pj1);
    }
    const float *paux = IW_PF(t, IW_P_AUX0);
    double pxum = s->px_mm * 1000.0, dtdx2 = dt / (pxum * pxum);
    const double *X0 = F->dflt.extra;
    float lamf_max = 0;
    if (local)
        for (int jj = pj0; jj < pj1; ++jj)
            for (int ii = ci0; ii < ci1; ++ii) {
                int k = jj * TW + ii;
                if (W[H_CP][k] < 1.f) W[H_CP][k] = 1.f;
            }
    if (!local)
    for (int jj = pj0; jj < pj1; ++jj)
        for (int ii = pi0; ii < pi1; ++ii) {
            int k = jj * TW + ii;
            if (!wm[k]) continue;                              /* far from any liquid */
            float h = W[H_H][k], A = W[H_A][k];
            float C = W[H_CP][k] > 1.f ? W[H_CP][k] : 1.f;
            W[H_CP][k] = C;
            W[P_ETA][k] = h + 0.2f * W[H_HP][k];       /* fibers are wetted: capillarity keeps ridges covered */
            W[P_THR][k] = thr_px(W[H_K][k], W[H_SZ][k]);
            float rp = pore_radius(0.f, W[H_AB][k], W[H_SZ][k]);
            W[P_CAPF][k] = 24.f / (2.f * rp);
            const double *X = X0;
            int id = (int)W[H_IK][k];
            if (id >= 0 && id < s->ninks) X = s->inks[id].extra;
            /* in-plane capillary diffusivity D0 = KLAT (S/phi)^2: sizing acts through the
             * entry (Lucas-Washburn) and the residual saturation, not twice here      */
            double Se = W[H_AB][k] * X[X_SFAC] * X[X_WICK];
            W[P_WL][k] = (float)(KLAT * Se * Se * dtdx2);
            if (h > EPS_H) {
                float phi = W[H_SD][k] / h; if (phi > 0.62f) phi = 0.62f;
                float u = 1.f - phi / 0.64f, mur = 1.f / (u * sqrtf(u));   /* Krieger-Dougherty, n~1.5 */
                float lam = (float)(X[X_MOB] * dtdx2) * h * h * h / mur;
                W[P_LF][k] = lam; if (lam > lamf_max) lamf_max = lam;
                /* advancing contact line: wettable fibers (high K) pin less, sizing more */
                float gk = 1.f - 0.9f * (1.f - 0.75f * W[H_SZ][k]) * (sqrtf(W[H_K][k]) - 1.f);
                gk = gk < 0.45f ? 0.45f : (gk > 1.3f ? 1.3f : gk);
                W[P_HPIN][k] = (float)(pxum * X[X_HPIN] * (0.08 + 0.92 * W[H_SZ][k] * X[X_SSENS]) * gk);
            } else { W[P_LF][k] = 0; W[P_HPIN][k] = 0; }
            float sat = A / C; W[P_SAT][k] = sat;
            float srk = sr_px(W[H_K][k], W[H_SZ][k]);
            float q = sat > srk ? (sat - srk) / (1.f - srk) : 0.f;
            W[P_KR][k] = q * sqrtf(q);                              /* kr = s_e^1.5 */
        }
    ts->lam_f = lamf_max;
    float lamw = 0, maxflux = 0, maxfilm = 0, maxabs = 0;
    double evap = 0, solid = 0;
    const float *Dp0 = IW_WF(t, IW_W_DEP_PIG), *St0 = IW_WF(t, IW_W_STAIN), *B0 = IW_WF(t, IW_W_BINDER);
    const float *Td0 = IW_WF(t, IW_W_TDEP);
    const float *Sz = IW_PF(t, IW_P_SIZING), *Ab = IW_PF(t, IW_P_ABSORB);
    float *O[NOUT];
    for (int f = 0; f < NOUT; ++f) {
        O[f] = out + (size_t)f * IW_TILE_PX;
        const float *src = IW_WF(t, OUT_FIELD[f]);           /* dry pixels pass through */
        for (int j = ts->y0; j < ts->y1; ++j)
            memcpy(O[f] + j * IW_TILE + ts->x0, src + j * IW_TILE + ts->x0, (size_t)(ts->x1 - ts->x0) * sizeof(float));
    }
    const int dn[8][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}, {1, 1}, {-1, -1}, {-1, 1}, {1, -1}};
    float maxfj = 0;
    for (int jj = cj0; jj < cj1; ++jj)
        for (int ii = ci0; ii < ci1; ++ii) {
            int p = jj * TW + ii, li = (jj - HB) * IW_TILE + (ii - HB);
            if (!wm[p]) continue;
            int edge_px = (ii == HB || ii == HB + IW_TILE - 1 || jj == HB || jj == HB + IW_TILE - 1);
            double h = W[H_H][p], P = W[H_P][p], Dy = W[H_DY][p], Sd = W[H_SD][p];
            double A = W[H_A][p], Ap = W[H_AP][p], Ad = W[H_AD][p];
            double Dp = Dp0[li], St = St0[li], B = B0[li], Td = Td0[li];
            float Ik = W[H_IK][p];
            float inmax = 0; float inink = -1;
            /* ---- fluxes */
            for (int n = 0; n < 8 && !local; ++n) {
                int qi = ii + dn[n][0], qj = jj + dn[n][1];
                if (edge_px) {
                    int tdx = qi < HB ? -1 : (qi >= HB + IW_TILE ? 1 : 0);
                    int tdy = qj < HB ? -1 : (qj >= HB + IW_TILE ? 1 : 0);
                    if ((tdx | tdy) && !open[(tdy + 1) * 3 + tdx + 1]) continue;
                }
                int q = qj * TW + qi;
                int first = (dn[n][1] > 0) || (dn[n][1] == 0 && dn[n][0] > 0);  /* p before q */
                int a = first ? p : q, b = first ? q : p;
                float sg = first ? -1.f : 1.f;          /* +J is a->b: p loses if p==a */
                if (W[H_H][a] > EPS_H || W[H_H][b] > EPS_H) {
                    ff_t r = film_face(W, a, b, n < 4 ? 1.f : 0.5f);
                    if (r.J != 0) {
                        if (fabsf(r.J) > maxfj) maxfj = fabsf(r.J);
                        h += sg * r.J; P += sg * r.P; Dy += sg * r.Dy; Sd += sg * r.Sd;
                        float col = r.P + r.Dy; if (col < 0) col = -col;
                        if (sg > 0 ? r.J > 0 : r.J < 0) { if (col > inmax) { inmax = col; inink = W[H_IK][q]; } }
                    }
                }
                if ((W[H_A][a] > 1e-3f || W[H_A][b] > 1e-3f) && (W[P_KR][a] > 0 || W[P_KR][b] > 0)) {
                    float G, wd;
                    if (n < 2) { G = 1.f + 0.5f * (W[H_OC][a] + W[H_OC][b]); wd = 1.f; }
                    else if (n < 4) { G = 1.f - 0.5f * (W[H_OC][a] + W[H_OC][b]); wd = 1.f; }
                    else if (n < 6) { G = 1.f + 0.5f * (W[H_OS][a] + W[H_OS][b]); wd = 0.5f; }
                    else { G = 1.f - 0.5f * (W[H_OS][a] + W[H_OS][b]); wd = 0.5f; }
                    if (G < 0.05f) G = 0.05f;
                    wf_t r = wick_face(W, a, b, G, wd, &lamw, s, F);
                    if (r.J != 0) {
                        A += sg * r.J;
                        int recv = (r.J > 0) ? b : a;
                        if (recv == p) {          /* arriving: part of the pigment is filtered out */
                            Ap += fabsf(r.Ap) - r.cap; St += r.cap; Ad += fabsf(r.Ad);
                            float col = fabsf(r.Ap) + fabsf(r.Ad);
                            if (col > inmax) { inmax = col; inink = W[H_IK][q]; }
                        } else { Ap -= fabsf(r.Ap); Ad -= fabsf(r.Ad); }
                        if (fabsf(r.J) > maxflux) maxflux = fabsf(r.J);
                    }
                }
            }
            if (h < 0) h = 0; if (P < 0) P = 0; if (Dy < 0) Dy = 0; if (Sd < 0) Sd = 0;
            if (A < 0) A = 0; if (Ap < 0) Ap = 0; if (Ad < 0) Ad = 0;
            /* A moving front can cross a contour before a brush stamp does.
             * Each worker owns a distinct tile for this entire substep. */
            if (inink >= 0 && W[H_H][p] <= EPS_H && h > EPS_H &&
                Dp0[li] + St0[li] > 0 && now >= Td + 0.04 &&
                iw_coat_store(s, t, li, (int)Ik, Dp0[li], St0[li], B, Td)) {
                Dp -= Dp0[li]; St = fmax(0., St - St0[li]); B = 0;
                Ik = inink; Td = now;
                ts->lift += iw_coat_lift(s,t,li,now,h * 0.13,dt,&P,&Dy);
            }
            if (inink >= 0 && (Ik < 0 || inmax > 0.5f * (P + Dy + Dp + Ap + Ad + 1e-6))) Ik = inink;
            const iw_ink *ik = ink_or(s, F, (int)Ik);
            const double *X = ik->extra;
            double C = W[H_CP][p];
            float rp = pore_radius(paux[li], Ab[li], Sz[li]);
            /* ---- Lucas-Washburn uptake */
            if (h > EPS_H && A < C) {
                double S = Ab[li] * X[X_SFAC] * (1.0 - 0.97 * Sz[li] * X[X_SSENS]);
                double dA = sqrt(A * A + S * S * dt) - A;
                double liq = h - Sd; if (dA > liq) dA = liq;
                if (dA > C - A) dA = C - A;
                if (dA > 0) {
                    double xp = 15.0 * X[X_DP] / (2.0 * rp);
                    double fr = dA / h, pass = 1.0 / (1.0 + xp * (1.0 + xp * (0.5 + xp * (1.0 / 6.0))));
                    double pin = P * fr * pass, din = Dy * fr;
                    P -= pin; Dy -= din; h -= dA; A += dA; Ap += pin; Ad += din;
                }
            }
            /* ---- settling + evaporation of the film */
            if (h > EPS_H) {
                if (P > 0) {
                    double kd = deposit_rate(X, h - Sd) * dt;
                    double d = P * kd / (1.0 + kd); P -= d; Dp += d;
                }
                int wet = 0;
                for (int b = -2; b <= 2; ++b)
                    for (int a = -2; a <= 2; ++a) wet += W[H_H][p + b * TW + a] > 1e-3f;
                if (wet == 25 && h >= PUDDLE_H) ts->npud++;       /* thick and wide, not a line's crest */
                double edge = iw_clamp((25 - wet) / 10.0, 0, 1);
                double e = X[X_E] * (1.0 + 2.5 * edge) * dt, liq = h - Sd;
                if (e > liq) e = liq; if (e < 0) e = 0;
                h -= e; evap += e;
                if (h - Sd <= 0.02 || Sd >= 0.6 * h || h <= EPS_H) {      /* dry-out */
                    double rest = h - Sd > 0 ? h - Sd : 0;
                    evap += rest; solid += Sd;
                    Dp += P + Dy; B += Sd; h = 0; P = Dy = Sd = 0; Td = now;
                }
            } else if (h > 0) { evap += h; h = 0; Dp += P + Dy; B += Sd; P = Dy = Sd = 0; }
            /* ---- the sheet: dye adsorption, slow pigment capture, pore drying */
            if (Ad > 0) { double kd = X[X_KADS] * dt, d = Ad * kd / (1.0 + kd); Ad -= d; St += d; }
            if (Ap > 0) { double kd = 0.25 * dt, d = Ap * kd / (1.0 + kd); Ap -= d; St += d; }
            if (A > 0 && h <= EPS_H) {
                int wa = 0;
                for (int b = -2; b <= 2; ++b)
                    for (int a = -2; a <= 2; ++a) wa += W[H_A][p + b * TW + a] > 0.05f * C;
                double edge = iw_clamp((25 - wa) / 10.0, 0, 1);
                double sat = A / C;
                double e = X[X_EABS] * sqrt(sat) * (1.0 + 2.0 * edge) * dt;
                if (e > A) e = A;
                A -= e; evap += e;
                if (A < 1e-3) { evap += A; A = 0; St += Ap + Ad; Ap = Ad = 0; }
            }
            if (h > maxfilm) maxfilm = (float)h;
            if (h > 1e-3 && W[H_H][p] <= 1e-3f) ts->nadv++;          /* contact line advanced */
            if (A > 1e-2 && W[H_A][p] <= 1e-2f) ts->nadva++;         /* wicking front advanced */
            if (A / C > SR && A > maxabs) maxabs = (float)A;
            O[O_H][li] = (float)h; O[O_P][li] = (float)P; O[O_DY][li] = (float)Dy; O[O_SD][li] = (float)Sd;
            O[O_A][li] = (float)A; O[O_AP][li] = (float)Ap; O[O_AD][li] = (float)Ad;
            O[O_DP][li] = (float)Dp; O[O_ST][li] = (float)St; O[O_B][li] = (float)B;
            O[O_TD][li] = (float)Td; O[O_IK][li] = Ik;
        }
    ts->lam_w = lamw; ts->maxflux = maxflux; ts->maxfilm = maxfilm; ts->maxabs = maxabs; ts->maxfj = maxfj;
    ts->evap = evap; ts->solid = solid;
}

static void tile_writeback(iw_tile *t, const float *out, const tstat_t *ts) {
    if (ts->empty) return;
    for (int f = 0; f < NOUT; ++f) {
        float *dst = IW_WF(t, OUT_FIELD[f]);
        const float *src = out + (size_t)f * IW_TILE_PX;
        for (int j = ts->y0; j < ts->y1; ++j)
            memcpy(dst + j * IW_TILE + ts->x0, src + j * IW_TILE + ts->x0,
                   (size_t)(ts->x1 - ts->x0) * sizeof(float));
    }
}

/* liquid within w px of the tile edges -> neighbours must step too */
static int border_bits_w(iw_tile *t, int w) {
    const float *h = IW_WF(t, IW_W_FILM), *A = IW_WF(t, IW_W_ABS);
    int bits = 0;
    for (int j = 0; j < IW_TILE; ++j) {
        int rowb = (j < w) ? 1 : (j >= IW_TILE - w ? 2 : 0);
        for (int i = 0; i < IW_TILE; ++i) {
            int colb = (i < w) ? 4 : (i >= IW_TILE - w ? 8 : 0);
            if (!rowb && !colb) { i = IW_TILE - w - 1; continue; }
            int li = j * IW_TILE + i;
            if (h[li] > EPS_H || A[li] > 1e-3f) bits |= rowb | colb | ((rowb && colb) ? 16 : 0);
        }
    }
    return bits;
}

double iw_fluid_max_dt(iw_sim *s) {
    fluid_t *F = fluid_get(s);
    if (F->quality == 0) return s->cfg.dt_idle_max > 0 ? s->cfg.dt_idle_max : 0.25;
    return s->cfg.dt_max > 0 ? s->cfg.dt_max : 0.004;
}

/* finish a thin, quiet film analytically: Lucas-Washburn uptake and evaporation
 * share the remaining liquid (E x^2 + S x = liq, x = sqrt(t_dry)); the pixel
 * dries out at now + x^2 (TDEP may lie slightly in the future).             */
static void finish_thin(iw_sim *s, fluid_t *F, iw_tile *t, double now) {
    float *Hf = IW_WF(t, IW_W_FILM), *Fp = IW_WF(t, IW_W_FILM_PIG), *Fd = IW_WF(t, IW_W_FILM_DYE);
    float *Sd = IW_WF(t, IW_W_AUX0), *A = IW_WF(t, IW_W_ABS), *Ap = IW_WF(t, IW_W_ABS_PIG);
    float *Ad = IW_WF(t, IW_W_ABS_DYE), *Dp = IW_WF(t, IW_W_DEP_PIG), *B = IW_WF(t, IW_W_BINDER);
    float *Td = IW_WF(t, IW_W_TDEP), *Ik = IW_WF(t, IW_W_INK);
    const float *Ab = IW_PF(t, IW_P_ABSORB), *Sz = IW_PF(t, IW_P_SIZING), *Cp = IW_PF(t, IW_P_CAPACITY);
    const float *paux = IW_PF(t, IW_P_AUX0);
    for (int i = 0; i < IW_TILE_PX; ++i) {
        if (Hf[i] <= 0) continue;
        const double *X = ink_or(s, F, (int)Ik[i])->extra;
        double h = Hf[i], liq = h - Sd[i];
        double tdry = 0;
        if (liq > 0) {
            double S = Ab[i] * X[X_SFAC] * (1.0 - 0.97 * Sz[i] * X[X_SSENS]), E = X[X_E] > 1e-6 ? X[X_E] : 1e-6;
            double tdry0 = dry_time(A[i], S, E, liq);
            double dA = sqrt((double)A[i] * A[i] + S * S * tdry0) - A[i], room = Cp[i] - A[i];
            if (dA > liq) dA = liq; if (dA > room) dA = room; if (dA < 0) dA = 0;
            double fr = dA / h, rp = pore_radius(paux[i], Ab[i], Sz[i]);
            double pin = Fp[i] * fr * exp(-15.0 * X[X_DP] / (2.0 * rp)), din = Fd[i] * fr;
            Fp[i] -= (float)pin; Fd[i] -= (float)din; A[i] += (float)dA; Ap[i] += (float)pin; Ad[i] += (float)din;
            F->evap += liq - dA;
            tdry = tdry0;
        }
        F->solid += Sd[i];
        Dp[i] += Fp[i] + Fd[i]; B[i] += Sd[i];
        Hf[i] = Fp[i] = Fd[i] = Sd[i] = 0;
        Td[i] = (float)(now + tdry);
    }
}

void iw_fluid_step(iw_sim *s, double dt) {
    fluid_t *F = fluid_get(s);
    double clock = s->t_fluid + dt;
    if (F->quality == 0) {                    /* draft: nothing ever flows */
        int na = iw_sim_active_tiles(s, NULL, 0);
        if (na) for (int i = 0; i < s->ntx * s->nty; ++i) s->tiles[i].flags &= ~IW_TF_ACTIVE;
        return;
    }
    int hot_due = clock >= F->t_hot_next - 1e-9, cold_due = clock >= F->t_cold_next - 1e-9;
    if (!hot_due && !cold_due) return;
    double w0 = 0;
#ifdef _OPENMP
    w0 = omp_get_wtime();
#endif
    F->call++; F->nreal++;
    double t_start = s->t_fluid;
    int na = iw_sim_active_tiles(s, NULL, 0);
    if (na > F->act_cap) { F->act_cap = na * 2 + 16; F->act = realloc(F->act, sizeof(iw_tile *) * F->act_cap); }
    na = iw_sim_active_tiles(s, F->act, F->act_cap);
    /* 1. wake / promote neighbours that liquid can reach (serial) */
    for (int k = 0; k < na; ++k) {
        iw_tile *t = F->act[k];
        if (!(t->flags & IW_TF_WET)) { t->flags &= ~IW_TF_ACTIVE; continue; }
        size_t ti = (size_t)t->ty * s->ntx + t->tx;
        if (F->local[ti]) continue;
        int hot = F->hot_until[ti] > t_start;
        if (hot ? !hot_due : !cold_due) continue;
        ensure_init(s, F, t);
        int flows = F->puddle[ti] || t->max_abs_mobile > 0.f;
        int bits = border_bits_w(t, flows ? 12 : 3);     /* a spreading front moves fast */
        if (!bits) continue;
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx) {
                if (!dx && !dy) continue;
                int need = ((dy < 0 && (bits & 1)) || (dy > 0 && (bits & 2)) || dy == 0) &&
                           ((dx < 0 && (bits & 4)) || (dx > 0 && (bits & 8)) || dx == 0);
                if (!need) continue;
                iw_tile *nb = iw_sim_tile(s, t->tx + dx, t->ty + dy);
                if (!nb) continue;
                if (!(nb->flags & IW_TF_WET)) nb = iw_sim_tile_wet(s, nb->tx, nb->ty);
                size_t ni = (size_t)nb->ty * s->ntx + nb->tx;
                if (F->puddle[ti] || t->max_abs_mobile > 0.f) {   /* puddles and wicking fronts */
                    /* a flowing puddle reaches across this seam: the neighbour flows with
                     * it in this call (woken from sleep or lazy mode, same cadence)    */
                    if (!(nb->flags & IW_TF_ACTIVE) || F->local[ni]) {
                        wake_tile_to(s, F, nb, t_start);
                        /* step in lockstep with the source (shared interval -> open seam);
                         * a just-woken tile has no flowing liquid to double-count     */
                        if (t->t_last < nb->t_last) nb->t_last = t->t_last;
                    }
                    F->link[ni] = F->call;
                    if (hot) F->linkhot[ni] = F->call;
                    continue;
                }
                if (!(nb->flags & IW_TF_ACTIVE)) wake_tile(s, F, nb);
                else if (F->local[ni]) continue;
            }
    }
    /* 2. who steps in this call */
    na = iw_sim_active_tiles(s, NULL, 0);
    if (na > F->act_cap) { F->act_cap = na * 2 + 16; F->act = realloc(F->act, sizeof(iw_tile *) * F->act_cap); }
    na = iw_sim_active_tiles(s, F->act, F->act_cap);
    if (na > F->run_cap) {
        F->run_cap = na * 2 + 16;
        F->run = realloc(F->run, sizeof(iw_tile *) * F->run_cap);
        F->open = realloc(F->open, 9 * (size_t)F->run_cap);
    }
    int nr = 0;
    for (int k = 0; k < na; ++k) {
        iw_tile *t = F->act[k];
        size_t ti = (size_t)t->ty * s->ntx + t->tx;
        if (F->local[ti]) {               /* lazy: closed-form catch-up now and then */
            if (clock - t->t_last >= LAZY_DT - 1e-9) {
                iw__fluid_integrate_local(s, t, clock); F->lazy_int++;
                if (t->max_film <= 0.f) { t->flags &= ~IW_TF_ACTIVE; F->local[ti] = 0; }
            }
            continue;
        }
        int linked = F->link[ti] == F->call;
        int hot = F->hot_until[ti] > t_start || F->linkhot[ti] == F->call;
        if (hot ? !hot_due : !cold_due) continue;
        if (clock - t->t_last <= 1e-12) continue;
        /* quiet medium films (no wicking, never a puddle): every 4th cold call, in phase */
        if (!hot && !linked && !F->puddle[ti] && t->max_film < 25.f && t->max_abs_mobile <= 0.f &&
            (F->cold_count & 3)) continue;
        ensure_init(s, F, t);
        if (!linked && !needs_flow(s, F, t)) {   /* thin films on a sheet they won't wick into: lazy */
            F->local[ti] = 1;
            continue;
        }
        F->stamp[ti] = F->call; F->tl0[ti] = t->t_last;
        F->run[nr++] = t;
    }
    if (hot_due) F->t_hot_next = clock + (F->fast ? FAST_DT : HOT_DT);
    if (cold_due) { F->t_cold_next = clock + COLD_DT; F->cold_count++; }
    if (nr == 0) goto done;
    /* per-tile sub-cycling: as many explicit sub-steps as the film levelling or the
     * wicking front need (from the last step's rates), up to NSUB_MAX            */
    int maxsub = 1;
    for (int k = 0; k < nr; ++k) {
        iw_tile *t = F->run[k];
        size_t ti = (size_t)t->ty * s->ntx + t->tx;
        double span = clock - F->tl0[ti];
        int hot = F->hot_until[ti] > t_start || F->linkhot[ti] == F->call;
        int ns = (int)ceil(F->lam_rate[ti] * span - 1e-9);              /* wicking front */
        int nf = (int)ceil(F->lamf_rate[ti] * span - 1e-9);             /* puddle levelling */
        if (!hot && nf > 2) nf = 2;                                      /* quiet: rings need little */
        if (!hot && ns > 2) ns = 2;
        if (nf > ns) ns = nf;
        ns = ns < 1 ? 1 : (ns > NSUB_MAX ? NSUB_MAX : ns);
        F->nsubt[ti] = (uint8_t)ns;
        if (ns > maxsub) maxsub = ns;
    }
    /* tiles joined by liquid across a seam (and stepping from the same t_last)
     * must sub-step together, or their shared faces would stay closed          */
    if (maxsub > 1) {
        if (nr > F->bits_cap) { F->bits_cap = nr * 2 + 16; F->bits = realloc(F->bits, sizeof(int) * F->bits_cap); }
        for (int k = 0; k < nr; ++k) F->bits[k] = border_bits_w(F->run[k], 12);
        for (int it = 0, changed = 1; changed && it < 256; ++it) {
            changed = 0;
            for (int k = 0; k < nr; ++k) {
                iw_tile *t = F->run[k];
                size_t ti = (size_t)t->ty * s->ntx + t->tx;
                int bits = F->bits[k];
                for (int dy = -1; dy <= 1; ++dy)
                    for (int dx = -1; dx <= 1; ++dx) {
                        if (!dx && !dy) continue;
                        int side = ((dy < 0 && (bits & 1)) || (dy > 0 && (bits & 2)) || dy == 0) &&
                                   ((dx < 0 && (bits & 4)) || (dx > 0 && (bits & 8)) || dx == 0);
                        if (!side) continue;
                        iw_tile *nb = iw_sim_tile(s, t->tx + dx, t->ty + dy);
                        if (!nb) continue;
                        size_t ni = (size_t)nb->ty * s->ntx + nb->tx;
                        if (F->stamp[ni] != F->call || F->tl0[ni] != F->tl0[ti]) continue;
                        if (F->nsubt[ni] > F->nsubt[ti]) { F->nsubt[ti] = F->nsubt[ni]; changed = 1; }
                        else if (F->nsubt[ni] < F->nsubt[ti]) { F->nsubt[ni] = F->nsubt[ti]; changed = 1; }
                    }
            }
        }
    }
    for (int k = 0; k < nr; ++k) {
        iw_tile *t = F->run[k];
        size_t ti = (size_t)t->ty * s->ntx + t->tx;
        for (int dy = -1; dy <= 1; ++dy)
            for (int dx = -1; dx <= 1; ++dx) {
                iw_tile *nb = iw_sim_tile(s, t->tx + dx, t->ty + dy);   /* never generates paper */
                int o = 0;
                if (nb && (dx || dy) && !F->local[ti]) {
                    size_t ni = (size_t)nb->ty * s->ntx + nb->tx;
                    o = F->stamp[ni] == F->call && F->tl0[ni] == F->tl0[ti] && !F->local[ni] &&
                        F->nsubt[ni] == F->nsubt[ti];
                }
                F->open[(size_t)k * 9 + (dy + 1) * 3 + dx + 1] = (uint8_t)o;
            }
    }
    size_t need = (size_t)nr * NOUT * IW_TILE_PX;
    if (need > F->out_cap) { F->out_cap = need + need / 2; F->out = realloc(F->out, F->out_cap * sizeof(float)); }
    if (nr > F->ts_cap) { F->ts_cap = nr * 2 + 16; F->ts = realloc(F->ts, sizeof(tstat_t) * F->ts_cap); }
    int nth = s->cfg.threads < 1 ? 1 : (s->cfg.threads > 2 ? 2 : s->cfg.threads);
    for (int i = 0; i < nth; ++i)
        if (!F->halo[i]) F->halo[i] = malloc(sizeof(float) * (size_t)NHALO * TN);
    float lw_rate = 0;
    for (int sub = 0; sub < maxsub; ++sub) {
        #pragma omp parallel for schedule(dynamic) num_threads(nth) if (nr >= PAR_MIN)
        for (int k = 0; k < nr; ++k) {
            iw_tile *t = F->run[k];
            size_t ti = (size_t)t->ty * s->ntx + t->tx;
            int ns = F->nsubt[ti];
            if (sub >= ns) continue;
            int th = 0;
#ifdef _OPENMP
            th = omp_get_thread_num();
#endif
            double span = clock - F->tl0[ti];
            tile_compute(s, F, t, F->halo[th], F->out + (size_t)k * NOUT * IW_TILE_PX, &F->ts[k],
                         span / ns, F->tl0[ti] + span * (sub + 1) / ns, F->open + (size_t)k * 9, 0);
        }
        #pragma omp parallel for schedule(dynamic) num_threads(nth) if (nr >= PAR_MIN)
        for (int k = 0; k < nr; ++k) {
            iw_tile *t = F->run[k];
            if (sub < F->nsubt[(size_t)t->ty * s->ntx + t->tx])
                tile_writeback(t, F->out + (size_t)k * NOUT * IW_TILE_PX, &F->ts[k]);
        }
        for (int k = 0; k < nr; ++k) {
            iw_tile *t = F->run[k];
            if (sub < F->nsubt[(size_t)t->ty * s->ntx + t->tx]) { F->evap += F->ts[k].evap; F->solid += F->ts[k].solid; F->lifted += F->ts[k].lift; }
        }
    }
    F->nsub = maxsub;
    /* 3. bookkeeping, deterministic order (stats are the last sub-step's) */
    for (int k = 0; k < nr; ++k) {
        iw_tile *t = F->run[k]; tstat_t *ts = &F->ts[k];
        size_t ti = (size_t)t->ty * s->ntx + t->tx;
        int ns = F->nsubt[ti];
        double span = clock - F->tl0[ti], sdt = span / ns;
        int hot = F->hot_until[ti] > t_start;
        F->tile_steps += ns;
        if (hot) F->hot_steps += ns;
        F->extra_sub += ns - 1;
        if (F->local[ti] == 0 && !hot) F->cold_full++;
        t->t_last = clock;
        t->flags |= IW_TF_DIRTY;
        float rate_f = ts->maxfj / (float)sdt, rate_w = ts->maxflux / (float)sdt;
        float lwr = ts->lam_w / (float)sdt, lfr = ts->lam_f / (float)sdt;   /* lambdas per second */
        /* sub-steps for film levelling only where it shapes the result (puddles: rings,
         * spreading drops); thin lines level within their hot phase anyway          */
        float need_f = (F->puddle[ti] || F->link[ti] == F->call) ? lfr / LF_CAP : 0.f;
        float need_w = lwr / LW_CAP;
        F->lam_rate[ti] = need_w; F->lamf_rate[ti] = need_f;
        if (hot && lwr > lw_rate) lw_rate = lwr;
        (void)rate_f;
        if (ts->nadv >= 4 || ts->nadva >= 4) {   /* a front is actually moving: fine steps */
            double hu = clock + 0.06; F->ext_rate++;
            if (F->hot_until[ti] < hu) F->hot_until[ti] = hu;
        }
        if (ts->npud >= PUDDLE_N) F->puddle[ti] = 1;
        if (!hot && !F->puddle[ti] && !ts->empty && ts->maxfilm > 0 && ts->maxfilm < THIN_H && rate_w < 0.5f) {
            finish_thin(s, F, t, clock);
            ts->maxfilm = 0;
        }
        if (ts->maxfilm <= EPS_H) F->puddle[ti] = 0;
        int mobile = (!ts->empty && (ts->maxfilm > EPS_H || rate_w > 0.005f)) ||
                     F->link[ti] == F->call;              /* liquid is arriving across a seam */
        t->max_film = ts->maxfilm; t->max_abs_mobile = ts->maxabs;
        if (!mobile) {               /* sleep: carried colorant fixes in place */
            t->flags &= ~IW_TF_ACTIVE;
            float *Ap = IW_WF(t, IW_W_ABS_PIG), *Ad = IW_WF(t, IW_W_ABS_DYE), *St = IW_WF(t, IW_W_STAIN);
            for (int i = 0; i < IW_TILE_PX; ++i)
                if (Ap[i] > 0 || Ad[i] > 0) { St[i] += Ap[i] + Ad[i]; Ap[i] = Ad[i] = 0; }
        }
    }
    if (hot_due) F->fast = lw_rate * (float)HOT_DT > LW_CAP * NSUB_MAX;
done:;
#ifdef _OPENMP
    F->wall += omp_get_wtime() - w0;
#endif
}

/* ------------------------------------------------------------------ apply */
static inline double tack_now(const iw_ink *k, double age) {
    double tc = k->extra[X_TCURE];
    return k->tack * exp(-(age > 0 ? age : 0) / (tc > 1e-3 ? tc : 1e-3));
}

double iw_fluid_apply(iw_sim *s, const iw_footprint *fp, double dt) {
    fluid_t *F = fluid_get(s);
    const iw_ink *ink = iw_ink_get(s, fp->ink_id);
    int W = iw_sim_width_px(s), H = iw_sim_height_px(s);
    double now = s->t, px = s->px_mm, vol = px * px * 1e-3;
    double so = iw_clamp(fp->solvent_only, 0, 1);
    double pig = 0, dye = 0, sol = 0;
    if (ink) {
        pig = ink->extra[X_PIG] * fp->pig_scale * (1 - so);
        dye = ink->extra[X_DYE] * fp->dye_scale * (1 - so);
        sol = ink->extra[X_SOLID] * (1 - so);
    }
    int npx = fp->w * fp->h;
    int smear = (fp->sx != 0 || fp->sy != 0) && F->quality != 0;
    if (smear && npx * 7 > F->mv_cap) { F->mv_cap = npx * 7; F->mv = realloc(F->mv, sizeof(float) * F->mv_cap); }
    if (smear) memset(F->mv, 0, sizeof(float) * npx * 7);
    double picked = 0;
    iw_tile *t = NULL; int ctx = -1, cty = -1;
    for (int j = 0; j < fp->h; ++j) {
        int gy = fp->y0 + j; if (gy < 0 || gy >= H) continue;
        for (int i = 0; i < fp->w; ++i) {
            int gx = fp->x0 + i; if (gx < 0 || gx >= W) continue;
            int k = j * fp->w + i;
            float q = fp->flow[k], pr = fp->pressure[k], pu = fp->pickup[k], dg = fp->drag[k];
            if (q <= 0 && pu <= 0 && dg <= 0) continue;
            int tx = gx >> IW_TILE_SHIFT, ty = gy >> IW_TILE_SHIFT;
            if (tx != ctx || ty != cty) {
                iw_tile *tt = iw_sim_tile(s, tx, ty);
                if (!tt) continue;
                if (!(tt->flags & IW_TF_WET)) {
                    if (q <= 0) { continue; }          /* nothing here to pick or drag */
                    tt = iw_sim_tile_wet(s, tx, ty);
                }
                t = tt; ctx = tx; cty = ty;
                if (F->quality == 0) goto draft_px;
                wake_tile(s, F, t);
                size_t ti = (size_t)ty * s->ntx + tx;
                if (F->hot_until[ti] < now + HOT_HOLD) F->hot_until[ti] = now + HOT_HOLD;
            }
            if (F->quality == 0) goto draft_px;
            int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
            float *Hf = IW_WF(t, IW_W_FILM), *Fp = IW_WF(t, IW_W_FILM_PIG), *Fd = IW_WF(t, IW_W_FILM_DYE);
            float *Sd = IW_WF(t, IW_W_AUX0), *Dp = IW_WF(t, IW_W_DEP_PIG), *B = IW_WF(t, IW_W_BINDER);
            float *Td = IW_WF(t, IW_W_TDEP), *Ik = IW_WF(t, IW_W_INK), *A = IW_WF(t, IW_W_ABS);
            float *St = IW_WF(t, IW_W_STAIN), *Ad = IW_WF(t, IW_W_ABS_DYE);
            const iw_ink *old = ink_or(s, F, (int)Ik[li]);
            double age = now - Td[li];
            /* pickup: the tool wicks wet film; a tacky dry layer offsets */
            if (pu > 0) {
                if (Hf[li] > EPS_H) {
                    double phi = Sd[li] / Hf[li];
                    double f = iw_clamp(pu * (1.0 - 0.6 * phi / 0.6), 0, 1);
                    picked += f * Hf[li];
                    Hf[li] *= (float)(1 - f); Fp[li] *= (float)(1 - f); Fd[li] *= (float)(1 - f); Sd[li] *= (float)(1 - f);
                } else if (Dp[li] > 0) {
                    double f = iw_clamp(pu * tack_now(old, age) * 0.5, 0, 1);
                    if (f > 1e-4) {
                        picked += f * (Dp[li] / (old->od_per_um > 0 ? old->od_per_um : 1) + B[li]);
                        Dp[li] *= (float)(1 - f); B[li] *= (float)(1 - f);
                    }
                }
            }
            /* drag: collect what moves; splat after the loop */
            if (smear && dg > 0) {
                float *m = F->mv + (size_t)k * 7;
                if (Hf[li] > EPS_H) {
                    double f = iw_clamp(dg, 0, 1);
                    m[0] = (float)(f * Hf[li]); m[1] = (float)(f * Fp[li]); m[2] = (float)(f * Fd[li]);
                    m[3] = (float)(f * Sd[li]);
                    Hf[li] -= m[0]; Fp[li] -= m[1]; Fd[li] -= m[2]; Sd[li] -= m[3];
                    double fd = f * 0.5;                     /* settled but uncured pigment */
                    m[4] = (float)(fd * Dp[li]); Dp[li] -= m[4];
                } else if (Dp[li] > 0) {
                    double f = iw_clamp(dg * tack_now(old, age) * (1.0 - 0.5 * old->waterfast), 0, 1);
                    m[4] = (float)(f * Dp[li]); m[5] = (float)(f * B[li]);
                    Dp[li] -= m[4]; B[li] -= m[5];
                }
                m[6] = Ik[li];
            }
            /* deposit, with re-wetting of what lies beneath */
            if (q > 0 && ink) {
                /* A new dry-on-dry contact starts a fresh optical coat.
                 * Never split the successive samples of a wet pass. */
                int fresh = 0;
                if (Hf[li] <= EPS_H && age >= 0.04 && Dp[li] + St[li] > 0 &&
                    iw_coat_store(s,t,li,(int)Ik[li],Dp[li],St[li],B[li],Td[li])) {
                    Dp[li] = St[li] = B[li] = 0;
                    fresh = 1;
                }
                if (iw_coats_at(s,t)) {
                    double p0 = 0., d0 = 0.;
                    double solvent = q * (1.0 - sol) * (1.0 + iw_clamp(pr/2., 0, 2));
                    double contact = s->brush_contact_dt > 0 ? s->brush_contact_dt : dt;
                    F->lifted += iw_coat_lift(s,t,li,now,0.18 * solvent,contact,&p0,&d0);
                    /* The normal drag pass predates this lift. Route a share
                     * of the fresh lift through the same downstream splat.
                     * Split off its carrier from this deposit exactly once. */
                    if (smear && s->brush_carry > 0 && p0+d0 > 0) {
                        float *m = F->mv + (size_t)k * 7;
                        double share = s->brush_carry * 0.78;
                        float carrier = (float)(q * 0.18 * share);
                        if (carrier > EPS_H) {
                            if (m[0] <= EPS_H) m[6] = (float)ink->id;
                            m[0] += carrier;
                            m[1] += (float)(p0*share + carrier*pig);
                            m[2] += (float)(d0*share + carrier*dye);
                            m[3] += (float)(carrier*sol);
                            F->deposited += carrier;
                            q -= carrier;
                            p0 *= 1-share;
                            d0 *= 1-share;
                        }
                    }
                    Fp[li] += (float)p0; Fd[li] += (float)d0;
                }
                double newcol = q * (pig + dye), oldcol = Fp[li] + Fd[li] + Dp[li] + St[li];
                Hf[li] += q; Fp[li] += (float)(q * pig); Fd[li] += (float)(q * dye);
                Sd[li] += (float)(q * sol);
                F->deposited += q;
                if (fresh || Ik[li] < 0 || newcol > 0.5 * oldcol) Ik[li] = (float)ink->id;
                Td[li] = (float)now;
                /* tool pressure forces liquid into the sheet */
                if (pr > 0) {
                    const float *Abp = IW_PF(t, IW_P_ABSORB), *Szp = IW_PF(t, IW_P_SIZING), *Cp = IW_PF(t, IW_P_CAPACITY);
                    double S = Abp[li] * ink->extra[X_SFAC] * (1.0 - 0.97 * Szp[li] * ink->extra[X_SSENS]);
                    double dA = 0.3 * S * sqrt(dt > 0 ? dt : 0) * iw_clamp(pr, 0, 4);
                    double liq = Hf[li] - Sd[li], room = Cp[li] - A[li];
                    if (dA > liq) dA = liq; if (dA > room) dA = room;
                    if (dA > 0) {
                        double fr = dA / Hf[li];
                        float *Ap = IW_WF(t, IW_W_ABS_PIG);
                        double dd = Fd[li] * fr, pp = Fp[li] * fr * 0.3;
                        Fd[li] -= (float)dd; Ad[li] += (float)dd; Fp[li] -= (float)pp; Ap[li] += (float)pp;
                        Hf[li] -= (float)dA; A[li] += (float)dA;
                    }
                }
            }
            t->flags |= IW_TF_DIRTY;
            continue;
        draft_px:
            /* draft: the deposit resolves at once into its dried state: Lucas-Washburn
             * uptake vs evaporation split the liquid (E x^2 + S x = liq), pigment
             * passes the pores by particle size, dye follows the absorbed liquid. */
            if (q > 0 && ink) {
                int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
                const float *Ab = IW_PF(t, IW_P_ABSORB), *Szp = IW_PF(t, IW_P_SIZING), *pa = IW_PF(t, IW_P_AUX0);
                const double *X = ink->extra;
                double liq = q * (1.0 - sol);
                double S = Ab[li] * X[X_SFAC] * (1.0 - 0.97 * Szp[li] * X[X_SSENS]);
                double E = X[X_E] > 1e-6 ? X[X_E] : 1e-6;
                double x = (-S + sqrt(S * S + 4 * E * liq)) / (2 * E);
                double fr = iw_clamp(S * x / (q > 1e-9 ? q : 1e-9), 0, 1);
                double pass = exp(-15.0 * X[X_DP] / (2.0 * pore_radius(pa[li], Ab[li], Szp[li])));
                double pg = q * pig, dy = q * dye;
                float *Dp = IW_WF(t, IW_W_DEP_PIG), *St = IW_WF(t, IW_W_STAIN), *B = IW_WF(t, IW_W_BINDER);
                float *Td = IW_WF(t, IW_W_TDEP), *Ik = IW_WF(t, IW_W_INK);
                /* Draft coatings are dry estimates. Group adjacent dabs until
                 * a distinct contact, keeping the cheap no-flow preview. */
                if (now >= Td[li] + 0.04 && Dp[li] + St[li] > 0 &&
                    iw_coat_store(s,t,li,(int)Ik[li],Dp[li],St[li],B[li],Td[li])) {
                    Dp[li] = St[li] = B[li] = 0;
                }
                double oldcol = Dp[li] + St[li];
                St[li] += (float)(pg * fr * pass + dy * fr);
                Dp[li] += (float)(pg * (1.0 - fr * pass) + dy * (1.0 - fr));
                B[li] += (float)(q * sol);
                if (Ik[li] < 0 || (pg + dy) > 0.5 * oldcol) Ik[li] = (float)ink->id;
                Td[li] = (float)(now + x * x);
                F->deposited += q; F->evap += q;
                t->flags |= IW_TF_DIRTY;
            }
        }
    }
    /* smear: bilinear splat of the dragged material at the displaced position */
    if (smear) {
        double ox = fp->sx / px, oy = fp->sy / px;
        for (int j = 0; j < fp->h; ++j)
            for (int i = 0; i < fp->w; ++i) {
                float *m = F->mv + ((size_t)j * fp->w + i) * 7;
                if (m[0] <= 0 && m[4] <= 0 && m[5] <= 0) continue;
                double tx = fp->x0 + i + ox, ty = fp->y0 + j + oy;
                int ix = (int)floor(tx), iy = (int)floor(ty);
                double u = tx - ix, v = ty - iy;
                double w4[4] = {(1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v};
                for (int c = 0; c < 4; ++c) {
                    int gx = ix + (c & 1), gy = iy + (c >> 1);
                    double w = w4[c];
                    if (w <= 0) continue;
                    if (gx < 0 || gy < 0 || gx >= W || gy >= H) { F->picked += m[0] * w; continue; }
                    iw_tile *tt = iw_sim_tile_wet(s, gx >> IW_TILE_SHIFT, gy >> IW_TILE_SHIFT);
                    wake_tile(s, F, tt);
                    int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
                    if (m[0] > EPS_H && IW_WF(tt,IW_W_FILM)[li] <= EPS_H &&
                        now >= IW_WF(tt,IW_W_TDEP)[li] + 0.04 &&
                        iw_coat_store(s,tt,li,(int)IW_WF(tt,IW_W_INK)[li],
                            IW_WF(tt,IW_W_DEP_PIG)[li],IW_WF(tt,IW_W_STAIN)[li],
                            IW_WF(tt,IW_W_BINDER)[li],IW_WF(tt,IW_W_TDEP)[li])) {
                        IW_WF(tt,IW_W_DEP_PIG)[li] = IW_WF(tt,IW_W_STAIN)[li] = IW_WF(tt,IW_W_BINDER)[li] = 0;
                        IW_WF(tt,IW_W_INK)[li] = m[6]; IW_WF(tt,IW_W_TDEP)[li] = (float)now;
                    }
                    IW_WF(tt, IW_W_FILM)[li] += (float)(m[0] * w);
                    IW_WF(tt, IW_W_FILM_PIG)[li] += (float)(m[1] * w);
                    IW_WF(tt, IW_W_FILM_DYE)[li] += (float)(m[2] * w);
                    IW_WF(tt, IW_W_AUX0)[li] += (float)(m[3] * w);
                    IW_WF(tt, IW_W_DEP_PIG)[li] += (float)(m[4] * w);
                    IW_WF(tt, IW_W_BINDER)[li] += (float)(m[5] * w);
                    if (IW_WF(tt, IW_W_INK)[li] < 0) IW_WF(tt, IW_W_INK)[li] = m[6];
                    tt->flags |= IW_TF_DIRTY;
                }
            }
    }
    F->picked += picked;
    return picked * vol;
}

/* ------------------------------------------------------------------- blot */
void iw_fluid_blot(iw_sim *s, double x0, double y0, double x1, double y1,
                   double pressure, double dwell, double absorbency) {
    fluid_t *F = fluid_get(s);
    double px = iw_sim_px_mm(s);
    int i0 = (int)floor(x0 / px), i1 = (int)ceil(x1 / px), j0 = (int)floor(y0 / px), j1 = (int)ceil(y1 / px);
    if (i0 < 0) i0 = 0; if (j0 < 0) j0 = 0;
    if (i1 > s->wpx) i1 = s->wpx; if (j1 > s->hpx) j1 = s->hpx;
    double base = 1.0 - exp(-2.2 * absorbency * sqrt(fmax(dwell, 0.05)) * pow(fmax(pressure, 1e-4) / 0.02, 0.3));
    uint64_t seed = iw_hash64(iw_sim_seed(s) ^ 0xB1077ULL);
    for (int gy = j0; gy < j1; ++gy)
        for (int gx = i0; gx < i1; ++gx) {
            iw_tile *t = iw_sim_tile(s, gx >> IW_TILE_SHIFT, gy >> IW_TILE_SHIFT);
            if (!t || !(t->flags & IW_TF_WET)) continue;
            int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
            float *Hf = IW_WF(t, IW_W_FILM), *A = IW_WF(t, IW_W_ABS), *Dp = IW_WF(t, IW_W_DEP_PIG);
            float *Td = IW_WF(t, IW_W_TDEP), *B = IW_WF(t, IW_W_BINDER), *Ik = IW_WF(t, IW_W_INK);
            if (Hf[li] <= EPS_H && A[li] <= 1e-3f && Dp[li] <= 0) continue;
            /* blotter contact is mottled: fibrous, uneven */
            double x = gx * px, y = gy * px;
            double mot = 0.82 + 0.25 * iw_value_noise2(seed, x / 0.35, y / 0.35)
                              + 0.08 * iw_value_noise2(seed + 1, x / 0.08, y / 0.08);
            double f = iw_clamp(base * mot, 0, 0.995);
            wake_tile(s, F, t);
            if (Hf[li] > EPS_H) {
                F->blot += f * Hf[li];
                Hf[li] *= (float)(1 - f);
                IW_WF(t, IW_W_FILM_PIG)[li] *= (float)(1 - f);
                IW_WF(t, IW_W_FILM_DYE)[li] *= (float)(1 - f);
                IW_WF(t, IW_W_AUX0)[li] *= (float)(1 - f);
                /* pigment already settled but still wet comes up partly too */
                Dp[li] *= (float)(1 - 0.45 * f);
            } else if (Dp[li] > 0) {
                const iw_ink *k = ink_or(s, F, (int)Ik[li]);
                double off = iw_clamp(f * tack_now(k, s->t - Td[li]) * 0.4, 0, 0.9);
                Dp[li] *= (float)(1 - off); B[li] *= (float)(1 - off);
            }
            const float *Cp = IW_PF(t, IW_P_CAPACITY);
            double ex = A[li] - 0.35 * Cp[li];
            if (ex > 0) {
                double r = f * 0.6 * ex / A[li];
                F->blot += r * A[li];
                A[li] *= (float)(1 - r);
                IW_WF(t, IW_W_ABS_PIG)[li] *= (float)(1 - r);
                IW_WF(t, IW_W_ABS_DYE)[li] *= (float)(1 - r);
            }
            t->flags |= IW_TF_DIRTY;
        }
}

/* called by iw_ink_optics_tile (parallel render): bring a sleeping or lazy tile
 * to the clock in closed form before it is shaded. Touches only tile t.     */
void iw__fluid_render_catchup(iw_sim *s, iw_tile *t) {
    fluid_t *F = s->fluid_priv;
    if (!F || !(t->flags & IW_TF_WET)) return;
    size_t ti = (size_t)t->ty * s->ntx + t->tx;
    if (!(t->flags & IW_TF_ACTIVE) || F->local[ti]) iw__fluid_integrate_local(s, t, iw_sim_time(s));
}
