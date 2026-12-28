/*
 * inkwell.h -- INKWELL public C ABI (v1).
 *
 * OWNER: core/architect. Teams may NOT change existing declarations; additions
 * go through an "ABI RFC" note at the bottom of TEAMS.md and must keep
 * IW_ABI_VERSION compatibility (append fields at the end of structs only,
 * never reorder enums, never change a signature).
 *
 * Units everywhere (see ARCHITECTURE.md section 3):
 *   length mm (paper plane), film/height/thickness um, time s, force N,
 *   pressure MPa (= N/mm^2), volume uL (= mm^3), viscosity mPa*s,
 *   surface tension mN/m, angles RADIANS in C (degrees in NIB), colorant OD.
 * Coordinates: paper frame, origin at the sheet's top-left corner, +x right,
 *   +y DOWN the page, +z up out of the paper. Pixel (i,j) covers
 *   [i*p,(i+1)*p) x [j*p,(j+1)*p) mm with p = 25.4/dpi; its centre is (i+.5)*p.
 */
#ifndef INKWELL_H
#define INKWELL_H
#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#define IW_ABI_VERSION 1

/* ---------------------------------------------------------------- tiles */
#define IW_TILE_SHIFT 6
#define IW_TILE       64                 /* tile edge in sim pixels        */
#define IW_TILE_PX    (IW_TILE * IW_TILE)
#define IW_HALO       2                  /* halo width for stencil gathers */
#define IW_TILE_H     (IW_TILE + 2 * IW_HALO)

/* Paper fields (Team B fills them in iw_paper_generate_tile). float32, SoA. */
enum iw_paper_field {
    IW_P_HEIGHT = 0,   /* surface height rel. to mean plane, um (+ = up)   */
    IW_P_FIBER,        /* local fiber density, 0..~2 (1 = sheet average)    */
    IW_P_ORIENT_C,     /* orientation tensor: a*cos(2 theta), a in [0,1]    */
    IW_P_ORIENT_S,     /* orientation tensor: a*sin(2 theta)                */
    IW_P_SIZING,       /* sizing 0 (waterleaf) .. 1 (hard sized)            */
    IW_P_ABSORB,       /* Lucas-Washburn sorptivity, um / sqrt(s)           */
    IW_P_CAPACITY,     /* liquid the sheet can hold per area, um            */
    IW_P_ALBEDO,       /* luminance reflectance of bare paper, 0..1         */
    IW_P_AUX0,         /* reserved for Team B (e.g. pore radius um)         */
    IW_P_NFIELDS
};

/* Wet/ink layer fields (Team C owns semantics). float32, SoA.
 * Colorant quantities are in "OD units": the optical density the colorant
 * would produce spread flat on a perfectly sized white surface. They add. */
enum iw_wet_field {
    IW_W_FILM = 0,     /* liquid film on the surface, um                    */
    IW_W_FILM_PIG,     /* pigment suspended in the film, OD                 */
    IW_W_FILM_DYE,     /* dye dissolved in the film, OD                     */
    IW_W_ABS,          /* liquid absorbed inside the sheet, um              */
    IW_W_ABS_PIG,      /* pigment carried into the sheet (mobile), OD       */
    IW_W_ABS_DYE,      /* dye in the absorbed liquid (mobile), OD           */
    IW_W_DEP_PIG,      /* pigment deposited on/near the surface, OD         */
    IW_W_STAIN,        /* colorant fixed inside fibers (dye+fine pig), OD   */
    IW_W_BINDER,       /* binder solids on the surface, um                  */
    IW_W_TDEP,         /* sim time of the last deposit here, s              */
    IW_W_INK,          /* id of the dominant ink here (float), -1 = none    */
    IW_W_AUX0,         /* reserved for Team C                               */
    IW_W_AUX1,         /* reserved for Team C                               */
    IW_W_NFIELDS
};

enum iw_tile_flags {
    IW_TF_PAPER  = 1u << 0,   /* paper fields generated                     */
    IW_TF_WET    = 1u << 1,   /* wet fields allocated (ink touched)         */
    IW_TF_ACTIVE = 1u << 2,   /* has mobile liquid: stepped by the fluid sim */
    IW_TF_DIRTY  = 1u << 3    /* changed since last shade                   */
};

typedef struct iw_tile {
    int      tx, ty;          /* tile coordinates                           */
    uint32_t flags;
    double   t_last;          /* sim time this tile was last advanced to    */
    float   *paper;           /* IW_P_NFIELDS * IW_TILE_PX or NULL          */
    float   *wet;             /* IW_W_NFIELDS * IW_TILE_PX or NULL          */
    float    max_film;        /* cached max(FILM) after last step, um       */
    float    max_abs_mobile;  /* cached max mobile absorbed liquid, um      */
} iw_tile;

