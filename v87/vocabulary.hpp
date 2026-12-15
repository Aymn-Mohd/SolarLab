// Private little-endian ORB vocabulary cache. No changes to the installed ORB library.
#include <cstdint>
namespace DBoW2 {
template<> bool TemplatedVocabulary<cv::Mat,FORB>::loadFromTextFile(const std::string &path) {
 std::ifstream in(path,std::ios::binary);
 uint32_t h[6];
 if(!in.read((char*)h,sizeof h)||h[0]!=0x37424c53||h[1]!=10||h[2]!=6||h[3]||h[4]||!h[5]||h[5]>1111110)return false;
 m_k=h[1];m_L=h[2];m_scoring=ScoringType(h[3]);m_weighting=WeightingType(h[4]);
 createScoringObject();m_nodes.clear();m_words.clear();m_nodes.resize(h[5]+1);m_nodes[0].id=0;
 for(unsigned i=1;i<=h[5];++i){
  auto &node=m_nodes[i];uint32_t parent;uint8_t leaf;double weight;
  node.descriptor.create(1,32,CV_8U);
  if(!in.read((char*)&parent,4)||parent>=i||!in.read((char*)&leaf,1)||leaf>1||
     !in.read((char*)node.descriptor.data,32)||!in.read((char*)&weight,8)||!std::isfinite(weight))return false;
  node.parent=parent;node.id=i;node.weight=weight;m_nodes[parent].children.push_back(i);
  if(leaf){node.word_id=m_words.size();m_words.push_back(&node);}
 }
 std::cerr<<"SLB7 binary vocabulary "<<m_words.size()<<" words\n";
 return in.peek()==EOF && !m_words.empty();
}
}
