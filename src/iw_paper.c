/* iw_paper.c -- procedural paper. OWNER: Team B (paper).
 *
 * A sheet is modelled as
 *   1. a cellulose FIBER NETWORK: curved ribbons (lognormal length and width,
 *      curl as a bounded random walk with occasional kinks, wrapped-Cauchy
 *      orientation about a slowly wandering machine direction) living in
 *      global hash cells. Every tile re-generates the fibers of all cells
 *      that can reach it, so tiles are seamless by construction;
 *   2. FORMATION: flocs and voids (rotated-octave gradient fBm at a scale set
 *      by fiber length) that also modulate how many fibers a cell holds;
 *   3. RELIEF: fiber ridges + tooth fBm + felt marks (warped Worley cobbles)
 *      + forming-wire weave + laid/chain lines, then calendering (soft clamp
 *      of peaks) and coating (valley filling), normalised so that the RMS
 *      of HEIGHT equals `tooth_height` (calibrated in iw_paper_set);
 *   4. CAPILLARITY: local porosity from fiber density, pore radius from
 *      Kozeny's hydraulic radius, Lucas-Washburn sorptivity ~ phi*sqrt(r),
 *      capacity = caliper*porosity, and an orientation tensor that follows
 *      the smoothed fiber field *and* the individual surface fibers, so that
 *      Team C's anisotropic wicking feathers along real fibers;
 *   5. APPEARANCE: Kubelka-Munk reflectance of the local grammage over the
 *      scanner lid (thin papers show their formation), per-fiber brightness
 *      (mechanical pulp), specks and shives with a warm cast, and relief lit
 *      by the scanner lamp with cavity occlusion.
 *
 * Fields (ARCHITECTURE.md 5.1): HEIGHT um, FIBER rel., ORIENT_C/S a*cos/sin 2t
 * (|a| <= 0.92), SIZING 0..1, ABSORB um/sqrt(s) before sizing, CAPACITY um,
 * ALBEDO 0..~1.1, AUX0 = mean pore radius in um.
 *
 * Purity: iw_paper_generate_tile depends only on (params, seed, tx, ty).
 * The only shared mutable state is the per-tile "ring cache" of HEIGHT one
 * pixel outside each tile, which generate_tile writes (identical values on
 * every call) and iw_paper_appearance_tile reads to take exact central
 * differences across tile edges: no shading seams.                        */
#include "iw_internal.h"

/* ------------------------------------------------------------- hashing */
static inline uint32_t lb32(uint32_t x) {        /* lowbias32 finaliser */
    x ^= x >> 16; x *= 0x7feb352dU; x ^= x >> 15; x *= 0x846ca68bU; x ^= x >> 16;
    return x;
}
static inline uint32_t hc(uint32_t s, int32_t i, int32_t j) {
    return lb32(lb32((uint32_t)i * 0x9E3779B1U + s) ^ ((uint32_t)j * 0x85EBCA77U));
}
static inline float u01(uint32_t h) { return (float)(h >> 8) * (1.0f / 16777216.0f); }

typedef struct { uint64_t s; } rng_t;          /* per-fiber stream */
static inline uint64_t rnext(rng_t *r) {
    r->s ^= r->s >> 12; r->s ^= r->s << 25; r->s ^= r->s >> 27;
    return r->s * 0x2545F4914F6CDD1DULL;
}
static inline float runi(rng_t *r) { return (float)(rnext(r) >> 40) * (1.0f / 16777216.0f); }
static inline float rgauss(rng_t *r) {         /* Irwin-Hall(4), unit variance */
    float a = runi(r) + runi(r) + runi(r) + runi(r);
    return (a - 2.0f) * 1.7320508f;
}

/* ------------------------------------------------- gradient noise, fBm */
static const float GX[16] = { 0.98079f, 0.83147f, 0.55557f, 0.19509f, -0.19509f, -0.55557f, -0.83147f, -0.98079f,
                             -0.98079f, -0.83147f, -0.55557f, -0.19509f, 0.19509f, 0.55557f, 0.83147f, 0.98079f };
static const float GY[16] = { 0.19509f, 0.55557f, 0.83147f, 0.98079f, 0.98079f, 0.83147f, 0.55557f, 0.19509f,
                             -0.19509f, -0.55557f, -0.83147f, -0.98079f, -0.98079f, -0.83147f, -0.55557f, -0.19509f };
static inline float fade(float t) { return t * t * t * (t * (t * 6.f - 15.f) + 10.f); }

static float gnoise(uint32_t seed, float x, float y) {     /* ~[-1,1], rms ~0.3 */
    float fx = floorf(x), fy = floorf(y);
    int32_t i = (int32_t)fx, j = (int32_t)fy;
    float u = x - fx, v = y - fy;
    uint32_t xi = (uint32_t)i * 0x9E3779B1U + seed, xi1 = xi + 0x9E3779B1U;
    uint32_t yj = (uint32_t)j * 0x85EBCA77U, yj1 = yj + 0x85EBCA77U;
    uint32_t a = lb32(xi ^ yj) & 15, b = lb32(xi1 ^ yj) & 15;
    uint32_t c = lb32(xi ^ yj1) & 15, d = lb32(xi1 ^ yj1) & 15;
    float na = GX[a] * u + GY[a] * v, nb = GX[b] * (u - 1.f) + GY[b] * v;
    float nc = GX[c] * u + GY[c] * (v - 1.f), nd = GX[d] * (u - 1.f) + GY[d] * (v - 1.f);
    float su = fade(u), sv = fade(v);
    float x0 = na + (nb - na) * su, x1 = nc + (nd - nc) * su;
    return (x0 + (x1 - x0) * sv) * 1.41421f;
}
/* octaves rotated by 0.83 rad each to hide the lattice */
static const float RC[6] = { 1.f, 0.67488f, -0.08916f, -0.79530f, -0.98442f, -0.52280f };
static const float RS[6] = { 0.f, 0.73793f, 0.99602f, 0.60625f, -0.17583f, -0.85245f };
static float fbm(uint32_t seed, float x, float y, int oct, float gain) {
    float sum = 0.f, amp = 1.f;
    for (int o = 0; o < oct; ++o) {
        float rx = x * RC[o] - y * RS[o] + 17.3f * o, ry = x * RS[o] + y * RC[o] - 9.1f * o;
        sum += amp * gnoise(seed + 0x9E37u * (uint32_t)o, rx, ry);
        x *= 2.03f; y *= 2.03f; amp *= gain;
    }
    return sum;
}