#define IW_PF(tile, f) ((tile)->paper + (size_t)(f) * IW_TILE_PX)
#define IW_WF(tile, f) ((tile)->wet + (size_t)(f) * IW_TILE_PX)

/* ------------------------------------------------------------ key/value */
/* Parameters cross the ABI as name/value lists (already unit-converted to
 * C units by Python). Each module parses them into its own private struct.
 * Unknown keys must be ignored (Python validates). Strings are passed as
 * numbers via enums documented in the owning schema module.             */
typedef struct { const char *key; double val; } iw_kv;
double iw_kv_get(const iw_kv *kv, int n, const char *key, double dflt);

/* ------------------------------------------------------------- the sim */
typedef struct iw_ink {
    int    id;
    char   name[32];
    /* Parsed by Team C (iw_ink_parse). Fields are public so tools can read
     * viscosity etc.; append-only.                                         */
    double viscosity;         /* mPa*s at low shear                          */
    double surface_tension;   /* mN/m                                        */
    double density;           /* g/cm^3                                      */
    double pigment_load;      /* volume fraction of pigment solids           */
    double particle_um;       /* pigment d50, um                             */
    double dye_fraction;      /* 0..1 of colorant that is dissolved dye      */
    double binder_load;       /* volume fraction binder solids               */
    double binder_type;       /* enum, see schema/ink.py                     */
    double drying_rate;       /* free-film evaporation, um/s                 */
    double tack;              /* 0..1 peak stickiness while drying           */
    double optical_density;   /* OD of a dried full-coverage layer            */
    double od_per_um;         /* OD per um of wet film (colorant strength)    */
    double tint[3];           /* relative per-channel OD weights (R,G,B)     */
    double age_tau;           /* s, oxidation darkening time const (0 none)  */
    double age_tint[3];       /* per-channel OD weights when fully aged      */
    double waterfast;         /* 0..1 resistance of dry ink to re-wetting    */
    double shear_index;       /* power-law n (1 Newtonian, <1 thinning)      */
    double extra[16];         /* Team C private use                          */
} iw_ink;

typedef struct iw_sim iw_sim;     /* opaque; defined in iw_core.c          */

typedef struct {
    double width_mm, height_mm;   /* sheet size                            */
    double dpi;                   /* simulation resolution                 */
    uint64_t seed;
    double dt_max;                /* s, max fluid substep (default 0.004)  */
    double dt_idle_max;           /* s, max substep with no film (0.25)    */
    int    threads;               /* OpenMP threads (<=2 here)             */
    double reserved[8];
} iw_sim_config;

int iw_sim_coat_error(const iw_sim *s); /* allocation failure: discard sheet */
/* Use the seeded entry only when a host has composed the impression already.
 * iw_sim_create reads the render host clock and INKWELL_PROVIDENCE itself. */
iw_sim *iw_sim_create_seeded(const iw_sim_config *cfg);
iw_sim *iw_sim_create(const iw_sim_config *cfg);
void    iw_sim_destroy(iw_sim *s);
int     iw_abi_version(void);
const char *iw_last_error(void);

/* geometry / bookkeeping */
double  iw_sim_px_mm(const iw_sim *s);           /* pixel pitch, mm       */
int     iw_sim_width_px(const iw_sim *s);
int     iw_sim_height_px(const iw_sim *s);
double  iw_sim_time(const iw_sim *s);            /* current clock, s      */
uint64_t iw_sim_seed(const iw_sim *s);
iw_tile *iw_sim_tile(iw_sim *s, int tx, int ty); /* NULL if outside sheet; never allocates */
iw_tile *iw_sim_tile_paper(iw_sim *s, int tx, int ty); /* ensure paper generated  */
iw_tile *iw_sim_tile_wet(iw_sim *s, int tx, int ty);   /* ensure paper + wet      */
int     iw_sim_ntiles_x(const iw_sim *s);
int     iw_sim_ntiles_y(const iw_sim *s);
int     iw_sim_active_tiles(iw_sim *s, iw_tile **out, int cap); /* list ACTIVE   */
void    iw_sim_mark_active(iw_sim *s, iw_tile *t);
size_t  iw_sim_memory_bytes(const iw_sim *s);

/* Gather a field into a (w x h) rectangle of global pixels, generating paper
 * as needed; outside-sheet pixels get 'fill'. kind: 0 paper, 1 wet.       */
void    iw_sim_gather(iw_sim *s, int kind, int field, int x0, int y0, int w, int h,
                      float fill, float *out);
