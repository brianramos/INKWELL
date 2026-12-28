/* iw_core.c -- sim lifecycle, sparse tiles, gathers, kv, hashing, inks.
 * OWNER: core. */
#include <time.h>
#include "iw_internal.h"

static char g_err[512];
const char *iw_last_error(void) { return g_err; }
static void set_err(const char *m) { snprintf(g_err, sizeof g_err, "%s", m); }
int iw_abi_version(void) { return IW_ABI_VERSION; }

double iw_kv_get(const iw_kv *kv, int n, const char *key, double dflt) {
    for (int i = n - 1; i >= 0; --i)              /* last one wins */
        if (kv[i].key && strcmp(kv[i].key, key) == 0) return kv[i].val;
    return dflt;
}

/* ----------------------------------------------------------- hashing */
uint64_t iw_hash64(uint64_t x) {                 /* splitmix64 finaliser  */
    x += 0x9e3779b97f4a7c15ULL;
    x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL;
    x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL;
    return x ^ (x >> 31);
}
double iw_hash_unit(uint64_t a, uint64_t b, uint64_t c) {
    uint64_t h = iw_hash64(a ^ iw_hash64(b ^ iw_hash64(c)));
    return (double)(h >> 11) * (1.0 / 9007199254740992.0);
}
static inline double lattice(uint64_t seed, int64_t i, int64_t j) {
    return iw_hash_unit(seed, (uint64_t)i, (uint64_t)j) * 2.0 - 1.0;
}
float iw_value_noise2(uint64_t seed, double x, double y) {
    double fx = floor(x), fy = floor(y);
    int64_t i = (int64_t)fx, j = (int64_t)fy;
    double u = x - fx, v = y - fy;
    u = u * u * u * (u * (u * 6 - 15) + 10);
    v = v * v * v * (v * (v * 6 - 15) + 10);
    double a = lattice(seed, i, j), b = lattice(seed, i + 1, j);
    double c = lattice(seed, i, j + 1), d = lattice(seed, i + 1, j + 1);
    return (float)((a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v);
}

/* --------------------------------------------------------- lifecycle */
/* Native callers get the same default as the CLI. A host such as the NIB
 * interpreter that already drew a sheet seed uses iw_sim_create_seeded. */
iw_sim *iw_sim_create(const iw_sim_config *cfg) {
    if (!cfg) { set_err("iw_sim_create: bad config"); return NULL; }
    const char *mode = getenv("INKWELL_PROVIDENCE");
    if (!mode) mode = "epoch";
    if (!strcmp(mode, "fixed")) return iw_sim_create_seeded(cfg);
    if (strcmp(mode,"epoch") && strcmp(mode,"entropy")) {
        set_err("invalid INKWELL_PROVIDENCE"); return NULL;
    }
    struct timespec now;
    if (clock_gettime(CLOCK_REALTIME,&now)) { set_err("reading Unix time failed"); return NULL; }
    uint64_t key = iw_hash64((uint64_t)now.tv_sec * 1000000000ULL + (uint64_t)now.tv_nsec);
    if (!strcmp(mode,"entropy")) {
        unsigned char bytes[16];
        FILE *f = fopen("/dev/urandom","rb");
        size_t n = f ? fread(bytes,1,sizeof bytes,f) : 0;
        if (f) fclose(f);
        if (n != sizeof bytes) { set_err("kernel entropy unavailable"); return NULL; }
        for (int b=0;b<16;b+=8) {
            uint64_t block=0;
            for (int i=0;i<8;i++) block |= (uint64_t)bytes[b+i] << (8*i);
            key = iw_hash64(key ^ block);
        }
    }
    for (const char *p="sheet"; *p; ++p) key = iw_hash64(key ^ (uint64_t)*p);
    iw_sim_config copy = *cfg;
    copy.seed = iw_hash64(key ^ iw_hash64(cfg->seed));
    return iw_sim_create_seeded(&copy);
}

iw_sim *iw_sim_create_seeded(const iw_sim_config *cfg) {
    if (!cfg || cfg->dpi <= 0 || cfg->width_mm <= 0 || cfg->height_mm <= 0) {
        set_err("iw_sim_create: bad config"); return NULL;
    }
    iw_sim *s = calloc(1, sizeof *s);
    if (!s) { set_err("iw_sim_create: out of memory"); return NULL; }
    s->cfg = *cfg;
    if (s->cfg.dt_max <= 0) s->cfg.dt_max = 0.004;
    if (s->cfg.dt_idle_max <= 0) s->cfg.dt_idle_max = 0.25;
    if (s->cfg.threads <= 0) s->cfg.threads = 2;
    s->px_mm = 25.4 / cfg->dpi;
    s->wpx = (int)ceil(cfg->width_mm / s->px_mm - 1e-9);
    s->hpx = (int)ceil(cfg->height_mm / s->px_mm - 1e-9);
    s->ntx = (s->wpx + IW_TILE - 1) / IW_TILE;
    s->nty = (s->hpx + IW_TILE - 1) / IW_TILE;
    s->tiles = calloc((size_t)s->ntx * s->nty, sizeof(iw_tile));
    s->coats = calloc((size_t)s->ntx * s->nty, sizeof *s->coats);
    if (!s->tiles || !s->coats) {
        free(s->tiles); free(s->coats); free(s); set_err("iw_sim_create: no tile storage"); return NULL;
    }
    for (int ty = 0; ty < s->nty; ++ty)
        for (int tx = 0; tx < s->ntx; ++tx) {
            iw_tile *t = &s->tiles[ty * s->ntx + tx];
            t->tx = tx; t->ty = ty;
        }
    s->mem = (size_t)s->ntx * s->nty * (sizeof(iw_tile) + sizeof *s->coats);
    return s;
}

void iw_sim_destroy(iw_sim *s) {
    if (!s) return;
    for (int i = 0; i < s->ntools; ++i) iw_tool_destroy(s->tools[i]);
    for (int i = 0; i < s->ntx * s->nty; ++i) { free(s->tiles[i].paper); free(s->tiles[i].wet); }
    for (int i = 0; i < s->ntx * s->nty; ++i) {
        if (s->coats[i]) { free(s->coats[i]->data); free(s->coats[i]); }
    }
    free(s->coats);
    free(s->tiles);
    if (s->paper_free) s->paper_free(s->paper_priv);
    if (s->fluid_free) s->fluid_free(s->fluid_priv);
    free(s);
}

double iw_sim_px_mm(const iw_sim *s) { return s->px_mm; }
int iw_sim_width_px(const iw_sim *s) { return s->wpx; }
int iw_sim_height_px(const iw_sim *s) { return s->hpx; }
double iw_sim_time(const iw_sim *s) { return s->t; }
uint64_t iw_sim_seed(const iw_sim *s) { return s->cfg.seed; }
int iw_sim_ntiles_x(const iw_sim *s) { return s->ntx; }
int iw_sim_ntiles_y(const iw_sim *s) { return s->nty; }
size_t iw_sim_memory_bytes(const iw_sim *s) { return s->mem; }
void *iw_paper_private(iw_sim *s) { return s->paper_priv; }
void *iw_fluid_private(iw_sim *s) { return s->fluid_priv; }

iw_tile *iw_sim_tile(iw_sim *s, int tx, int ty) {
    if (tx < 0 || ty < 0 || tx >= s->ntx || ty >= s->nty) return NULL;
    return &s->tiles[ty * s->ntx + tx];
}

iw_tile *iw_sim_tile_paper(iw_sim *s, int tx, int ty) {
    iw_tile *t = iw_sim_tile(s, tx, ty);
    if (!t) return NULL;
    if (!(t->flags & IW_TF_PAPER)) {
        size_t sz = sizeof(float) * IW_P_NFIELDS * IW_TILE_PX;
        t->paper = calloc(1, sz);
        s->mem += sz;
        iw_paper_generate_tile(s, t);
        t->flags |= IW_TF_PAPER;
    }
    return t;
}

void iw_tile_paper_transient(iw_sim *s, int tx, int ty, iw_tile *tmp, float *buf) {
    memset(tmp, 0, sizeof *tmp);
    tmp->tx = tx; tmp->ty = ty; tmp->paper = buf;
    memset(buf, 0, sizeof(float) * IW_P_NFIELDS * IW_TILE_PX);
    iw_paper_generate_tile(s, tmp);
    tmp->flags = IW_TF_PAPER;
}

iw_tile *iw_sim_tile_wet(iw_sim *s, int tx, int ty) {
    iw_tile *t = iw_sim_tile_paper(s, tx, ty);
    if (!t) return NULL;
    if (!(t->flags & IW_TF_WET)) {
        size_t sz = sizeof(float) * IW_W_NFIELDS * IW_TILE_PX;
        t->wet = calloc(1, sz);
        s->mem += sz;
        float *ink = IW_WF(t, IW_W_INK);
        for (int i = 0; i < IW_TILE_PX; ++i) ink[i] = -1.f;
        t->flags |= IW_TF_WET;
        t->t_last = s->t_fluid;
    }
    return t;
}

void iw_sim_mark_active(iw_sim *s, iw_tile *t) {
    (void)s;
    t->flags |= IW_TF_ACTIVE | IW_TF_DIRTY;
}

int iw_sim_active_tiles(iw_sim *s, iw_tile **out, int cap) {
    int n = 0;
    for (int i = 0; i < s->ntx * s->nty; ++i)
        if (s->tiles[i].flags & IW_TF_ACTIVE) { if (n < cap) out[n] = &s->tiles[i]; ++n; }
    return n;
}

/* ------------------------------------------------------------ gathers */
static inline float tile_read(iw_sim *s, int kind, int field, int gx, int gy, float fill) {
    if (gx < 0 || gy < 0 || gx >= s->wpx || gy >= s->hpx) return fill;
    iw_tile *t = &s->tiles[(gy >> IW_TILE_SHIFT) * s->ntx + (gx >> IW_TILE_SHIFT)];
    int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
    if (kind == 0) {
        if (!(t->flags & IW_TF_PAPER)) t = iw_sim_tile_paper(s, t->tx, t->ty);
        return IW_PF(t, field)[li];
    }
    if (!(t->flags & IW_TF_WET)) return field == IW_W_INK ? -1.f : 0.f;
    if (field == IW_W_DEP_PIG || field == IW_W_STAIN || field == IW_W_BINDER) {
        const iw_coats *v = iw_coats_at(s, t);
        if (v) return IW_WF(t, field)[li] + iw_coat_sum(v, li, field);
    }
    return IW_WF(t, field)[li];
}

void iw_sim_gather(iw_sim *s, int kind, int field, int x0, int y0, int w, int h, float fill, float *out) {
    for (int j = 0; j < h; ++j)
        for (int i = 0; i < w; ++i)
            out[j * w + i] = tile_read(s, kind, field, x0 + i, y0 + j, fill);
}

void iw_tile_gather_halo(iw_sim *s, iw_tile *t, int kind, int field, float fill, float *out) {
    iw_sim_gather(s, kind, field, t->tx * IW_TILE - IW_HALO, t->ty * IW_TILE - IW_HALO,
                  IW_TILE_H, IW_TILE_H, fill, out);
}

void iw_sim_scatter(iw_sim *s, int field, int x0, int y0, int w, int h, const float *in) {
    for (int j = 0; j < h; ++j) {
        int gy = y0 + j; if (gy < 0 || gy >= s->hpx) continue;
        for (int i = 0; i < w; ++i) {
            int gx = x0 + i; if (gx < 0 || gx >= s->wpx) continue;
            iw_tile *t = iw_sim_tile_wet(s, gx >> IW_TILE_SHIFT, gy >> IW_TILE_SHIFT);
            int li = ((gy & (IW_TILE - 1)) << IW_TILE_SHIFT) | (gx & (IW_TILE - 1));
            iw_coats *v = iw_coats_at(s,t);
            if (v && (field == IW_W_DEP_PIG || field == IW_W_STAIN || field == IW_W_BINDER))
                for (uint32_t k = v->head[li]; k; k = v->data[k-1].prev) {
                    iw_coat *c = &v->data[k-1];
                    if (field == IW_W_DEP_PIG) c->surface = 0;
                    if (field == IW_W_STAIN) c->stain = 0;
                    if (field == IW_W_BINDER) c->binder = 0;
                }
            IW_WF(t, field)[li] = in[j * w + i];
            t->flags |= IW_TF_DIRTY;
        }
    }
}

static float bilinear(iw_sim *s, int kind, int field, double px, double py) {
    double fx = px - 0.5, fy = py - 0.5;          /* pixel centres at +.5 */
    int i = (int)floor(fx), j = (int)floor(fy);
    double u = fx - i, v = fy - j;
    float a = tile_read(s, kind, field, i, j, 0), b = tile_read(s, kind, field, i + 1, j, 0);
    float c = tile_read(s, kind, field, i, j + 1, 0), d = tile_read(s, kind, field, i + 1, j + 1, 0);
    return (float)((a + (b - a) * u) * (1 - v) + (c + (d - c) * u) * v);
}
float iw_sim_paper_at(iw_sim *s, int field, double px, double py) { return bilinear(s, 0, field, px, py); }
float iw_sim_wet_at(iw_sim *s, int field, double px, double py) { return bilinear(s, 1, field, px, py); }

/* --------------------------------------------------------------- inks */
int iw_ink_define(iw_sim *s, const char *name, const iw_kv *kv, int n) {
    for (int i = 0; i < s->ninks; ++i)
        if (strcmp(s->inks[i].name, name) == 0) { iw_ink_parse(&s->inks[i], kv, n); return i; }
    if (s->ninks >= IW_MAX_INKS) { set_err("too many inks"); return -1; }
    iw_ink *k = &s->inks[s->ninks];
    memset(k, 0, sizeof *k);
    k->id = s->ninks;
    snprintf(k->name, sizeof k->name, "%s", name);
    iw_ink_parse(k, kv, n);
    return s->ninks++;
}
const iw_ink *iw_ink_get(const iw_sim *s, int id) {
    return (id >= 0 && id < s->ninks) ? &s->inks[id] : NULL;
}