/* ----------------------------------------------------------- the paper */
#define KM_N 256
#define KM_GMAX 4.0
#define RING_N (4 * IW_TILE + 4)

typedef struct {
    /* parameters (C units: mm, rad, um/sqrt(s), gsm, fractions) */
    double tooth, tooth_h, tooth_scale, grain, grain_str;
    double fib_len, fib_w, fib_density, fib_curl, fib_contrast, wick;
    double formation, sizing, absorbency, sorptivity, weight, thickness, porosity;
    double tone[3], brightness, specks, shives, laid, laid_spacing, coating, calender;
    double felt, wire, wire_pitch, scatter, backing;
    uint64_t seed;
    float gc, gs, wc, ws;      /* cos/sin of grain and grain+45deg       */
    /* derived */
    uint32_t sd[16];
    double px;                 /* mm per sim px                           */
    double cell, lambda;       /* fiber hash-cell size (mm), fibers/cell   */
    double Lmax, wmax, reach;  /* mm                                       */
    double c_vis;              /* nominal mean coverage                    */
    double rho_gain;           /* compensates curl's loss of alignment     */
    double th_max, sin_th;     /* bound on a fiber's angular deviation     */
    double seg_mm;             /* target segment length                    */
    double floc;               /* formation scale (mm)                     */
    double w_fib, w_tooth, w_felt, w_form, w_wire, w_laid, wnorm, cal_c;
    /* calibration */
    double cov_mean, fr_mean, fr_std, tn_std, fe_mean, fe_std, fo_std;
    double h_mean, h_scale;
    double phi0, r0, s0;       /* nominal porosity, pore radius, sorptivity */
    float km[KM_N + 1];        /* KM reflectance vs local grammage, rel.   */
    /* ring cache of HEIGHT around each tile (seamless shading) */
    float *ring; unsigned char *ring_ok; int ntx, nty;
} paper_t;

static void paper_free(void *v) {
    paper_t *p = v;
    if (!p) return;
    free(p->ring); free(p->ring_ok); free(p);
}

/* ---------------------------------------------------- scalar components */
static inline float formation_n(const paper_t *p, float X, float Y) {   /* unit rms */
    float f = 1.f / (float)p->floc;
    return fbm(p->sd[0], X * f, Y * f, 3, 0.55f) / (float)p->fo_std;
}
static inline float fform_of(const paper_t *p, float fn) {
    float F = 1.f + (float)(p->formation * 0.42) * fn;
    return F < 0.15f ? 0.15f : F;
}
static inline float tooth_n(const paper_t *p, float X, float Y) {
    /* slightly stretched along the grain for machine-made sheets */
    float c = p->gc, s = p->gs;
    float a = X * c + Y * s, b = -X * s + Y * c;
    float st = 1.f + 0.6f * (float)p->grain_str;
    float f = 1.f / (float)p->tooth_scale;
    return fbm(p->sd[1], a * f / st, b * f, 3, 0.5f) / (float)p->tn_std;
}
static float felt_raw(const paper_t *p, float X, float Y) {
    float f = 1.f / (float)p->tooth_scale;
    float x = X * f, y = Y * f;
    /* domain warp makes the cells organic, like knotted wool */
    float wx = x + 0.45f * gnoise(p->sd[2], x * 0.6f, y * 0.6f);
    float wy = y + 0.45f * gnoise(p->sd[3], x * 0.6f + 31.7f, y * 0.6f - 11.3f);
    float fx = floorf(wx), fy = floorf(wy);
    int32_t i = (int32_t)fx, j = (int32_t)fy;
    float lx = wx - fx, ly = wy - fy;
    /* pebbles: a Gaussian dome per jittered feature point, random size and
     * height, summed -> rounded hills with soft irregular valleys          */
    float hsum = 0.f;
    for (int dj = -1; dj <= 1; ++dj)
        for (int di = -1; di <= 1; ++di) {
            uint32_t h = hc(p->sd[4], i + di, j + dj);
            float qx = di + 0.1f + 0.8f * (float)(h & 0xffff) * (1.f / 65536.f) - lx;
            float qy = dj + 0.1f + 0.8f * (float)(h >> 16) * (1.f / 65536.f) - ly;
            uint32_t h2 = lb32(h ^ 0x51ed27u);
            float rad = 0.36f + 0.26f * u01(h2);
            float hgt = 0.5f + 0.8f * (float)(h2 & 0xff) * (1.f / 256.f);
            hsum += hgt * expf(-(qx * qx + qy * qy) / (rad * rad));
        }
    /* fine wool-hair impressions, strongest in the valleys */
    float hair = gnoise(p->sd[5], x * 3.1f, y * 3.1f);
    return hsum + 0.16f * hair * (1.3f - fminf(hsum, 1.f));
}
static inline float wire_raw(const paper_t *p, float X, float Y) {   /* rms ~0.5 */
    float c = p->wc, s = p->ws;
    float a = X * c + Y * s, b = -X * s + Y * c;
    float w = (float)(2.0 * M_PI / p->wire_pitch);
    float jit = 0.25f * gnoise(p->sd[6], X * 2.f, Y * 2.f);
    return cosf(a * w + jit) * cosf(b * w - jit);
}
static inline void laid_raw(const paper_t *p, float X, float Y, float *line, float *chain) {
    float c = p->gc, s = p->gs;
    float a = X * c + Y * s, b = -X * s + Y * c;
    float wob = 0.06f * gnoise(p->sd[7], a * 0.05f, b * 0.3f);
    float ph = (float)(2.0 * M_PI) * (b / (float)p->laid_spacing + wob);
    float l = 0.5f + 0.5f * cosf(ph); l *= l; l *= l;              /* narrow wires */
    float pc = (float)(2.0 * M_PI) * (a / (float)(25.0 * p->laid_spacing) + 0.3f * wob);
    float ch = 0.5f + 0.5f * cosf(pc); ch *= ch; ch *= ch; ch *= ch; ch *= ch;
    *line = l - 0.273f; *chain = ch - 0.10f;
}
static inline void orient_field(const paper_t *p, float X, float Y, float *th, float *a) {
    float f = (float)(1.0 / fmax(2.5 * p->fib_len, 1.5));
    float n1 = fbm(p->sd[8], X * f, Y * f, 2, 0.5f);
    float n2 = gnoise(p->sd[9], X * f * 0.7f, Y * f * 0.7f);
    *th = (float)p->grain + (float)(0.55 * (1.0 - 0.6 * p->grain_str)) * n1;
    float aa = (float)p->grain_str * (1.f + 0.45f * n2);
    *a = aa < 0.f ? 0.f : (aa > 0.95f ? 0.95f : aa);
}