/* Gather one tile plus IW_HALO pixels around it: out is IW_TILE_H^2.      */
void    iw_tile_gather_halo(iw_sim *s, iw_tile *t, int kind, int field, float fill, float *out);
/* Write a rect back (wet fields only; allocates wet tiles, marks DIRTY).  */
void    iw_sim_scatter(iw_sim *s, int field, int x0, int y0, int w, int h, const float *in);
/* Bilinear paper sample at global pixel coords (fractional).              */
float   iw_sim_paper_at(iw_sim *s, int field, double px, double py);
float   iw_sim_wet_at(iw_sim *s, int field, double px, double py);

/* inks */
int     iw_ink_define(iw_sim *s, const char *name, const iw_kv *kv, int n); /* returns id */
const iw_ink *iw_ink_get(const iw_sim *s, int id);

/* -------------------------------------------------------------- paper */
/* Team B: iw_paper.c */
int  iw_paper_set(iw_sim *s, const iw_kv *kv, int n);  /* before any tile access */
/* Fill all IW_P_* fields for tile t (t->paper allocated by core). Must be a
 * pure function of (params, seed, tile coords): seamless across tiles.   */
void iw_paper_generate_tile(iw_sim *s, iw_tile *t);
/* Paper appearance: linear-RGB reflectance (3*IW_TILE_PX, interleaved) of
 * the bare sheet under the scanner light model, incl. relief shading.    */
void iw_paper_appearance_tile(iw_sim *s, iw_tile *t, const double light_dir[3], float *rgb);
void *iw_paper_private(iw_sim *s);      /* Team B's state pointer (opaque) */

/* -------------------------------------------------------------- fluid */
/* Team C: iw_fluid.c / iw_optics.c */
void iw_ink_parse(iw_ink *ink, const iw_kv *kv, int n);          /* fill iw_ink */

typedef struct iw_footprint {
    int    x0, y0, w, h;      /* global sim-pixel rect, w*h <= cap          */
    int    cap;
    float *flow;              /* ink deposited this step, um of wet film   */
    float *pressure;          /* contact pressure, MPa (0 = no contact)     */
    float *pickup;            /* fraction 0..1 of surface film taken up     */
    float *drag;              /* fraction 0..1 of surface film smeared      */
    double sx, sy;            /* smear displacement this step, mm           */
    int    ink_id;            /* ink deposited                              */
    double pig_scale;         /* multiplier on ink pigment (filtering etc.) */
    double dye_scale;         /* multiplier on ink dye                      */
    double solvent_only;      /* 0..1: fraction of flow that is clear solvent */
} iw_footprint;

/* Apply a footprint: pickup, smear, then deposit. Returns uL picked up.  */
double iw_fluid_apply(iw_sim *s, const iw_footprint *fp, double dt);
/* Advance all ACTIVE tiles by dt (absorption, spreading, evaporation...). */
void   iw_fluid_step(iw_sim *s, double dt);
/* Largest stable dt for the current state (s).                            */
double iw_fluid_max_dt(iw_sim *s);
/* Blot rect [x0,y0,x1,y1] mm with blotting paper: pressure MPa, dwell s.  */
void   iw_fluid_blot(iw_sim *s, double x0, double y0, double x1, double y1,
                     double pressure, double dwell, double absorbency);
/* Ink optics: per-pixel optical density (3*IW_TILE_PX interleaved RGB OD)
 * and specular sheen (IW_TILE_PX, 0..1) for tile t at the current time.  */
void   iw_ink_optics_tile(iw_sim *s, iw_tile *t, float *od_rgb, float *sheen);
void  *iw_fluid_private(iw_sim *s);

/* -------------------------------------------------------------- tools */
typedef struct {              /* one resampled stroke sample (13 doubles)  */
    double t;                 /* absolute sim time, s                       */
    double x, y;              /* tip position, paper frame, mm              */
    double z;                 /* tip height above mean surface, mm (if F<0) */
    double F;                 /* normal force, N; <0 => use z               */
    double tilt;              /* rad from paper normal                      */
    double azimuth;           /* rad, paper frame, direction tip->hand      */
    double rotation;          /* rad, barrel roll about the pen axis        */
    double vx, vy;            /* mm/s, paper frame                          */
    double ax, ay;            /* mm/s^2                                     */
    double flags;             /* IW_S_* bits as double                      */
} iw_sample;

enum iw_sample_flags { IW_S_FIRST = 1, IW_S_LAST = 2, IW_S_LIFTED = 4 };

