// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (c) 2026 Ayman Mohammed. Links ORB-SLAM3 (GPL-3.0), so this file is GPL, not MIT. See v6/COPYING.
#include "System.h"
#ifdef SOLAR_MAP_ID
// Read System's private Atlas pointer (explicit-instantiation access rule) to print the active map id.
// shortcut: relies on the member name mpAtlas; upgrade if ORB-SLAM3 adds a public getter
template<typename Tag,typename Tag::type M> struct Rob{friend typename Tag::type get(Tag){return M;}};
struct AtlasTag{typedef ORB_SLAM3::Atlas* ORB_SLAM3::System::*type;friend type get(AtlasTag);};
template struct Rob<AtlasTag,&ORB_SLAM3::System::mpAtlas>;
#endif
#ifdef SOLAR_FAST_ORB
#include "../v87/vocabulary.hpp"
#define SOLAR_EOL char(10)
#else
#define SOLAR_EOL std::endl
#endif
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
  out<<stamp<<" "<<slam.GetTrackingState()<<" "<<p.translation().transpose()<<" "<<p.unit_quaternion().coeffs().transpose()
#ifdef SOLAR_MAP_ID
     <<" "<<(slam.*get(AtlasTag()))->GetCurrentMap()->GetId()
#endif
     <<SOLAR_EOL;
 }
 slam.Shutdown();
 return 0;
}