/* ------------------------------------------------- accumulation buffers */
typedef struct {
    int w, h;                  /* rect size in px                      */
    double gx0, gy0;           /* rect origin, global px               */
    float *cov, *rel, *oc, *os, *alb, *spk;
} acc_t;

/* splat one straight fiber segment (px coords relative to the rect) */
static inline void splat_seg(acc_t *A, float ax, float ay, float bx, float by, float r,
                             float cw, float hw, float c2, float s2, float db, int capA, int capB) {
    float minx = fminf(ax, bx) - r, maxx = fmaxf(ax, bx) + r;
    float miny = fminf(ay, by) - r, maxy = fmaxf(ay, by) + r;
    int i0 = (int)floorf(minx - 0.5f), i1 = (int)ceilf(maxx - 0.5f);
    int j0 = (int)floorf(miny - 0.5f), j1 = (int)ceilf(maxy - 0.5f);
    if (i0 < 0) i0 = 0;
    if (j0 < 0) j0 = 0;
    if (i1 > A->w - 1) i1 = A->w - 1;
    if (j1 > A->h - 1) j1 = A->h - 1;
    if (i0 > i1 || j0 > j1) return;
    float dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    float inv = L2 > 1e-12f ? 1.f / L2 : 0.f, ir2 = 1.f / (r * r);
    float ccw = cw * c2, csw = cw * s2, cdb = cw * db;
    for (int j = j0; j <= j1; ++j) {
        float py = (float)j + 0.5f - ay;
        float *cov = A->cov + j * A->w, *rel = A->rel + j * A->w, *oc = A->oc + j * A->w;
        float *os = A->os + j * A->w, *alb = A->alb + j * A->w;
        for (int i = i0; i <= i1; ++i) {
            float qx = (float)i + 0.5f - ax;
            float t = (qx * dx + py * dy) * inv, d2;
            if (t < 0.f) { if (!capA) continue; d2 = qx * qx + py * py; }
            else if (t >= 1.f) { if (!capB) continue; float ex = qx - dx, ey = py - dy; d2 = ex * ex + ey * ey; }
            else { float ex = qx - t * dx, ey = py - t * dy; d2 = ex * ex + ey * ey; }
            float q = 1.f - d2 * ir2;
            if (q <= 0.f) continue;
            cov[i] += cw * q; rel[i] += hw * q; oc[i] += ccw * q; os[i] += csw * q; alb[i] += cdb * q;
        }
    }
}

/* walk and splat every fiber whose hash cell can reach the rect */
static inline float rtri(rng_t *r) {            /* triangular, unit variance */
    return (runi(r) + runi(r) - 1.0f) * 2.4494897f;
}
static void splat_fibers(const paper_t *p, acc_t *A) {
    const double px = p->px;
    const double X0 = A->gx0 * px, Y0 = A->gy0 * px;
    const double X1 = (A->gx0 + A->w) * px, Y1 = (A->gy0 + A->h) * px;
    const double rcx = 0.5 * (X0 + X1), rcy = 0.5 * (Y0 + Y1);
    const double rhx = 0.5 * (X1 - X0), rhy = 0.5 * (Y1 - Y0);
    const double cell = p->cell, reach = p->reach;
    int ci0 = (int)floor((X0 - reach) / cell), ci1 = (int)floor((X1 + reach) / cell);
    int cj0 = (int)floor((Y0 - reach) / cell), cj1 = (int)floor((Y1 + reach) / cell);
    const float ipx = (float)(1.0 / px);
    const float sinth = (float)p->sin_th, thmax = (float)p->th_max;
    const float sig_curl = (float)p->fib_curl;      /* rad / sqrt(mm) */
    const float Lmax = (float)p->Lmax, wmax = (float)p->wmax;
    for (int cj = cj0; cj <= cj1; ++cj)
        for (int ci = ci0; ci <= ci1; ++ci) {
            /* quick reject: no fiber of this cell can reach the rect */
            double ccx = (ci + 0.5) * cell, ccy = (cj + 0.5) * cell;
            if (fabs(ccx - rcx) > rhx + 0.5 * cell + 0.5 * Lmax + wmax ||
                fabs(ccy - rcy) > rhy + 0.5 * cell + 0.5 * Lmax + wmax) continue;
            uint32_t hcell = hc(p->sd[10], ci, cj);
            float lam = (float)p->lambda * fform_of(p, formation_n(p, (float)ccx, (float)ccy));
            int n = (int)floorf(lam + u01(hcell));
            if (n <= 0) continue;
            float th0, af;                         /* smooth field, per cell */
            orient_field(p, (float)ccx, (float)ccy, &th0, &af);
            float rho = af * (float)p->rho_gain; if (rho > 0.985f) rho = 0.985f;
            float kc = (1.f - rho) / (1.f + rho);
            for (int k = 0; k < n; ++k) {
                rng_t R = { ((uint64_t)hc(hcell, k, 0x2f1b) << 32) ^ hc(p->sd[11], ci ^ (k << 20), cj) ^ 0x9E3779B97F4A7C15ULL };
                rnext(&R);
                double cx = (ci + runi(&R)) * cell, cy = (cj + runi(&R)) * cell;
                float Lk = (float)p->fib_len * expf(0.45f * rgauss(&R) - 0.101f);
                if (Lk > Lmax) Lk = Lmax;
                if (Lk < 0.08f) Lk = 0.08f;
                float u = runi(&R);
                float phi = 2.f * atanf(kc * tanf((float)M_PI * (u - 0.5f) * 0.9999f));
                float th = th0 + 0.5f * phi;
                float cth = cosf(th), sth = sinf(th);
                /* conservative cull: oriented box of the bounded walk */
                float Lh = 0.5f * Lk;
                double ex = Lh * (fabsf(cth) + sinth * fabsf(sth)) + wmax;
                double ey = Lh * (fabsf(sth) + sinth * fabsf(cth)) + wmax;
                if (fabs(cx - rcx) > rhx + ex || fabs(cy - rcy) > rhy + ey) continue;
                float wk = (float)p->fib_w * expf(0.28f * rgauss(&R) - 0.039f);
                if (wk > wmax) wk = wmax;
                float vis = 0.35f + 0.65f * runi(&R);                  /* depth in the mat */
                float bk = 1.f + (float)p->fib_contrast * 0.55f * rgauss(&R);
                if (bk < 0.25f) bk = 0.25f;
                if (bk > 1.3f) bk = 1.3f;
                float kap = sig_curl * 0.8f * rtri(&R);                /* mean curvature, rad/mm */
                float tk = 0.75f + 0.5f * runi(&R);                    /* wall thickness factor */
                int nh = (int)ceilf(Lh / (float)p->seg_mm);
                if (nh < 1) nh = 1;
                if (nh > 24) nh = 24;
                float seg = Lh / nh;
                float wpx = wk * ipx, weff = sqrtf(wpx * wpx + 1.0f);
                float r = 0.5f * weff;
                float cw = 1.5f * vis * wpx / weff;
                float hw = vis * tk * wk * (wpx / weff);
                float db = bk - 1.f;
                float ssd = sig_curl * sqrtf(seg);
                float pk = (float)(0.05 + 0.25 * p->fib_curl) * seg;   /* kinks per segment */
                float seg_px = seg * ipx;
                for (int side = 0; side < 2; ++side) {
                    float c = side ? -cth : cth, s = side ? -sth : sth, dev = 0.f;
                    float x = (float)((cx - X0) * ipx), y = (float)((cy - Y0) * ipx);
                    float kk = side ? -kap : kap;
                    for (int m = 0; m < nh; ++m) {
                        uint64_t rb = rnext(&R);
                        float t1 = (float)(rb >> 52) * (1.f / 4096.f), t2 = (float)((rb >> 40) & 4095) * (1.f / 4096.f);
                        float d = kk * seg + ssd * (t1 + t2 - 1.f) * 2.4494897f;
                        float uk = (float)((rb >> 24) & 65535) * (1.f / 65536.f);
                        if (uk < pk) { float uk2 = uk / pk; d += (uk2 < 0.5f ? -1.f : 1.f) * (0.3f + uk2 * 0.5f); }
                        float nd = dev + d;
                        if (nd > thmax) nd = thmax;
                        if (nd < -thmax) nd = -thmax;
                        d = nd - dev; dev = nd;
                        float cd, sd;
                        if (fabsf(d) > 0.25f) { cd = cosf(d); sd = sinf(d); }
                        else { float d2 = d * d; cd = 1.f - 0.5f * d2; sd = d * (1.f - d2 * (1.f / 6.f)); }
                        float c1 = c * cd - s * sd, s1 = s * cd + c * sd;
                        float nrm = 1.f / sqrtf(c1 * c1 + s1 * s1);
                        c = c1 * nrm; s = s1 * nrm;
                        float nx = x + c * seg_px, ny = y + s * seg_px;
                        /* segment bbox test before the pixel loop */
                        float mnx = fminf(x, nx) - r - 1.f, mxx = fmaxf(x, nx) + r + 1.f;
                        float mny = fminf(y, ny) - r - 1.f, mxy = fmaxf(y, ny) + r + 1.f;
                        if (mxx >= 0.f && mny <= (float)A->h && mxy >= 0.f && mnx <= (float)A->w)
                            splat_seg(A, x, y, nx, ny, r, cw, hw, c * c - s * s, 2.f * c * s, db, 0, m == nh - 1);
                        x = nx; y = ny;
                    }
                }
            }
        }
}