typedef struct iw_tool_vt {
    const char *type_name;                                   /* NIB type    */
    void  *(*create)(iw_sim *s, const iw_kv *kv, int n);     /* NULL on err */
    void   (*destroy)(void *st);
    /* dip/refill: immerse depth mm for dwell s in ink; wipe 0..1          */
    void   (*load)(void *st, iw_sim *s, const iw_ink *ink, double depth, double dwell, double wipe);
    void   (*pen_down)(void *st, iw_sim *s, const iw_sample *s0);
    /* Fill fp for the interval ending at sample *cur (dt = cur->t - prev->t).
     * Return 0 if nothing touches the paper this step.                    */
    int    (*footprint)(void *st, iw_sim *s, const iw_sample *prev, const iw_sample *cur,
                        double dt, iw_footprint *fp);
    void   (*after)(void *st, iw_sim *s, const iw_footprint *fp, double picked_ul);
    void   (*pen_up)(void *st, iw_sim *s, const iw_sample *s1);
    void   (*idle)(void *st, iw_sim *s, double dt);         /* drying in air */
    int    (*query)(void *st, const char *key, double *out); /* 1 if known   */
    /* RFC-E1 (accepted): wipe on a rag, removing `amount` 0..1 of the load.
     * Appended; NULL means wiping has no effect on this tool.               */
    void   (*wipe)(void *st, iw_sim *s, double amount);
} iw_tool_vt;

typedef struct iw_tool { const iw_tool_vt *vt; void *st; int id; char type[32]; } iw_tool;

/* registry (core, iw_tools.c): looks up a vtable by NIB type name.        */
const iw_tool_vt *iw_tool_vt_find(const char *type_name);
int      iw_tool_types(const char **names, int cap);
iw_tool *iw_tool_create(iw_sim *s, const char *type_name, const iw_kv *kv, int n);
void     iw_sim_stroke_salt(iw_sim *s, int enabled, uint64_t salt);
void     iw_tool_destroy(iw_tool *t);
void     iw_tool_load(iw_tool *t, iw_sim *s, int ink_id, double depth, double dwell, double wipe);
int      iw_tool_query(iw_tool *t, const char *key, double *out);
void     iw_tool_wipe(iw_tool *t, iw_sim *s, double amount);     /* RFC-E1: no-op if vt->wipe is NULL */

/* Stroke runner (core): advances the clock per sample, steps the fluid,
 * asks the tool for footprints, applies them.                            */
typedef struct {
    double deposited_ul, picked_ul, length_mm, duration_s;
    int    nsamples, nstamps, nfluid_steps;
    double reserved[8];
} iw_stroke_stats;
int  iw_stroke_run(iw_sim *s, iw_tool *tool, const iw_sample *smp, int n, iw_stroke_stats *st);
void iw_sim_advance(iw_sim *s, double t_target);   /* steps fluid to time  */
/* Paper rotation on the desk (bookkeeping only; Python maps frames).     */

/* footprint helpers (core, iw_footprint.c) */
void  iw_fp_init(iw_footprint *fp, int cap);
void  iw_fp_free(iw_footprint *fp);
int   iw_fp_begin(iw_footprint *fp, int x0, int y0, int w, int h);  /* zeroes */
/* add value*coverage of an anti-aliased ellipse (centre px, semi-axes px,
 * angle rad) into one of fp's arrays: which 0 flow,1 pressure,2 pickup,3 drag */
void  iw_fp_ellipse(iw_footprint *fp, int which, double cx, double cy,
                    double ra, double rb, double ang, double value);
/* anti-aliased convex polygon, vertices in px                             */
void  iw_fp_polygon(iw_footprint *fp, int which, const double *xy, int nv, double value);
double iw_fp_sum(const iw_footprint *fp, int which);
void  iw_fp_scale(iw_footprint *fp, int which, double k);

/* ------------------------------------------------------------ shading */
typedef struct {
    double light_dir[3];     /* scanner light direction (unit, toward light) */
    double exposure;         /* 1.0                                          */
    double noise;            /* scanner sensor noise sigma (0..1 linear) */
    double mtf_sigma_px;     /* optical blur sigma in sim px (0.35)          */
    int    supersample;      /* sim px per output px (1, 2, 3...)            */
    int    gray;             /* 1 = write 1 channel                          */
    double reserved[8];
} iw_shade_params;

/* Render output pixels [ox0,ox0+ow) x [oy0,oy0+oh) (output px) as 8-bit
 * sRGB (3 or 1 channels). Generates paper for untouched tiles transiently. */
int iw_render(iw_sim *s, const iw_shade_params *sp, int ox0, int oy0, int ow, int oh, uint8_t *out);

/* ------------------------------------------------------------- misc */
uint64_t iw_hash64(uint64_t x);
double   iw_hash_unit(uint64_t a, uint64_t b, uint64_t c);   /* [0,1)     */
float    iw_value_noise2(uint64_t seed, double x, double y);  /* [-1,1]    */

#ifdef __cplusplus
}
#endif
#endif
