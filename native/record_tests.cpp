#include "circuit.hpp"
#include <iostream>
using namespace df;
int main(int argc,char** argv) try {
    if (argc<2) throw std::runtime_error("Supply circuits directory.");
    // app.circuit_id() measured independently for each supplied surface and timing line.
    const std::map<std::string,std::string> keys{
        {"Goldstone","c634eb12cc2c1460c05cae6243373e1d"},
        {"Mizuki","fa1fcc27e246930139e321fa3f5841c6"},
        {"Aleph_Park","c6b5b9c92708d8495e4798775f26eb5f"},
        {"Farang","c1fec6b691291dfd5a83504d448559b4"},
        {"Villa","9fa17bb6617cd86891ff5354b2f989ae"},
        {"Clementine","139929faa6a0c589c999bed45c9896b3"},
        {"Sandwort","97321c130ae2d4b15c2e663a87a9a840"},
        {"Mozarelli","586ed8d3c7ed11bbd175904c022f7164"},
        {"Marin_Beach","649b0998ab56191a4db730ac6cbc1e5e"},
        {"Azelia","e537c094f72911a7ea223a1397512391"},
        {"Del_Lago","051cadda58cc89ec763b6154f090fc52"},
        {"Jasmine","a1421fa6eed0f2cc9dfc31d25ea72aeb"},
        {"High_Tor","e5f34345b2179247b72d38d0bbe67e77"},
        {"Adelaide_1995","d4fafb6b17ed643d5cb1dea5afacf5d5"},
        {"Sussy_Circuit_II","2f5f62b93358b8d689591bc13757e10b"},
        {"Mario_Raceway","762cb4ce2bdbd62d18036702571d61cc"},
    };
    int mismatch=0;
    for (auto& [stem,expect]:keys) {
        auto path=resolveCircuit(argv[1],stem);
        auto c=Circuit::load(path,stem=="Adelaide_1995");
        auto key=c.recordKey();
        if (key!=expect) {++mismatch;std::cerr<<stem<<" expected "<<expect<<" got "<<key<<"\n";}
        if (c.decks.empty() && c.route.size()>4) {
            auto q=c.route[c.route.size()/4];c.setStart(q.x,q.y,true);
            if (c.recordKey()==key) throw std::runtime_error("Reversed layout inherited a record.");
        }
    }
    std::cout<<keys.size()-mismatch<<"/"<<keys.size()<<" original circuit record keys match.\n";
    return mismatch?1:0;
} catch (const std::exception& ex) {std::cerr<<ex.what()<<'\n';return 1;}