/* specks (dirt, bark) and shives (unpulped fiber bundles): darkness into spk */
static void splat_specks(const paper_t *p, acc_t *A) {
    if (p->specks <= 0 && p->shives <= 0) return;
    const double px = p->px, cell = 2.0, reach = 1.2;
    const double X0 = A->gx0 * px, Y0 = A->gy0 * px;
    const double X1 = (A->gx0 + A->w) * px, Y1 = (A->gy0 + A->h) * px;
    int ci0 = (int)floor((X0 - reach) / cell), ci1 = (int)floor((X1 + reach) / cell);
    int cj0 = (int)floor((Y0 - reach) / cell), cj1 = (int)floor((Y1 + reach) / cell);
    const float ipx = (float)(1.0 / px);
    for (int cj = cj0; cj <= cj1; ++cj)
        for (int ci = ci0; ci <= ci1; ++ci) {
            uint32_t h = hc(p->sd[12], ci, cj);
            rng_t R = { ((uint64_t)h << 32) ^ hc(p->sd[13], cj, ci) ^ 0xD1B54A32D192ED03ULL };
            rnext(&R);
            double lam_s = p->specks * cell * cell / 100.0, lam_h = p->shives * cell * cell / 100.0;
            int ns = (int)floor(lam_s + runi(&R)), nsh = (int)floor(lam_h + runi(&R));
            for (int k = 0; k < ns + nsh; ++k) {
                int shive = k >= ns;
                float cx = (float)((ci + runi(&R)) * cell), cy = (float)((cj + runi(&R)) * cell);
                float ra, rb, ang, dark;
                if (!shive) {
                    ra = 0.018f * expf(0.55f * rgauss(&R)); if (ra > 0.2f) ra = 0.2f;
                    rb = ra * (0.45f + 0.55f * runi(&R));
                    ang = (float)M_PI * runi(&R);
                    dark = 0.35f + 0.6f * runi(&R);
                } else {
                    ra = 0.25f + 0.5f * runi(&R); rb = 0.018f + 0.03f * runi(&R);
                    ang = (float)p->grain + 0.35f * rgauss(&R);
                    dark = 0.25f + 0.35f * runi(&R);
                }
                float ax = (cx - (float)X0) * ipx, ay = (cy - (float)Y0) * ipx;
                float rap = ra * ipx, rbp = rb * ipx;
                float rae = sqrtf(rap * rap + 0.25f), rbe = sqrtf(rbp * rbp + 0.25f);
                float amp = dark * (rap * rbp) / (rae * rbe) * 1.6f;
                float ca = cosf(ang), sa = sinf(ang), ext = rae + 1.f;
                int i0 = (int)floorf(ax - ext), i1 = (int)ceilf(ax + ext);
                int j0 = (int)floorf(ay - ext), j1 = (int)ceilf(ay + ext);
                if (i0 < 0) i0 = 0;
                if (j0 < 0) j0 = 0;
                if (i1 > A->w - 1) i1 = A->w - 1;
                if (j1 > A->h - 1) j1 = A->h - 1;
                /* lumpy outline: a second lobe offset along the major axis */
                float lob = (runi(&R) - 0.5f) * rap;
                for (int j = j0; j <= j1; ++j)
                    for (int i = i0; i <= i1; ++i) {
                        float qx = (float)i + 0.5f - ax, qy = (float)j + 0.5f - ay;
                        float u = qx * ca + qy * sa, v = -qx * sa + qy * ca;
                        float q1 = 1.f - (u * u) / (rae * rae) - (v * v) / (rbe * rbe);
                        float u2 = u - lob;
                        float q2 = 1.f - (u2 * u2) / (rae * rae * 0.5f) - (v * v) / (rbe * rbe * 0.7f);
                        float q = fmaxf(q1, q2);
                        if (q <= 0.f) continue;
                        A->spk[j * A->w + i] += amp * fminf(1.f, 2.2f * q);
                    }
            }
        }
}

