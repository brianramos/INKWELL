/* iw_internal.h -- core-private definitions shared by all C modules.
 * OWNER: core. Teams may read; only append fields at the marked places. */
#ifndef IW_INTERNAL_H
#define IW_INTERNAL_H
#include "inkwell.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

#define IW_MAX_INKS  64
#define IW_MAX_TOOLS 256
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

enum { IW_X_CURE = 10 };
typedef struct {
    float surface, stain, binder, dry, dose;
    int id;
    uint32_t prev;
} iw_coat;
typedef struct {
    uint32_t head[IW_TILE_PX], used, cap;
    iw_coat *data;
} iw_coats;

struct iw_sim {
    iw_sim_config cfg;
    double  px_mm;            /* mm per sim pixel                          */
    int     wpx, hpx;         /* sheet size in sim pixels                  */
    int     ntx, nty;
    iw_tile *tiles;           /* ntx*nty, row-major                        */
    double  t;                /* clock: time of the latest sample/event    */
    double  t_fluid;          /* time the fluid state has been advanced to */
    iw_ink  inks[IW_MAX_INKS];
    int     ninks;
    iw_tool *tools[IW_MAX_TOOLS];
    int     ntools;
    iw_tool *active_tool;     /* tool currently inside iw_stroke_run       */
    size_t  mem;
    /* team-private state (set by the owning module, freed in destroy)     */
    void   *paper_priv;  void (*paper_free)(void *);
    void   *fluid_priv;  void (*fluid_free)(void *);
    long    nfluid_steps;
    iw_coats **coats;
    uint64_t stroke_key;  /* optional local variation, never replaces the sheet seed */
    double brush_contact_dt; /* time integrated by the current brush footprint */
    int coat_error;
    double brush_carry; /* reset before every stamp */
    /* --- append new core fields below this line --- */
};

static inline iw_coats *iw_coats_at(const iw_sim *s, const iw_tile *t) {
    return s->coats[(size_t)t->ty * s->ntx + t->tx];
}
int iw_coat_store(iw_sim *, const iw_tile *, int, int, double, double, double, double);
double iw_coat_lift(iw_sim *, const iw_tile *, int, double, double, double, double *, double *);
float iw_coat_sum(const iw_coats *, int, int);

static inline double iw_clamp(double v, double lo, double hi) { return v < lo ? lo : (v > hi ? hi : v); }
static inline float  iw_clampf(float v, float lo, float hi)   { return v < lo ? lo : (v > hi ? hi : v); }

/* stub tool (core, iw_tools.c): every team vtable starts as this.        */
void *iw_stub_create(iw_sim *s, const iw_kv *kv, int n);
void  iw_stub_destroy(void *st);
void  iw_stub_load(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe);
void  iw_stub_pen_down(void *st, iw_sim *s, const iw_sample *s0);
int   iw_stub_footprint(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur, double dt, iw_footprint *fp);
void  iw_stub_after(void *st, iw_sim *s, const iw_footprint *fp, double picked);
void  iw_stub_pen_up(void *st, iw_sim *s, const iw_sample *s1);
void  iw_stub_idle(void *st, iw_sim *s, double dt);
int   iw_stub_query(void *st, const char *key, double *out);

#define IW_STUB_VT(NAME) { NAME, iw_stub_create, iw_stub_destroy, iw_stub_load, \
    iw_stub_pen_down, iw_stub_footprint, iw_stub_after, iw_stub_pen_up, iw_stub_idle, iw_stub_query, NULL }

/* allocate paper for a tile without storing it (render of untouched tiles) */
void iw_tile_paper_transient(iw_sim *s, int tx, int ty, iw_tile *tmp, float *buf);

#endif
