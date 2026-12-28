/* iw_stroke.c -- clock, fluid scheduling, stroke runner. OWNER: core.
 * Time model: s->t is the clock (latest sample). The fluid lags the clock by
 * less than one substep (s->t_fluid); iw_sim_advance(s, t) makes it exact. */
#include "iw_internal.h"

static int any_active(iw_sim *s) {
    for (int i = 0; i < s->ntx * s->nty; ++i) if (s->tiles[i].flags & IW_TF_ACTIVE) return 1;
    return 0;
}

static void fluid_until(iw_sim *s, double target, int exact) {
    while (s->t_fluid < target - 1e-12) {
        double dt = fmin(s->cfg.dt_max, iw_fluid_max_dt(s));
        if (dt <= 0) dt = s->cfg.dt_max;
        double rem = target - s->t_fluid;
        /* keep lagging < one step; tested before the O(tiles) scan below, which
         * would otherwise run at every stroke sample (millions per page)        */
        if (!exact && rem < dt) break;
        if (!any_active(s)) { s->t_fluid = target; break; }
        if (dt > rem) dt = rem;
        iw_fluid_step(s, dt);
        s->t_fluid += dt;
        s->nfluid_steps++;
    }
}

void iw_sim_advance(iw_sim *s, double t_target) {
    if (t_target > s->t) {
        double dt = t_target - s->t;
        for (int i = 0; i < s->ntools; ++i)
            if (s->tools[i] != s->active_tool) s->tools[i]->vt->idle(s->tools[i]->st, s, dt);
        s->t = t_target;
    }
    fluid_until(s, s->t, 1);
}

void iw_sim_stroke_salt(iw_sim *s, int enabled, uint64_t salt) {
    s->stroke_key = enabled ? iw_hash64(salt) : 0;
}

int iw_stroke_run(iw_sim *s, iw_tool *tool, const iw_sample *smp, int n, iw_stroke_stats *st) {
    if (n <= 0) return 0;
    iw_stroke_stats local; if (!st) st = &local;
    memset(st, 0, sizeof *st);
    iw_sim_advance(s, smp[0].t);
    s->active_tool = tool;
    iw_footprint fp; iw_fp_init(&fp, 4096);
    long steps0 = s->nfluid_steps;
    tool->vt->pen_down(tool->st, s, &smp[0]);
    for (int i = 1; i < n; ++i) {
        const iw_sample *a = &smp[i - 1], *b = &smp[i];
        double dt = b->t - a->t;
        if (b->t > s->t) s->t = b->t;
        fluid_until(s, s->t, 0);
        st->length_mm += hypot(b->x - a->x, b->y - a->y);
        s->brush_contact_dt = s->brush_carry = 0;
        if (tool->vt->footprint(tool->st, s, a, b, dt, &fp) && fp.w > 0) {
            st->deposited_ul += iw_fp_sum(&fp, 0) * s->px_mm * s->px_mm * 1e-3;
            double picked = iw_fluid_apply(s, &fp, dt);
            st->picked_ul += picked;
            tool->vt->after(tool->st, s, &fp, picked);
            st->nstamps++;
        }
    }
    tool->vt->pen_up(tool->st, s, &smp[n - 1]);
    s->brush_contact_dt = s->brush_carry = 0;
    s->active_tool = NULL;
    iw_fp_free(&fp);
    st->nsamples = n;
    st->duration_s = smp[n - 1].t - smp[0].t;
    st->nfluid_steps = (int)(s->nfluid_steps - steps0);
    return 1;
}