/* --------------------------------------------- the per-pixel composition */

static inline float height_u(const paper_t *p, float X, float Y, float rel, float fn, float *lineo, float *chaino, float *wireo) {
    float u = 0.f;
    if (p->w_fib > 0) u += (float)p->w_fib * (rel - (float)p->fr_mean) / (float)p->fr_std;
    if (p->w_tooth > 0) u += (float)p->w_tooth * tooth_n(p, X, Y);
    if (p->w_felt > 0) u += (float)p->w_felt * (felt_raw(p, X, Y) - (float)p->fe_mean) / (float)p->fe_std;
    (void)fn;
    float wv = 0.f;
    if (p->w_wire > 0) { wv = wire_raw(p, X, Y); u += (float)p->w_wire * wv * 2.0f; }
    if (wireo) *wireo = wv;
    float line = 0.f, chain = 0.f;
    if (p->laid > 0) {
        laid_raw(p, X, Y, &line, &chain);
        u -= (float)p->w_laid * (line * 2.6f + chain * 2.0f);
    }
    if (lineo) { *lineo = line; *chaino = chain; }
    u /= (float)p->wnorm;
    if (u > 0.f) u = (float)p->cal_c * tanhf(u / (float)p->cal_c);    /* calender */
    else u *= (float)(1.0 - 0.65 * p->coating);                       /* coating fills */
    return u;
}

/* full generation over a rect of global px (gx0,gy0,w,h) into out[f] (w*h each) */
static void gen_rect(const paper_t *p, int gx0, int gy0, int w, int h, float *const out[IW_P_NFIELDS]) {
    size_t n = (size_t)w * h;
    float *buf = calloc(6 * n, sizeof(float));
    acc_t A = { w, h, gx0, gy0, buf, buf + n, buf + 2 * n, buf + 3 * n, buf + 4 * n, buf + 5 * n };
    splat_fibers(p, &A);
    splat_specks(p, &A);
    const double px = p->px;
    const float cvis = (float)p->cov_mean;
    const float beta = 0.35f;
    const float wick = (float)p->wick;
    const float phi0 = (float)p->phi0, nu0 = 1.f - phi0;
    const float wum = (float)(p->fib_w * 1000.0);
    const float thick_um = (float)(p->thickness * 1000.0);
    /* smooth fields on a global 4-px lattice (bilinear): seamless, cheap.
     * 0 formation (unit rms), 1 sizing noise, 2-3 orientation tensor.     */
    enum { G = 4, NL = 4 };
    int lx0 = (int)floor((gx0 + 0.5) / G), ly0 = (int)floor((gy0 + 0.5) / G);
    int lx1 = (int)floor((gx0 + w - 0.5) / G) + 1, ly1 = (int)floor((gy0 + h - 0.5) / G) + 1;
    int lw = lx1 - lx0 + 1, lh = ly1 - ly0 + 1;
    int full = out[IW_P_FIBER] != NULL;
    float *lat = malloc(sizeof(float) * NL * lw * lh);
    for (int b = 0; b < lh; ++b)
        for (int a = 0; a < lw; ++a) {
            float LX = (float)((lx0 + a) * G * px), LY = (float)((ly0 + b) * G * px);
            float *l = lat + NL * (b * lw + a);
            l[0] = formation_n(p, LX, LY);
            if (full) {
                float th, af;
                orient_field(p, LX, LY, &th, &af);
                l[1] = gnoise(p->sd[14], LX * 1.7f, LY * 1.7f);
                l[2] = af * cosf(2.f * th); l[3] = af * sinf(2.f * th);
            } else l[1] = l[2] = l[3] = 0.f;
        }
    for (int j = 0; j < h; ++j)
        for (int i = 0; i < w; ++i) {
            size_t k = (size_t)j * w + i;
            float X = (float)((gx0 + i + 0.5) * px), Y = (float)((gy0 + j + 0.5) * px);
            float lv[NL];
            {
                double fx = (gx0 + i + 0.5) / G - lx0, fy = (gy0 + j + 0.5) / G - ly0;
                int a = (int)floor(fx), b = (int)floor(fy);
                float tx = (float)(fx - a), ty = (float)(fy - b);
                const float *l00 = lat + NL * (b * lw + a), *l10 = l00 + NL, *l01 = l00 + NL * lw, *l11 = l01 + NL;
                for (int q = 0; q < NL; ++q)
                    lv[q] = (l00[q] * (1 - tx) + l10[q] * tx) * (1 - ty) + (l01[q] * (1 - tx) + l11[q] * tx) * ty;
            }
            float fn = lv[0];
            float Ff = fform_of(p, fn);
            float cn = A.cov[k] / cvis;
            float line, chain, wv;
            float u = height_u(p, X, Y, A.rel[k], fn, &line, &chain, &wv);
            out[IW_P_HEIGHT][k] = (float)((u - p->h_mean) * p->h_scale);
            if (!out[IW_P_FIBER]) continue;
            float F = (1.f - beta) * Ff + beta * cn;
            if (p->laid > 0) F *= 1.f - (float)p->laid * (0.22f * (line + 0.273f) + 0.3f * (chain + 0.1f)) + (float)p->laid * 0.09f;
            if (p->wire > 0) F *= 1.f + 0.04f * (float)p->wire * wv;
            if (F < 0.05f) F = 0.05f;
            out[IW_P_FIBER][k] = F;
            /* orientation: smoothed field blended with the surface fibers */
            float oc = lv[2], os = lv[3];
            float cv = A.cov[k];
            if (cv > 1e-4f) {
                float g = wick * fminf(1.f, cv / cvis);
                float lc = A.oc[k] / cv, ls = A.os[k] / cv;
                oc = (1.f - g) * oc + g * lc; os = (1.f - g) * os + g * ls;
            }
            float am = sqrtf(oc * oc + os * os);
            if (am > 0.92f) { oc *= 0.92f / am; os *= 0.92f / am; }
            out[IW_P_ORIENT_C][k] = oc; out[IW_P_ORIENT_S][k] = os;
            /* sizing: size press loads the high spots, varies a little */
            float zs = (float)p->sizing * (1.f + 0.07f * lv[1] + 0.03f * u);
            out[IW_P_SIZING][k] = zs < 0.f ? 0.f : (zs > 1.f ? 1.f : zs);
            /* capillarity: porosity from local density, Kozeny pore radius */
            float nu = nu0 * sqrtf(F);
            float phi = 1.f - nu; if (phi < 0.05f) phi = 0.05f; if (phi > 0.95f) phi = 0.95f;
            float r = 0.075f * wum * phi / (1.f - phi);
            out[IW_P_AUX0][k] = r;
            float boost = 1.f + 0.7f * wick * (fminf(cn, 3.f) - 1.f);
            if (boost < 0.3f) boost = 0.3f;
            float S = (float)p->s0 * sqrtf(r / (float)p->r0) * (phi / phi0) * boost;
            out[IW_P_ABSORB][k] = S;
            out[IW_P_CAPACITY][k] = thick_um * (0.7f + 0.3f * F) * phi;
            /* albedo: KM of local grammage over the backing, fibers, specks */
            float g = F; if (g > (float)KM_GMAX) g = (float)KM_GMAX;
            float gi = g * (float)(KM_N / KM_GMAX);
            int ig = (int)gi; if (ig >= KM_N) ig = KM_N - 1;
            float fr = gi - ig;
            float km = p->km[ig] + (p->km[ig + 1] - p->km[ig]) * fr;
            float fib = 1.f + A.alb[k] / fmaxf(cv, 1.f);
            float spk = A.spk[k]; spk = spk > 0.95f ? 0.95f : spk;
            float al = (float)p->brightness * km * fib * (1.f - spk) * (float)(1.0 + 0.02 * p->coating);
            out[IW_P_ALBEDO][k] = al;
        }
    free(lat);
    free(buf);
}

