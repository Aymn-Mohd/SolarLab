#include <cassert>
#include <cmath>
#include <vector>
#include "../v85/ray.cpp"
int main(){
 std::vector<double> field(385*385,0);
 double box[8]={},d;
 for(double x: {17.01,25.,32.,34.,-17.})
 for(double y: {3.,-19.,35.})
 for(double sign: {-1.,1.}){
  double ray[]={x,y,1.,sign,0.,-.1};
  scan(box,0,field.data(),ray,1,&d);
  assert(std::abs(d-10)<.00004);
 }
}
