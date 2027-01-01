#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::graphics::grounds {
namespace {
struct Range {
    // Heights above the local plain, starting east and turning towards
    // survey south. These are skyline studies, not topographic surveys.
    std::array<float,12> rim;
    Paint foot,summit,distant;
    float broken;
};
constexpr Range relief[]={
    {{81,102,84,29,30,44,89,106,52,62,94,81},0x405b41,0x657d60,0x758b93,.21f}, // Rio
    {{13,21,36,52,71,43,19,10,7,9,12,13},0x69834b,0x8a9953,0x7e9578,.13f},         // Santerno
    {{54,3,1,1,1,48,153,283,325,348,275,192},0x736f59,0x819173,0xa4a096,.24f},     // Monaco
    {{34,41,66,42,38,37,23,41,42,31,46,42},0x788258,0x8a897a,0x9e9da0,.23f},       // Mexico
    {{24,37,48,39,34,20,28,39,36,47,65,52},0xaa815e,0xbd9b7e,0xc4b09f,.29f},      // Phoenix
    {{9,6,5,5,4,5,6,8,13,27,11,10},0x546d42,0x71864b,0x698775,.12f},               // St Lawrence
    {{39,44,30,22,11,16,53,94,114,73,68,49},0x5e713f,0x868266,0x9ca09f,.26f},
    {{7,8,9,10,9,13,14,11,7,6,8,8},0x637b44,0x819951,0x7b8e74,.08f},
    {{13,14,15,12,13,17,17,15,14,13,15,16},0x2e5036,0x416446,0x557b64,.10f},
    {{42,38,26,21,31,52,73,63,58,46,47,36},0x81804c,0xa29c58,0x819277,.16f},
    {{78,71,87,108,102,84,87,93,76,69,68,55},0x355b39,0x527346,0x708579,.13f},
    {{13,14,13,14,12,13,15,13,16,14,15,14},0x415f35,0x617046,0x819778,.09f},
    {{37,21,12,8,15,24,31,55,78,114,126,69},0x7a844e,0x8f9061,0x89978d,.21f},
    {{47,58,31,21,17,18,24,28,31,40,48,51},0x9a824c,0xbfaa65,0xa99c7f,.17f},
    {{15,17,29,27,36,70,101,115,88,39,27,18},0x4a6740,0x74874c,0x7a8a89,.18f}
};
}

// Tree lines are defined in metres of the racing survey. Irregular
// separations produce gaps at the edge of a wood, interleaved with
// further stands behind. The final scatter checks walls and buildings.
void PeriodScene::trees(int first,int last,int side,float from,float to,int step) {
    for(int k=first;k<last;k+=step) {
        const int t=k+int(g.rand()*step);
        const float offset=from+(to-from)*g.rand();
        g.planting.push_back(at(t,side*std::max(rail(t,side)+3.1f,offset)));
    }
}

// Individual cuttings and banks. Taper the ends into the field, keeping
// the footprint clear of both the course and any nearby return leg.
void PeriodScene::hillside(int k,float offset,float width,float depth,float height,Paint low,Paint high) {
    auto s=inward(k,offset);
    constexpr int samples=Bank::steps,rings=Bank::rings;
    auto& surface=g.bankside.emplace_back(Bank{s.at,s.face,width,depth,{}});
    std::array<std::array<Vec,rings+1>,samples+1> bank{};
    float phase=g.rand()*6.28f;
    for(int i=0;i<=samples;++i) {
        float x=2.f*i/samples-1;
        for(int j=0;j<=rings;++j) {
            float y=2.f*j/rings-1;
            auto q=s.xy(x*width*.5f,y*depth*.5f);
            const float hump=std::max(0.f,1-x*x-y*y);
            float h=height*std::pow(hump,.68f)*(1.f+.16f*std::sin(phase+x*5+y*2)+.043f*g.rand());
            if(g.cell(q)>0 || !clear(Site(g,q,s.face),7,7,0))h=0;
            bank[i][j]=g.road(q,h-.21f);
            surface.heights[i][j]=bank[i][j].z;
        }
    }
    for(int i=0;i<samples;++i) for(int j=0;j<rings;++j){
        auto& a=bank[i];auto& b=bank[i+1];
        const Paint paint=(j>3 && j<10)?high:low;
        const float f=.981f+.037f*g.rand();
        g.quad(a[j],b[j],b[j+1],a[j+1],paint,0,f);
        if((round==2 || round==9 || round==11 || round==12 || round==15) && j<11 && i%2==0 && j%2==1){
            auto p=(a[j]+b[j+1])*.5f;
            if(p.z>g.alt({p.x,p.y})+1.1f)g.groves.push_back({p.x,p.y});
        }
    }
}

