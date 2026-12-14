// OBB slabs + regular 0.125 m terrain grid. Ranges are in units of the non-unit beam.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
extern "C" void scan(const double* boxes,int n,const double* field,const double* rays,int count,double* distances){
 if(count<=0)return;
 struct Bound{const double* b;double r2;};
 vector<Bound> active;
 // Enclose every beam origin and the complete non-unit 15-parameter segment.
 double range=0;
 auto sq=[](double v){return v*v;};
 for(auto a=rays;a!=rays+6*count;a+=6)
  range=max(range,sqrt(sq(a[0]-rays[0])+sq(a[1]-rays[1])+sq(a[2]-rays[2]))+
                  15*sqrt(sq(a[3])+sq(a[4])+sq(a[5])));
 for(auto b=boxes;b!=boxes+8*n;b+=8){
  double r2=sq(b[3])+sq(b[4])+sq(b[5]);
  if(sq(rays[0]-b[0])+sq(rays[1]-b[1])+sq(rays[2]-b[2])<=sq(range+sqrt(r2)+1e-8))
   active.push_back({b,r2});
 }
 double top=*max_element(field,field+385*385);
 for(int i=0;i<count;i++){
  auto a=rays+6*i; double x=a[0], y=a[1], z=a[2], dx=a[3],dy=a[4],dz=a[5],hit=15.;
  double norm2=dx*dx+dy*dy+dz*dz;
  for(auto box:active){
   auto b=box.b;
   double qx=x-b[0],uy=y-b[1],uz=z-b[2];
   double along=qx*dx+uy*dy+uz*dz;
   if((qx*qx+uy*uy+uz*uz-box.r2)*norm2>along*along+1e-9)continue;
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
   X=clamp(X,0.,384.);Y=clamp(Y,0.,384.);
   int j=clamp(int(floor(X)),0,383),k=clamp(int(floor(Y)),0,383);auto f=field+385*k+j;
   double u=X-j,v=Y-k;
   return z+dz*d-((1-u)*f[0]+u*f[1])*(1-v)-((1-u)*f[385]+u*f[386])*v;
  };
  if(z<=top || dz<0)for(double t=.125;t<=hit+.125;t+=.125){
   if(gap(min(t,hit))>0)continue;
   double l=t-.125,h=min(t,hit);
   for(int k=0;k<12;k++){double m=(l+h)*.5;if(gap(m)>0)l=m;else h=m;}
   hit=h;break;
  }
  distances[i]=hit;
 }
}
