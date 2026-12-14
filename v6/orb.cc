#include "System.h"
#include <fstream>
#include <iomanip>
int main(int argc,char **v){
 if(argc!=6)return 2;
 cv::setNumThreads(1);
 bool mono=std::string(v[3])=="mono";
 ORB_SLAM3::System slam(v[1],v[2],mono?ORB_SLAM3::System::MONOCULAR:ORB_SLAM3::System::RGBD,false);
 std::string root=v[4],stamp,file;
 std::ifstream input(root+"/rgb.txt");
 std::ofstream out(v[5]);
 out<<std::setprecision(17);
 while(input>>stamp>>file){
  double t=std::stod(stamp);
  cv::Mat im=cv::imread(root+"/"+file);
  if(im.empty())return 3;
  Sophus::SE3f tf;
  if(mono)tf=slam.TrackMonocular(im,t);
  else {
   cv::Mat d=cv::imread(root+"/depth/"+stamp+".png",-1);
   if(d.empty())return 4;
   tf=slam.TrackRGBD(im,d,t);
  }
  auto p=tf.inverse();
  out<<stamp<<" "<<slam.GetTrackingState()<<" "<<p.translation().transpose()<<" "<<p.unit_quaternion().coeffs().transpose()<<std::endl;
 }
 slam.Shutdown();
 return 0;
}
