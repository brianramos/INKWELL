/* iw_optics.c -- optical density of the ink layer. OWNER: Team C.
 *
 * OD per pixel = saturate( surface colorant * efficiency + in-sheet colorant * eta_in )
 *   surface: settled pigment (dry-down: matte binders scatter, efficiency < 1)
 *            + colorant still in the wet film (index-matched: full strength, darker)
 *   in-sheet: stain + mobile colorant, seen through the fibers above it
 *            (eta_in ~0.7, less where fibers are dense)
 *   saturation: soft-min against the ink's optical_density (glossy surfaces
 *            reach it; the scanner's 45/0 geometry excludes specular)
 *   iron-gall: OD grows by age_darken and the tint shifts to age_tint with
 *            1 - exp(-(t - TDEP)/age_tau)
 *   wet paper: index matching in soaked pores darkens bare paper slightly.
 * Sheen: Blinn lobe of the wet film's free surface (h + paper relief) toward
 * the scanner's half vector -> glints on puddle rims; a faint dry gloss on
 * tooth slopes for glossy binders (shellac, acrylic).                       */
#include "iw_internal.h"

enum { X_E = 0, X_EABS, X_MOB, X_HPIN, X_SFAC, X_SSENS, X_SOLID, X_DP, X_KSET, X_KADS,
       X_TCURE, X_GLOSS, X_DARK, X_PIG, X_DYE, X_WICK };

void iw__fluid_render_catchup(iw_sim *s, iw_tile *t);   /* iw_fluid.c (Team C) */

static inline double satd(double raw, double dmax) {
    if (raw <= 0) return 0;
    double r = raw / dmax;
    return raw / cbrt(1.0 + r * r * r);
}

/* Density adds along the optical path. Saturation, cure age and colour
 * belong to each deposited layer. Wet-paper darkening is applied only once. */
static inline void underpainting(const iw_sim *s, const iw_coats *v, int i,
                                 double now, double eta, float *od) {
    if (!v) return;
    for (uint32_t j = v->head[i]; j; ) {
        const iw_coat *a = &v->data[j-1];
        const iw_ink *k = &s->inks[a->id];
        double age = k->age_tau > 0 ? -expm1(-fmax(0.,now - a->dry) / k->age_tau) : 0.;
        double raw = a->surface * (0.84 + 0.16 * k->extra[X_GLOSS]) + a->stain * eta;
        double d = satd(raw * (1. + k->extra[X_DARK] * age), k->optical_density);
        for (int c=0; c<3; c++)
            od[c] += (float)(d * (k->tint[c] + (k->age_tint[c] - k->tint[c]) * age));
        j = a->prev;
    }
}