/* ------------------------------------------------------------ set-up */
static double km_reflect(double sW, double ks, double Rg) {
    double a = 1.0 + ks, b = sqrt(a * a - 1.0);
    if (sW < 1e-6) return Rg;
    double ct = 1.0 / tanh(b * sW);
    return (1.0 - Rg * (a - b * ct)) / (a - Rg + b * ct);
}

static void calibrate(paper_t *p) {
    /* 1. noise components at scattered points over 400 mm */
    enum { NS = 3072 };
    double sfo = 0, sfo2 = 0, stn = 0, stn2 = 0, sfe = 0, sfe2 = 0;
    p->fo_std = 1; p->tn_std = 1; p->fe_mean = 0; p->fe_std = 1;
    for (int k = 0; k < NS; ++k) {
        float X = 400.f * u01(hc(0x1234567u, k, 1)) - 9000.f, Y = 400.f * u01(hc(0x1234567u, k, 2)) - 7000.f;
        double fo = formation_n(p, X, Y), tn = tooth_n(p, X, Y), fe = felt_raw(p, X, Y);
        sfo += fo; sfo2 += fo * fo; stn += tn; stn2 += tn * tn; sfe += fe; sfe2 += fe * fe;
    }
    p->fo_std = sqrt(fmax(sfo2 / NS - (sfo / NS) * (sfo / NS), 1e-12));
    p->tn_std = sqrt(fmax(stn2 / NS - (stn / NS) * (stn / NS), 1e-12));
    p->fe_mean = sfe / NS;
    p->fe_std = sqrt(fmax(sfe2 / NS - p->fe_mean * p->fe_mean, 1e-12));
    /* 2. fiber coverage and relief from two virtual rects */
    enum { CW = 48 };
    double sc = 0, sr = 0, sr2 = 0; int nn = 0;
    static const int vx[2] = { -150000, 90000 }, vy[2] = { -120000, 70000 };
    float *rel = malloc(sizeof(float) * 2 * CW * CW);
    for (int r = 0; r < 2; ++r) {
        float *buf = calloc(6 * CW * CW, sizeof(float));
        acc_t A = { CW, CW, vx[r], vy[r], buf, buf + CW * CW, buf + 2 * CW * CW, buf + 3 * CW * CW,
                    buf + 4 * CW * CW, buf + 5 * CW * CW };
        splat_fibers(p, &A);
        for (int k = 0; k < CW * CW; ++k) {
            sc += A.cov[k]; sr += A.rel[k]; sr2 += (double)A.rel[k] * A.rel[k];
            rel[nn++] = A.rel[k];
        }
        free(buf);
    }
    p->cov_mean = fmax(sc / nn, 1e-3);
    p->fr_mean = sr / nn;
    p->fr_std = sqrt(fmax(sr2 / nn - p->fr_mean * p->fr_mean, 1e-12));
    if (p->fr_std < 1e-6) p->fr_std = 1e-6;
    /* 3. the composed, calendered height: pair scattered samples with fiber samples */
    p->h_mean = 0; p->h_scale = 1;
    double su = 0, su2 = 0;
    for (int k = 0; k < NS; ++k) {
        float X = 400.f * u01(hc(0x7654321u, k, 1)) + 5000.f, Y = 400.f * u01(hc(0x7654321u, k, 2)) + 3000.f;
        float fn = formation_n(p, X, Y);
        float u = height_u(p, X, Y, rel[(k * 37) % nn], fn, NULL, NULL, NULL);
        su += u; su2 += (double)u * u;
    }
    free(rel);
    p->h_mean = su / NS;
    double sd = sqrt(fmax(su2 / NS - p->h_mean * p->h_mean, 1e-12));
    p->h_scale = p->tooth_h * 1000.0 / sd;
}

