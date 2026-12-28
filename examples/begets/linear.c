/* INKWELL 2.1 / streaming path adapter. One native pen lift per row of the mark file. */
#include "inkwell.h"
#include <stdlib.h>
#include <math.h>

int trace(iw_sim *s, iw_tool *tool, const double *keys, int count,
          double start, double px, iw_stroke_stats *st) {
    if(count < 2) return -1;
    int n = 0;
    for(int i=1;i<count;i++){
        const double *v = keys+3*i;
        double ds=hypot(v[1]-v[-2],v[2]-v[-1]),dt=v[0]-v[-3];
        if(!(dt>0))return -1;
        double k = ceil(fmax(ds/(px*0.3),dt/0.002)/0.98);
        if(k>1000000||n>5000000)return -1;
        n+=(int)k;
    }
    iw_sample *buf=calloc(n+1,sizeof *buf);
    if(!buf)return -1;
    int l=0;
    for(int i=1;i<count;i++){
        const double *v = keys+3*i;
        double dx=v[1]-v[-2],dy=v[2]-v[-1],dt=v[0]-v[-3];
        int m=(int)ceil(fmax(hypot(dx,dy)/(px*0.3),dt/0.002)/0.98);
        for(int j=0;j<m+(i==count-1);j++){
            iw_sample *b=&buf[l++];
            double u=(double)j/m;
            b->x=v[-2]+dx*u;b->y=v[-1]+dy*u;
            b->t=start+(v[-3]+dt*u);
            b->vx=dx/dt;b->vy=dy/dt;
            b->F=.45;b->tilt=6*M_PI/180;b->azimuth=30*M_PI/180;
        }
    }
    buf[0].flags=IW_S_FIRST;buf[n].flags=IW_S_LAST;
    int rc=iw_stroke_run(s,tool,buf,n+1,st);free(buf);return rc;
}
