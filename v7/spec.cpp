#include <fstream>
#include <opencv2/opencv.hpp>
#include <cmath>
#include <cstdio>
// Read one reflected camera-ray direction per glass ID. All angles in degrees.
int main(int argc,char**argv){
 cv::setNumThreads(1);
 cv::Vec3d r[256]={}; int id;
 while(std::cin>>id)std::cin>>r[id][0]>>r[id][1]>>r[id][2];
 auto c=cos(CV_PI/9),s=sin(CV_PI/9);
 std::ifstream files(std::string(argv[1])+"/rgb.txt");
 std::string t,rel;int i=0;
 std::vector<cv::Vec3d> rays;
 while(files>>t>>rel){
  auto m=cv::imread(std::string(argv[1])+"/instance/"+t+".png",0);
  CV_Assert(!m.empty()&&m.isContinuous());
  if(rays.empty())for(int y=0;y<m.rows;++y)for(int x=0;x<m.cols;++x){
    double z=(m.rows-1-2*y)/double(m.cols);
    rays.push_back(cv::normalize(cv::Vec3d((2*x+1-m.cols)/double(m.cols),c-s*z,s+c*z)));
  }
  double best=-2;int glass=0;std::vector<int> a,b;
  for(size_t j=0;j<m.total();++j){
   int k=m.data[j];if(!k)continue;++glass;
   if(r[k]==cv::Vec3d())continue;
   double d=r[k].dot(rays[j]);best=std::max(best,d);
   if(d>=cos(CV_PI/90))a.push_back(j);
   else if(d>=cos(CV_PI/22.5)&&d<=cos(CV_PI/45))b.push_back(j);
  }
  std::cout<<i++<<","<<glass<<",";
  if(best>=-1)std::cout<<acos(std::min(1.,best))*180/CV_PI;
  std::cout<<","<<a.size()<<","<<b.size()<<",";
  if(argc==3&&a.size()>=16&&b.size()>=16){
   auto u=cv::imread(std::string(argv[1])+"/"+rel,0),v=cv::imread(std::string(argv[2])+"/"+rel,0);
   CV_Assert(u.size()==m.size()&&v.size()==m.size());
   auto diff=[&](auto& p){double d=0;for(int j:p)d+=int(u.data[j])-int(v.data[j]);return d/p.size();};
   std::cout<<diff(a)-diff(b);
  }
  std::cout<<"\n";
 }
 return i==5506?0:1;
}