int iw_paper_set(iw_sim *s, const iw_kv *kv, int n) {
    paper_t *old = s->paper_priv;
    if (old) paper_free(old);
    paper_t *p = calloc(1, sizeof *p);
    p->tooth = iw_kv_get(kv, n, "tooth", 0.5);
    p->tooth_h = iw_kv_get(kv, n, "tooth_height", 0.006);
    p->tooth_scale = fmax(iw_kv_get(kv, n, "tooth_scale", 0.25), 0.01);
    p->grain = iw_kv_get(kv, n, "grain", 0.0);
    p->grain_str = iw_clamp(iw_kv_get(kv, n, "grain_strength", 0.3), 0, 0.95);
    p->fib_len = iw_clamp(iw_kv_get(kv, n, "fiber_length", 1.2), 0.1, 30);
    p->fib_w = iw_clamp(iw_kv_get(kv, n, "fiber_width", 0.025), 0.005, 0.1);
    p->fib_density = iw_clamp(iw_kv_get(kv, n, "fiber_density", 1.0), 0.05, 3);
    p->fib_curl = iw_clamp(iw_kv_get(kv, n, "fiber_curl", 0.35), 0, 1.5);
    p->fib_contrast = iw_clamp(iw_kv_get(kv, n, "fiber_contrast", 0.05), 0, 1);
    p->wick = iw_clamp(iw_kv_get(kv, n, "fiber_wicking", 0.4), 0, 1);
    p->formation = iw_clamp(iw_kv_get(kv, n, "formation", 0.3), 0, 1);
    p->sizing = iw_clamp(iw_kv_get(kv, n, "sizing", 0.7), 0, 1);
    p->absorbency = iw_kv_get(kv, n, "absorbency", 1.0);
    p->sorptivity = iw_kv_get(kv, n, "sorptivity", 8.0);
    p->weight = fmax(iw_kv_get(kv, n, "weight", 120), 5);
    p->thickness = fmax(iw_kv_get(kv, n, "thickness", 0.15), 0.01);
    p->porosity = iw_clamp(iw_kv_get(kv, n, "porosity", 0.5), 0.05, 0.95);
    p->tone[0] = iw_kv_get(kv, n, "tone_r", 0.905);
    p->tone[1] = iw_kv_get(kv, n, "tone_g", 0.879);
    p->tone[2] = iw_kv_get(kv, n, "tone_b", 0.823);
    p->brightness = iw_kv_get(kv, n, "brightness", 1.0);
    p->specks = fmax(iw_kv_get(kv, n, "specks", 0.0), 0);
    p->shives = fmax(iw_kv_get(kv, n, "shives", 0.0), 0);
    p->laid = iw_clamp(iw_kv_get(kv, n, "laid", 0.0), 0, 1);
    p->laid_spacing = fmax(iw_kv_get(kv, n, "laid_spacing", 1.0), 0.1);
    p->coating = iw_clamp(iw_kv_get(kv, n, "coating", 0.0), 0, 1);
    p->calender = iw_clamp(iw_kv_get(kv, n, "calender", 0.3), 0, 1);
    p->felt = iw_clamp(iw_kv_get(kv, n, "felt", 0.0), 0, 1);
    p->wire = iw_clamp(iw_kv_get(kv, n, "wire", 0.0), 0, 1);
    p->wire_pitch = fmax(iw_kv_get(kv, n, "wire_pitch", 0.35), 0.05);
    p->scatter = fmax(iw_kv_get(kv, n, "scatter", 45.0), 1);
    p->backing = iw_clamp(iw_kv_get(kv, n, "backing", 0.75), 0, 1);
    p->seed = iw_hash64(iw_sim_seed(s) ^ (uint64_t)iw_kv_get(kv, n, "seed", 0) * 0x9E3779B97F4A7C15ULL);
    for (int k = 0; k < 16; ++k) p->sd[k] = (uint32_t)(iw_hash64(p->seed + 0x1000u * (k + 1)) >> 17);

    p->px = iw_sim_px_mm(s);
    p->gc = (float)cos(p->grain); p->gs = (float)sin(p->grain);
    p->wc = (float)cos(p->grain + 0.7854); p->ws = (float)sin(p->grain + 0.7854);
    /* fiber population: coverage c_vis of the visible surface layer */
    p->c_vis = 1.7 * p->fib_density;
    p->Lmax = 2.6 * p->fib_len;
    p->wmax = 2.0 * p->fib_w;
    p->cell = fmax(0.5 * p->fib_len, 0.3);
    double n_mm2 = p->c_vis / (p->fib_len * p->fib_w);
    p->lambda = n_mm2 * p->cell * p->cell;
    p->reach = 0.5 * p->Lmax + p->wmax + 2.0 * p->px;
    p->th_max = iw_clamp(0.45 + 1.1 * p->fib_curl, 0.3, 1.45);
    p->sin_th = sin(p->th_max);
    p->seg_mm = fmax(fmax(0.08, 3.2 * p->px), p->fib_len / 40.0);
    p->fib_curl = p->fib_curl * 0.9;                 /* rad/sqrt(mm) of the walk */
    {   /* loss of alignment from curl: E cos 2(dev) over the half length */
        double sg2 = p->fib_curl * p->fib_curl, Lh = 0.5 * p->fib_len;
        double x = 2.0 * sg2 * Lh;
        double f = x > 1e-6 ? (1.0 - exp(-x)) / x : 1.0;
        p->rho_gain = 1.0 / fmax(f, 0.3);
    }
    p->floc = iw_clamp(1.6 * p->fib_len, 0.6, 7.0);
    /* relief recipe */
    p->w_fib = 1.0 - 0.75 * p->tooth;
    p->w_tooth = p->tooth * (1.0 - p->felt);
    p->w_felt = 1.6 * p->tooth * p->felt;
    p->w_form = 0.0;                       /* formation relief: negligible */
    p->w_wire = 0.8 * p->wire;
    p->w_laid = 0.9 * p->laid;
    p->wnorm = sqrt(p->w_fib * p->w_fib + p->w_tooth * p->w_tooth + p->w_felt * p->w_felt +
                    p->w_form * p->w_form + p->w_wire * p->w_wire + p->w_laid * p->w_laid);
    if (p->wnorm < 1e-6) p->wnorm = 1;
    p->cal_c = fmax(2.2 - 1.9 * p->calender, 0.3);
    /* capillarity nominal values */
    p->phi0 = p->porosity;
    p->r0 = 0.075 * p->fib_w * 1000.0 * p->phi0 / (1.0 - p->phi0);
    p->s0 = p->sorptivity * p->absorbency;
    /* Kubelka-Munk LUT: relative reflectance vs local grammage factor */
    {
        double sW = p->scatter * p->weight * 1e-3;           /* m2/kg * kg/m2 */
        double Rinf = 0.90, ks = (1 - Rinf) * (1 - Rinf) / (2 * Rinf);
        double Rg = p->backing * 0.92;
        double Rm = km_reflect(sW, ks, Rg);
        for (int k = 0; k <= KM_N; ++k) {
            double g = KM_GMAX * k / KM_N;
            p->km[k] = (float)(km_reflect(sW * g, ks, Rg) / Rm);
        }
    }
    calibrate(p);
    /* ring cache */
    p->ntx = s->ntx; p->nty = s->nty;
    p->ring = calloc((size_t)p->ntx * p->nty * RING_N, sizeof(float));
    p->ring_ok = calloc((size_t)p->ntx * p->nty, 1);
    s->paper_priv = p; s->paper_free = paper_free;
    return 1;
}

