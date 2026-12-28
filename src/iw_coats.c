/* Release Two. Dry coats are immobile. The upper, still wet mixture continues
 * to use the existing conservative flux solver. Each tile owns its own arena.
 * One-based indices survive a realloc; no pointer escapes the tile update. */
#include "iw_internal.h"

static void failed(iw_sim *s) {
    #pragma omp atomic write
    s->coat_error = 1;
}
int iw_sim_coat_error(const iw_sim *s) { return s->coat_error; }

static void charge(iw_sim *s, size_t bytes) {
    #pragma omp atomic update
    s->mem += bytes;
}

int iw_coat_store(iw_sim *s, const iw_tile *t, int i, int id, double surface,
                  double stain, double binder, double dry) {
    if (id < 0 || id >= s->ninks || surface + stain <= 0) return 0;
    iw_coats **slot = &s->coats[(size_t)t->ty * s->ntx + t->tx];
    iw_coats *v = *slot;
    if (!v) {
        v = calloc(1, sizeof *v);
        if (!v) { failed(s); return 0; }
        *slot = v;
        charge(s, sizeof *v);
    }
    if (v->used == v->cap) {
        size_t n = v->cap ? (size_t)v->cap + v->cap / 2 : 128;
        if (n > UINT32_MAX || n > SIZE_MAX / sizeof(iw_coat)) { failed(s); return 0; }
        iw_coat *newbuf = realloc(v->data, n * sizeof *newbuf);
        if (!newbuf) { failed(s); return 0; }
        v->data = newbuf;
        charge(s, (n - v->cap) * sizeof *newbuf);
        v->cap = (uint32_t)n;
    }
    v->data[v->used] = (iw_coat){.surface=surface, .stain=stain, .binder=binder,
        .dry=dry, .id=id, .prev=v->head[i]};
    v->head[i] = ++v->used;
    return 1;
}

/* Return a dose-dependent fraction to the moving film. The accessibility
 * of buried coats falls with binder thickness. Keep the cured fraction in
 * place even if the wet brush deposits many small dabs. The dose integral
 * prevents stamp count from multiplying the soluble fraction. */
double iw_coat_lift(iw_sim *s, const iw_tile *t, int i, double now, double dose, double contact,
                    double *pig, double *dye) {
    iw_coats *v = iw_coats_at(s,t);
    if (!v || !v->head[i] || dose <= 0) return 0;
    double sum = 0;
    for (uint32_t j = v->head[i]; j && dose > 1e-7; ) {
        iw_coat *c = &v->data[j-1];
        const iw_ink *k = &s->inks[c->id];
        double cure = -expm1(-fmax(0.,now - c->dry) / k->extra[IW_X_CURE]);
        double lock = k->waterfast * cure;
        double old = c->dose;
        /* Surface pigment responds to the solvent dose. Dissolving a dye
         * also takes time. Limit the dye contribution by the duration of
         * contact. Both terms scale linearly if one dab is subdivided.
         * The 6 ms per unit dose is an uncalibrated model parameter. */
        double effective = dose;
        if (k->dye_fraction > 0) {
            double t = fmax(0.,contact);
            double dye_dose = dose * t / (t + 0.006 * dose);
            effective += k->dye_fraction * (dye_dose - dose);
        }
        double newdose = fmin(40., old + effective);
        double avail = (1. - lock) * exp(-old);
        double f = avail * (-expm1(old - newdose)) / fmax(1e-15, lock + avail);
        double a = c->surface * f;
        /* Adsorbed colour is harder to extract than loose surface colour. */
        double b = c->stain * f * (0.12 + 0.63 * k->dye_fraction);
        c->surface -= (float)a; c->stain -= (float)b; c->dose = (float)newdose;
        *dye += (a + b) * k->dye_fraction;
        *pig += (a + b) * (1.0 - k->dye_fraction);
        sum += a + b;
        dose *= exp(-0.9 * c->binder);
        j = c->prev;
    }
    return sum;
}

/* Public field samples include material beneath the active film. Internal
 * fluid gathers read the active tile arrays directly. */
float iw_coat_sum(const iw_coats *v, int i, int field) {
    float x = 0;
    for (uint32_t j = v->head[i]; j; ) {
        const iw_coat *c = &v->data[j-1];
        x += field == IW_W_DEP_PIG ? c->surface : field == IW_W_STAIN ? c->stain : c->binder;
        j = c->prev;
    }
    return x;
}
