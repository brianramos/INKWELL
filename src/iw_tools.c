/* iw_tools.c -- tool registry + the stub round-footprint tool.
 * OWNER: core. Teams D/E replace the stub inside their own files; this file
 * only lists vtables (already registered for every NIB tool type).        */
#include "iw_internal.h"

extern const iw_tool_vt iw_vt_pointed_nib, iw_vt_broad_nib, iw_vt_quill, iw_vt_technical_pen; /* D */
extern const iw_tool_vt iw_vt_brush, iw_vt_felt, iw_vt_rollerball, iw_vt_ballpoint;            /* E */

static const iw_tool_vt *REG[] = {
    &iw_vt_pointed_nib, &iw_vt_broad_nib, &iw_vt_quill, &iw_vt_technical_pen,
    &iw_vt_brush, &iw_vt_felt, &iw_vt_rollerball, &iw_vt_ballpoint,
};
#define NREG ((int)(sizeof REG / sizeof REG[0]))

const iw_tool_vt *iw_tool_vt_find(const char *name) {
    for (int i = 0; i < NREG; ++i) if (strcmp(REG[i]->type_name, name) == 0) return REG[i];
    return NULL;
}
int iw_tool_types(const char **names, int cap) {
    for (int i = 0; i < NREG && i < cap; ++i) names[i] = REG[i]->type_name;
    return NREG;
}
iw_tool *iw_tool_create(iw_sim *s, const char *type_name, const iw_kv *kv, int n) {
    const iw_tool_vt *vt = iw_tool_vt_find(type_name);
    if (!vt || s->ntools >= IW_MAX_TOOLS) return NULL;
    void *st = vt->create(s, kv, n);
    if (!st) return NULL;
    iw_tool *t = calloc(1, sizeof *t);
    t->vt = vt; t->st = st; t->id = s->ntools;
    snprintf(t->type, sizeof t->type, "%s", type_name);
    s->tools[s->ntools++] = t;
    return t;
}
void iw_tool_destroy(iw_tool *t) { if (t) { t->vt->destroy(t->st); free(t); } }
void iw_tool_load(iw_tool *t, iw_sim *s, int ink_id, double depth, double dwell, double wipe) {
    const iw_ink *ink = iw_ink_get(s, ink_id);
    if (ink) t->vt->load(t->st, s, ink, depth, dwell, wipe);
}
int iw_tool_query(iw_tool *t, const char *key, double *out) { return t->vt->query(t->st, key, out); }
void iw_tool_wipe(iw_tool *t, iw_sim *s, double amount) {
    if (t && t->vt->wipe) t->vt->wipe(t->st, s, iw_clamp(amount, 0, 1));
}

/* ------------------------------------------------------------- stub tool
 * Round footprint of radius r = r0 + flex*F (mm), time-based flow
 * q (uL/s) limited by the reservoir (uL). Lifted when F<=0 and z>0.     */
typedef struct {
    double r0, flex, q, reservoir, capacity, F_ref;
    int ink_id;
} stub_t;

void *iw_stub_create(iw_sim *s, const iw_kv *kv, int n) {
    (void)s;
    stub_t *t = calloc(1, sizeof *t);
    double r = iw_kv_get(kv, n, "stub_radius", -1);
    const char *keys[] = {"tip_radius", "ball_diameter", "tube_diameter", "tip_diameter",
                          "width", "opening_width", "diameter"};
    double half[] = {1, .5, .5, .5, .5, .5, .25};
    for (int k = 0; r < 0 && k < 7; ++k) { double v = iw_kv_get(kv, n, keys[k], -1); if (v > 0) r = v * half[k]; }
    t->r0 = r > 0 ? r : 0.2;
    t->flex = iw_kv_get(kv, n, "stub_flex", 0.0);
    t->q = iw_kv_get(kv, n, "stub_flow", 0.15);
    t->capacity = iw_kv_get(kv, n, "reservoir", 20.0);
    t->F_ref = iw_kv_get(kv, n, "stub_F_ref", 0.3);
    t->reservoir = 0; t->ink_id = -1;
    return t;
}
void iw_stub_destroy(void *st) { free(st); }
void iw_stub_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe) {
    (void)s; (void)depth; (void)dwell;
    stub_t *t = st; t->ink_id = ink->id; t->reservoir = t->capacity * (1.0 - 0.5 * wipe);
}
void iw_stub_pen_down(void *st, iw_sim *s, const iw_sample *s0) { (void)st; (void)s; (void)s0; }
int iw_stub_footprint(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur, double dt, iw_footprint *fp) {
    (void)prev;
    stub_t *t = st;
    if (t->ink_id < 0 || dt <= 0) return 0;
    double F = cur->F >= 0 ? cur->F : (cur->z <= 0 ? -cur->z * 50.0 : 0.0);
    if (F <= 0) return 0;
    double r_mm = t->r0 + t->flex * F;
    double px = s->px_mm, r = r_mm / px;
    double cx = cur->x / px, cy = cur->y / px;
    int x0 = (int)floor(cx - r - 2), y0 = (int)floor(cy - r - 2);
    int w = (int)ceil(2 * r + 4), h = w;
    iw_fp_begin(fp, x0, y0, w, h);
    iw_fp_ellipse(fp, 1, cx, cy, r, r, 0, F / (M_PI * r_mm * r_mm)); /* MPa */
    iw_fp_ellipse(fp, 0, cx, cy, r, r, 0, 1.0);
    double area = iw_fp_sum(fp, 0);
    if (area <= 0) return 0;
    double vol = fmin(t->q * dt * fmin(1.0, F / t->F_ref), t->reservoir);     /* uL */
    t->reservoir -= vol;
    /* uL spread over 'area' pixels of px^2 mm^2 each -> mm -> um */
    iw_fp_scale(fp, 0, vol / (area * px * px) * 1000.0);
    fp->ink_id = t->ink_id;
    return 1;
}
void iw_stub_after(void *st, iw_sim *s, const iw_footprint *fp, double picked) { (void)st; (void)s; (void)fp; (void)picked; }
void iw_stub_pen_up(void *st, iw_sim *s, const iw_sample *s1) { (void)st; (void)s; (void)s1; }
void iw_stub_idle(void *st, iw_sim *s, double dt) { (void)st; (void)s; (void)dt; }
int iw_stub_query(void *st, const char *key, double *out) {
    stub_t *t = st;
    if (!strcmp(key, "reservoir")) { *out = t->reservoir; return 1; }
    if (!strcmp(key, "radius")) { *out = t->r0; return 1; }
    return 0;
}