/* ------------------------------------------------------- tile entry points */
#define BW (IW_TILE + 2)

void iw_paper_generate_tile(iw_sim *s, iw_tile *t) {
    paper_t *p = s->paper_priv;
    if (!p) {                                     /* no iw_paper_set: defaults */
        #pragma omp critical(iw_paper_lazy_init)
        {
            if (!s->paper_priv) { iw_kv none = { NULL, 0 }; iw_paper_set(s, &none, 0); }
        }
        p = s->paper_priv;
    }
    float *buf = malloc(sizeof(float) * IW_P_NFIELDS * BW * BW);
    float *out[IW_P_NFIELDS];
    for (int f = 0; f < IW_P_NFIELDS; ++f) out[f] = buf + (size_t)f * BW * BW;
    int gx0 = t->tx * IW_TILE - 1, gy0 = t->ty * IW_TILE - 1;
    gen_rect(p, gx0, gy0, BW, BW, out);
    for (int f = 0; f < IW_P_NFIELDS; ++f) {
        float *dst = IW_PF(t, f);
        for (int j = 0; j < IW_TILE; ++j)
            memcpy(dst + j * IW_TILE, out[f] + (j + 1) * BW + 1, sizeof(float) * IW_TILE);
    }
    if (p->ring && t->tx >= 0 && t->ty >= 0 && t->tx < p->ntx && t->ty < p->nty) {
        size_t ti = (size_t)t->ty * p->ntx + t->tx;
        float *rg = p->ring + ti * RING_N, *H = out[IW_P_HEIGHT];
        for (int i = 0; i < BW; ++i) { rg[i] = H[i]; rg[BW + i] = H[(BW - 1) * BW + i]; }
        for (int j = 0; j < IW_TILE; ++j) {
            rg[2 * BW + j] = H[(j + 1) * BW];
            rg[2 * BW + IW_TILE + j] = H[(j + 1) * BW + BW - 1];
        }
        p->ring_ok[ti] = 1;
    }
    free(buf);
}

void iw_paper_appearance_tile(iw_sim *s, iw_tile *t, const double L[3], float *rgb) {
    paper_t *p = s->paper_priv;
    double tone[3] = { 0.905, 0.879, 0.823 }, bright = 1.0, coat = 0.0;
    if (p) { memcpy(tone, p->tone, sizeof tone); bright = p->brightness; coat = p->coating; }
    const float *H = IW_PF(t, IW_P_HEIGHT), *Al = IW_PF(t, IW_P_ALBEDO);
    float Hh[BW * BW];
    for (int j = 0; j < IW_TILE; ++j)
        memcpy(Hh + (j + 1) * BW + 1, H + j * IW_TILE, sizeof(float) * IW_TILE);
    size_t ti = (size_t)t->ty * (p ? p->ntx : 0) + t->tx;
    if (p && p->ring && t->tx >= 0 && t->ty >= 0 && t->tx < p->ntx && t->ty < p->nty && p->ring_ok[ti]) {
        const float *rg = p->ring + ti * RING_N;
        for (int i = 0; i < BW; ++i) { Hh[i] = rg[i]; Hh[(BW - 1) * BW + i] = rg[BW + i]; }
        for (int j = 0; j < IW_TILE; ++j) {
            Hh[(j + 1) * BW] = rg[2 * BW + j];
            Hh[(j + 1) * BW + BW - 1] = rg[2 * BW + IW_TILE + j];
        }
    } else {                                      /* fallback: clamp to edge */
        for (int j = 1; j <= IW_TILE; ++j) { Hh[j * BW] = Hh[j * BW + 1]; Hh[j * BW + BW - 1] = Hh[j * BW + BW - 2]; }
        memcpy(Hh, Hh + BW, sizeof(float) * BW);
        memcpy(Hh + (BW - 1) * BW, Hh + (BW - 2) * BW, sizeof(float) * BW);
    }
    const float pum = (float)(iw_sim_px_mm(s) * 1000.0);
    const float i2p = 1.f / (2.f * pum), ip2 = 1.f / (pum * pum);
    const float Lx = (float)L[0], Ly = (float)L[1], Lz = (float)(L[2] > 0.05 ? L[2] : 0.05);
    /* cavity scale: curvature over a ~50 um neighbourhood */
    const float cav = 0.06f * 2500.f / (1.f + (float)coat);
    for (int j = 0; j < IW_TILE; ++j)
        for (int i = 0; i < IW_TILE; ++i) {
            int c = (j + 1) * BW + (i + 1);
            float gx = (Hh[c + 1] - Hh[c - 1]) * i2p, gy = (Hh[c + BW] - Hh[c - BW]) * i2p;
            float lap = (Hh[c + 1] + Hh[c - 1] + Hh[c + BW] + Hh[c - BW] - 4.f * Hh[c]) * ip2;
            float nz = 1.f / sqrtf(1.f + gx * gx + gy * gy);
            float ndl = (-gx * Lx - gy * Ly + Lz) * nz;
            if (ndl < 0.f) ndl = 0.f;
            float lam = ndl / Lz;
            lam = 1.f + 0.88f * (lam - 1.f);           /* rough diffuse, multiple scattering */
            float ao = 1.f - cav * lap * 0.01f;        /* valleys (lap>0) darker, crests brighter */
            if (ao < 0.85f) ao = 0.85f;
            if (ao > 1.04f) ao = 1.04f;
            float a = Al[j * IW_TILE + i];
            float rel = a / (float)bright;
            /* darker matter (specks, shives, mechanical fibers) is warm brown */
            float tr = rel < 1.f ? rel : 1.f;
            float wg = powf(tr, 0.13f), wb = powf(tr, 0.38f);
            int li = j * IW_TILE + i;
            float sh = lam * ao * a;
            rgb[3 * li + 0] = (float)tone[0] * sh;
            rgb[3 * li + 1] = (float)tone[1] * sh * wg;
            rgb[3 * li + 2] = (float)tone[2] * sh * wb;
        }
}
