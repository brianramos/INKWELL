/* INKWELL 2.1 / streaming path adapter. One native pen lift per row of the mark file. */
#include "inkwell.h"
#include <stdlib.h>
#include <math.h>

int trace(iw_sim *s, iw_tool *tool, const double *keys, int count,
          double start, double px, double tilt, double az, iw_stroke_stats *st) {
    if(count < 2) return -1;
    int n = 0;
    for(int i=1;i<count;i++){
        const double *v = keys+4*i;
        double ds=hypot(v[1]-v[-3],v[2]-v[-2]),dt=v[0]-v[-4];
        if(!(dt>0))return -1;
        double k = ceil(fmax(ds/(px*0.3),dt/0.002)/0.98);
        if(k>1000000||n>5000000)return -1;
        n+=(int)k;
    }
    iw_sample *buf=calloc(n+1,sizeof *buf);
    if(!buf)return -1;
    int l=0;
    for(int i=1;i<count;i++){
        const double *v = keys+4*i;
        double dx=v[1]-v[-3],dy=v[2]-v[-2],dt=v[0]-v[-4];
        int m=(int)ceil(fmax(hypot(dx,dy)/(px*0.3),dt/0.002)/0.98);
        for(int j=0;j<m+(i==count-1);j++){
            iw_sample *b=&buf[l++];
            double u=(double)j/m;
            b->x=v[-3]+dx*u;b->y=v[-2]+dy*u;
            b->t=start+(v[-4]+dt*u);
            b->vx=dx/dt;b->vy=dy/dt;
            b->F=v[-1]+u*(v[3]-v[-1]);b->tilt=tilt;b->azimuth=az;
        }
    }
    buf[0].flags=IW_S_FIRST;buf[n].flags=IW_S_LAST;
    int rc=iw_stroke_run(s,tool,buf,n+1,st);free(buf);return rc;
}