void PeriodScene::landscape() {
    const auto& r=relief[round-1];
    Pt center{c.width*.5,c.height*.5};
    std::mt19937 seed(16743+round);
    auto noise=[&]{return float(seed()>>8)/8388608.f-1;};
    // Secondary woods beyond the authored rows. Their distribution is
    // irregular and tied to the land use, with the water and airfields
    // kept clear. Low-resolution crowns fill in the distant canopy.
    auto scatter=[&](int a,int b,int side,int step,float lo,float hi) {
        for (int k=a;k<b;k+=step) {
            int u=k+int((seed()%100)*step*.01);
            float d=lo+(hi-lo)*float(seed()%997)/997.f;
            g.groves.push_back(at(u,side*(rail(u,side)+d)));
        }
    };
    auto wood=[&](Pt origin,float width,float depth,int spacing,int amount) {
        for(int j=0;j<amount;++j){
            auto p=origin+Pt{noise()*width*.5,noise()*depth*.5};
            if(spacing>0 && std::abs(std::sin(p.x/spacing)+std::cos(p.y/(spacing*1.7)))<.4)continue;
            g.groves.push_back(p);
        }
    };
    switch(round){
    case 1:
        scatter(680,1686,-1,4,47,109);
        scatter(1841,3310,1,7,59,128);
        scatter(3445,4617,-1,5,57,136);
        scatter(119,776,1,9,51,93);
        break;
    case 2:
        scatter(230,1375,-1,3,27,101);
        scatter(539,1299,1,4,69,123);
        for(int side:{-1,1}){
            scatter(1437,2167,side,6,32,97);
            scatter(2218,3968,side,6,43,128);
            scatter(3921,4728,side,6,58,101);
        }
        break;
    case 4:
        scatter(252,1207,-1,6,48,117);
        scatter(1257,2182,1,6,35,103);
        scatter(1205,3157,-1,4,37,88);
        scatter(2409,3698,1,7,33,96);
        break;
    case 6:
        scatter(796,1528,-1,5,33,59);
        scatter(1883,2657,-1,4,18,52);
        scatter(2877,3973,1,6,26,62);
        break;
    case 7:
        scatter(742,3003,-1,4,76,142);
        scatter(910,1733,1,7,58,116);
        scatter(2465,2804,1,6,44,116);
        break;
    case 8:
        scatter(533,991,-1,6,78,153);
        scatter(2383,2911,-1,8,85,173);
        scatter(3250,3860,-1,9,58,164);
        break;
    case 9:
        for(int side:{-1,1}) {
            scatter(449,5490,side,4,21,65);
            scatter(330,5560,side,3,61,155);
        }
        wood({1372,486},1585,583,87,2082);
        break;
    case 10:
        scatter(348,1424,-1,6,70,135);
        scatter(1591,2115,-1,5,59,129);
        scatter(2312,3531,-1,7,77,141);
        break;
    case 11:
        for(int side:{-1,1}) {
            scatter(651,2336,side,4,37,120);
            scatter(2503,5106,side,5,59,148);
            scatter(4978,6487,side,3,38,129);
        }
        scatter(175,715,-1,4,60,125);
        scatter(285,709,1,3,51,130);
        break;
    case 12:
        for(int side:{-1,1}) {
            scatter(142,3930,side,4,29,100);
            scatter(321,4845,side,4,89,184);
            scatter(4601,5490,side,4,65,136);
        }
        wood({1217,551},2110,913,69,4224);
        wood({819,668},480,474,36,879);
        break;
    case 13:
        scatter(309,887,-1,6,71,141);
        scatter(1042,1726,1,8,61,102);
        scatter(2625,3427,-1,4,41,109);
        break;
    case 14:
        scatter(467,1012,-1,9,71,152);
        scatter(1918,2741,-1,9,53,115);
        scatter(2761,3377,1,10,56,138);
        break;
    case 15:
        scatter(761,1821,-1,6,74,122);
        for(int side:{-1,1})scatter(2144,4807,side,4,55,156);
        break;
    }
    // Two distinct folds. The low layer seals the outer edge of the
    // ground mesh, including in steep valleys and from the track camera.
    constexpr int samples=384;
    using Ridge=std::array<Vec,5>;
    for(int layer:{1,0}){
        std::array<Ridge,samples+1> chain;
        for(int i=0;i<samples;++i){
            const float t=float(i)*tau/samples;
            Pt ray{std::cos(t),std::sin(t)};
            const float u=float(i)*12/samples;
            const int a=int(u),b=(a+1)%12;
            const auto phase=u-a;
            const float high=std::lerp(r.rim[a],r.rim[b],phase*phase*(3-2*phase));
            const float lift=high*(1.0f+r.broken*(std::sin(t*11+round+layer*4)+.43f*std::sin(t*27+layer)+
                              .19f*std::cos(t*53+round)+.22f*noise()));
            const float radius=float(std::min(center.x/std::max(.00001,std::abs(ray.x)),
                                              center.y/std::max(.00001,std::abs(ray.y))));
            const float foot=g.alt(center+ray*radius);
            float distance=layer?389:136;
            float span=(layer?315.f:205.f)*(1+.15f*std::cos(t*9)+.08f*noise());
            const float elevation=lift*(layer?1.03f:(round==1?.30f:.43f));
            auto point=[&](float d,float z){return v3(center+ray*(radius+distance+span*d),foot+z);};
            chain[i]={point(0,-6.f),point(.37f,elevation*.28f),point(.79f,elevation*(.84f+.06f*noise())),
                      point(1,elevation),point(1.41f,-16)};
        }
        chain[samples]=chain[0];
        for(int i=0;i<samples;++i) for(int j=0;j<4;++j){
            const auto& a=chain[i];const auto& b=chain[i+1];
            float gradient=1.f+.042f*noise()+.045f*std::sin(float(i)*.31f);
            const Paint colour=layer?r.distant:(j<2?r.foot:r.summit);
            g.quad(a[j],a[j+1],b[j+1],b[j],colour,0,gradient);
        }
    }
}
} // namespace df::graphics::grounds
