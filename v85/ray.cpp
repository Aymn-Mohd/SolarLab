// OBB slabs + regular 0.125 m terrain grid. Ranges are in units of the non-unit beam.
#include <algorithm>
#include <cmath>
using namespace std;
extern "C" void scan(const double* boxes,int n,const double* field,const double* rays,int count,double* distances){
 for(int i=0;i<count;i++){
  auto a=rays+6*i; double x=a[0], y=a[1], z=a[2], dx=a[3],dy=a[4],dz=a[5],hit=15.;
  for(auto b=boxes;b!=boxes+8*n;b+=8){
   double qy=y-b[1], qz=z-b[2], c=b[6],s=b[7];
   double u[]={x-b[0],c*qy+s*qz,c*qz-s*qy}, v[]={dx,c*dy+s*dz,c*dz-s*dy};
   double l=0,h=hit;
   for(int j=0;j<3;j++){
    if(abs(v[j])<1e-10){if(abs(u[j])>b[j+3]){h=-1;break;} continue;}
    double f=(-b[j+3]-u[j])/v[j],g=(b[j+3]-u[j])/v[j];
    l=max(l,min(f,g));h=min(h,max(f,g));if(h<l)break;
   }
   if(l>.1 && h>=l)hit=l;
  }
  auto gap=[&](double d){
   double X=(x+d*dx+16)*8,Y=(y+d*dy+16)*8;
   int j=int(X),k=int(Y);auto f=field+385*k+j;
   double u=X-j,v=Y-k;
   return z+dz*d-((1-u)*f[0]+u*f[1])*(1-v)-((1-u)*f[385]+u*f[386])*v;
  };
  for(double t=.125;t<=hit+.125;t+=.125){
   if(gap(min(t,hit))>0)continue;
   double l=t-.125,h=min(t,hit);
   for(int k=0;k<12;k++){double m=(l+h)*.5;if(gap(m)>0)l=m;else h=m;}
   hit=h;break;
  }
  distances[i]=hit;
 }
}