void iw_ink_optics_tile(iw_sim *s, iw_tile *t, float *od, float *sheen) {
    iw__fluid_render_catchup(s, t);          /* lazy tiles: closed-form drying to now */
    float *Fp = IW_WF(t, IW_W_FILM_PIG), *Fd = IW_WF(t, IW_W_FILM_DYE), *Fm = IW_WF(t, IW_W_FILM);
    float *Dp = IW_WF(t, IW_W_DEP_PIG), *St = IW_WF(t, IW_W_STAIN), *Ap = IW_WF(t, IW_W_ABS_PIG);
    float *Ad = IW_WF(t, IW_W_ABS_DYE), *Ik = IW_WF(t, IW_W_INK), *Td = IW_WF(t, IW_W_TDEP);
    float *A = IW_WF(t, IW_W_ABS), *B = IW_WF(t, IW_W_BINDER);
    const float *Hp = IW_PF(t, IW_P_HEIGHT), *Cp = IW_PF(t, IW_P_CAPACITY), *Fb = IW_PF(t, IW_P_FIBER);
    const iw_coats *v = iw_coats_at(s,t);
    double now = iw_sim_time(s);
    double el = (t->flags & IW_TF_ACTIVE) ? 0.0 : s->t_fluid - t->t_last;
    double pxum = iw_sim_px_mm(s) * 1000.0;
    /* scanner light (core default) and view (+z): half vector */
    double L[3] = {-0.35, -0.35, 0.87}, Hv[3] = {L[0], L[1], L[2] + 1.0};
    double hn = sqrt(Hv[0] * Hv[0] + Hv[1] * Hv[1] + Hv[2] * Hv[2]);
    for (int c = 0; c < 3; ++c) Hv[c] /= hn;
    for (int j = 0; j < IW_TILE; ++j)
        for (int i = 0; i < IW_TILE; ++i) {
            int li = j * IW_TILE + i;
            int id = (int)Ik[li];
            const iw_ink *k = (id >= 0 && id < s->ninks) ? &s->inks[id] : NULL;
            double surf = Dp[li], film = Fp[li] + Fd[li], in = St[li] + Ap[li] + Ad[li];
            double C = Cp[li] > 1 ? Cp[li] : 1;
            double a_eff = A[li];
            if (el > 0 && a_eff > 0 && Fm[li] <= 1e-4f) {        /* pores keep drying */
                double E = k ? k->extra[X_EABS] : 0.2;
                double r = sqrt(a_eff) - E * el / (2.0 * sqrt(C));
                a_eff = r > 0 ? r * r : 0;
            }
            double wetp = 0.06 * iw_clamp(a_eff / C, 0, 1);
            double eta = iw_clamp(0.72 * (1.0 - 0.3 * (Fb[li] - 1.0)), 0.45, 0.9);
            if (!k) {
                for (int c = 0; c < 3; ++c) od[3 * i + 3 * j * IW_TILE + c] = (float)wetp;
                underpainting(s,v,li,now,eta,od+3*li);
                sheen[li] = 0;
                continue;
            }
            const double *X = k->extra;
            double gloss = X[X_GLOSS];
            double eff_dry = 0.84 + 0.16 * gloss;
            double eta_in = eta;
            double raw = surf * eff_dry + film * 1.0 + in * eta_in;
            double tint[3] = {k->tint[0], k->tint[1], k->tint[2]};
            if (k->age_tau > 0) {
                double age = 1.0 - exp(-fmax(0.0, now - Td[li]) / k->age_tau);
                raw *= 1.0 + X[X_DARK] * age;
                for (int c = 0; c < 3; ++c) tint[c] += (k->age_tint[c] - tint[c]) * age;
            }
            double dmax = k->optical_density * (Fm[li] > 0.5f ? 1.06 : 1.0);
            double d = satd(raw, dmax);
            for (int c = 0; c < 3; ++c) od[3 * li + c] = (float)(d * tint[c] + wetp);
            underpainting(s,v,li,now,eta,od+3*li);
            /* sheen */
            double sh = 0;
            int i1 = i < IW_TILE - 1 ? i + 1 : i, i0 = i > 0 ? i - 1 : i;
            int j1 = j < IW_TILE - 1 ? j + 1 : j, j0 = j > 0 ? j - 1 : j;
            if (Fm[li] > 0.3f) {
                double e10 = Fm[j * IW_TILE + i1] + Hp[j * IW_TILE + i1], e00 = Fm[j * IW_TILE + i0] + Hp[j * IW_TILE + i0];
                double e01 = Fm[j1 * IW_TILE + i] + Hp[j1 * IW_TILE + i], e0m = Fm[j0 * IW_TILE + i] + Hp[j0 * IW_TILE + i];
                double gx = (e10 - e00) / ((i1 - i0) * pxum), gy = (e01 - e0m) / ((j1 - j0) * pxum);
                double nx = -gx, ny = -gy, nz = 1.0, nn = sqrt(nx * nx + ny * ny + nz * nz);
                double ndh = (nx * Hv[0] + ny * Hv[1] + nz * Hv[2]) / nn;
                double lobe = pow(fmax(0.0, ndh), 400.0);
                double wet = iw_clamp(Fm[li] / 3.0, 0, 1);
                sh = wet * (0.06 + 0.94 * lobe);
            } else if (B[li] > 0.05f && gloss > 0.3) {
                double gx = (Hp[j * IW_TILE + i1] - Hp[j * IW_TILE + i0]) / ((i1 - i0) * pxum);
                double gy = (Hp[j1 * IW_TILE + i] - Hp[j0 * IW_TILE + i]) / ((j1 - j0) * pxum);
                double nx = -gx, ny = -gy, nz = 1.0, nn = sqrt(nx * nx + ny * ny + nz * nz);
                double ndh = (nx * Hv[0] + ny * Hv[1] + nz * Hv[2]) / nn;
                double cov = iw_clamp(B[li] / 1.5, 0, 1);
                sh = 0.12 * gloss * cov * pow(fmax(0.0, ndh), 60.0);
            }
            sheen[li] = (float)iw_clamp(sh, 0, 1);
        }
}
