#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint rosso=0xba3026,blue=0x20458b,navy=0x192e61,evergreen=0x1c6442;
constexpr Paint white=0xf6f4e9,coal=0x383f41,glass=0x38596b,putty=0xc8c5b7;
constexpr Paint stucco=0xe2cdac,clay=0x9b5439,shale=0x625d5b,meadow=0x719149,moss=0x4f703f;
}

void PeriodScene::imola(){
    // The Santerno runs tight against Tamburello. Maintain the continuous
    // high-speed left and the small margin between the wall and river.
    tribune(35,-27,9,15,true,rosso);
    tribune(171,-26,6,13);
    tribune(-86,-24,4,14);
    banners(-117,-1,7,"IMOLA",rosso);
    banners(46,-1,9,"SAN MARINO",evergreen);
    bridge(215,"DINO FERRARI",rosso);
    // The race direction building with its red-framed, projecting
    // glazed cabin and cantilevered white shade, beside the pit exit.
    auto control=inward(169,36);
    control.box(0,0,-2,7,7,17.41f,0xe1d9c4);
    for(float j:{-1.f,1.f}){
        control.box(j*3.4f,0,-.2f,.53f,7.74f,17.44f,rosso);
        control.box(j*3.4f,0,16.3f,.49f,13.4f,1.41f,rosso);
        for(int i=0;i<5;i++)control.box(j*3.67f,0,i*2.64f+.7f,.14f,5.89f,1.56f,glass);
    }
    for(int i=0;i<2;++i) {
        float z=11.21f+i*3.17f;
        control.box(0,.26f,z,14.23f,12.81f,.65f,rosso);
        control.box(0,.37f,z+.65f,13.6f,11.93f,2.28f,glass,.51f);
        for(int j=-5;j<=5;j++)control.box(j*1.35f,6.41f,z+.62f,.098f,.1f,2.5f,cream);
        control.box(0,.38f,z+2.91f,14.76f,13.1f,.26f,white);
    }
    for(int i=0;i<3;i++)control.box(0,0,17.46f+i*.34f,15.7f-i,13.9f-i,.28f,white);
    panel(control,"IMOLA",rosso,6.12f,1.56f,8.66f,3.61f);
    control.flag(0,1.19f,23.51f,rosso);
    reserve(control.at,10);
    mast(inward(197,49),24);
    shed(inward(44,84),91,17,5.28f,putty,rosso);
    camp(146,76,9,rosso);
    trees(211,417,-1,25,73,9);
    trees(248,467,1,35,82,9);
    for(int j=0;j<8;++j)cottage(inward(278+j*35,119),18,13,2+j%2,stucco,clay);
    banners(392,1,7,"IMOLA",evergreen);
    bridge(480,"GOODYEAR",navy);
    pond(503,866,1,33,25,0x477a6e);
    pond(869,1349,1,36,26,0x54766d);
    trees(441,1291,-1,17,36,5);
    trees(407,1193,-1,39,102,6);
    trees(469,1332,1,19,29,6);
    trees(541,1385,1,71,94,8);
    promenade(556,870,1,0xa8a59d);
    banners(607,1,8,"CAMEL",gold);
    banners(748,1,9,"IMOLA",rosso);
    marshalling(848,1,true);
    marshalling(989,-1);
    bridge(1090,"SAN MARINO",evergreen);
    banners(1210,-1,7,"PIRELLI",0xbf3024);
    tribune(1371,-36,6,10);
    trees(1320,1552,1,24,46,7);
    camp(1510,-58,4,rosso);
    // Tosa hillside and the houses above the tightening uphill left.
    hillside(1664,102,235,109,18,meadow,0x8d9b4e);
    tribune(1572,42,6,10);
    tribune(1669,47,4,14);
    tribune(1758,36,5,12);
    towerCrane(1640,41,20,gold);
    banners(1596,1,8,"AGIP",gold);
    piles(1660,1,28,rosso);
    trees(1705,1981,-1,28,70,8);
    trees(1770,2164,1,49,89,9);
    for(int k:{1766,1840,1915,2052,2110})cottage(inward(k,109),19,13,2,k%2?stucco:0xe8b078,clay);
    for(int k:{1882,2067,2167})cottage(inward(k,-115),16,11,2,cream,clay);
    banners(1981,-1,6,"SAN MARINO",evergreen);
    bridge(2227,"IMOLA",rosso);
    // Piratella drops towards the park. Leave clear windows back over
    // the valley along the downhill section.
    tribune(2312,44,4,9);
    piles(2295,1,22,white);
    trees(2240,2490,1,39,79,8);
    trees(2448,2648,-1,28,62,10);
    hillside(2584,68,212,65,13,meadow,0x819951);
    cottage(inward(2497,103),22,13,2,stucco,clay);
    banners(2484,1,6,"OLIVETTI",blue);
    trees(2635,2966,1,33,88,7);
    trees(2665,3120,-1,50,95,6);
    tribune(2742,-39,4,12);
    tribune(2862,-42,4,14);
    piles(2752,-1,15,white);
    piles(2812,-1,16,rosso);
    banners(2829,-1,6,"AGIP",gold);
    towerCrane(2897,-36,16,rosso);
    bridge(3041,"ACQUE MINERALI",evergreen);
    trees(3006,3280,1,22,55,6);
    for(int k:{3201,3271,3465}) cottage(inward(k,99),17,14,2,stucco,clay);
    tribune(3388,-44,4,11);
    piles(3390,-1,13,rosso);
    piles(3429,1,12,white);
    banners(3440,1,5,"IMOLA",rosso);
    // Variante Alta, descent past the farm gates, Rivazza and the two
    // late changes of direction at the old Variante Bassa.
    camp(3472,-61,7,red);
    trees(3548,3802,-1,21,48,8);
    trees(3600,4112,1,38,79,9);
    for(int j=0;j<4;j++){
        cottage(inward(3651+85*j,99),19,12,2+j%2,0xdebd88,clay);
        shed(inward(3731+92*j,-79),22,10,4.21f,0xbbab8b,clay);
    }
    bridge(3876,"AGIP",gold);
    banners(4012,1,8,"CAMEL",gold);
    hillside(4204,108,293,126,21,meadow,0x91a459);
    tribune(4134,43,5,13);
    tribune(4210,49,4,14);
    tribune(4306,43,5,13);
    for(int j=0;j<10;j++) {
        auto flag=inward(4266+j*6,39);
        flag.flag(0,0,10+j%3,rosso);
    }
    piles(4184,1,23,rosso);
    banners(4325,1,8,"IMOLA",rosso);
    trees(4378,4605,1,55,102,8);
    trees(4412,4655,-1,27,50,8);
    towerCrane(4420,45,16,gold);
    bridge(4618,"SAN MARINO",evergreen);
    tribune(4714,-37,5,11);
    piles(4745,-1,22,white);
    trees(4751,4895,-1,44,77,10);
    banners(4807,-1,8,"GOODYEAR",navy);
    tribune(4886,-31,4,10);
    piles(4941,1,9,red);
}

void PeriodScene::spa() {
    // 1989 had two quite separate pit straights. The newer short grid
    // is level at the top. The old pit lane descends to the Eau Rouge.
    tribune(-49,-38,8,16,true,0x36824e);
    tribune(74,-38,5,14,true);
    banners(-102,-1,9,"SPA",evergreen);
    banners(51,-1,7,"BELGIQUE",0xb4282d);
    bridge(124,"SPA FRANCORCHAMPS",evergreen);
    shed(inward(8,82),94,19,6.2f,putty,evergreen);
    mast(inward(133,43),26);
    camp(-81,97,12,0x3d8254);
    trees(0,203,-1,68,129,8);
    // La Source. Slate roofs above a low brick retaining wall,
    // parked service vehicles and layers of firs behind the hairpin.
    for(int k:{164,208,245,275,296,326}){
        auto s=inward(k,-66);
        cottage(s,18,12,2+k%2,k%2?0xad7660:0xd6c5a8,shale);
    }
    tribune(201,-37,4,12);
    tribune(274,-49,3,9);
    trees(147,408,-1,82,123,7);
    banners(207,-1,5,"CAMEL",gold);
    piles(245,-1,31,white);
    towerCrane(318,-36,19,gold);
    promenade(249,340,-1,0x956f61);
    // Split the row into stepped bays. Each short shallow roof and
    // handrail changes height with the downhill grade.
    for(int k=419;k<=783;k+=10){
        Site s=inward(k,23);
        if(!clear(s,10,10))continue;
        s.box(0,0,-3.5f,9.94f,9.12f,7.23f,0xcebea3);
        s.box(0,0,3.73f,10.14f,10.43f,.34f,white);
        for(float x:{-2.4f,2.4f}){
            s.box(x,4.67f,-.48f,4.34f,.36f,3.68f,0x423e3d);
            s.box(x,4.91f,1.25f,3.97f,.24f,1.84f,k%4?0x9ca497:0x6d766c);
            for(float j=1.44f;j<3;j+=.37f)s.box(x,5.04f,j,3.92f,.07f,.039f,coal);
        }
        for(float x:{-4.79f,-1.59f,1.59f,4.79f})s.box(x,5.13f,4,.091f,.093f,1.16f,steel);
        s.box(0,5.13f,5.12f,10.07f,.089f,.09f,white);
        s.box(0,5.13f,4.61f,10.07f,.089f,.08f,white);
        s.box(0,5.29f,3.32f,10.08f,.25f,.63f,k%40<20?evergreen:rosso);
        if(k%30==9)s.flag(3,-2,8.46f,k%60>29?gold:rosso);
        reserve(s.at,6.2);
        for(int j=k-5;j<k+5;j++)g.ground(at(j,13),at(j+1,13),at(j+1,17.8),at(j,17.8),0x797770,.035f);
    }
    tribune(470,-26,4,11,true);
    tribune(562,-27,6,12,true);
    tribune(667,-29,5,13,true);
    tribune(761,-31,5,12,true,rosso);
    banners(412,-1,6,"SPA",evergreen);
    banners(590,-1,8,"GOODYEAR",navy);
    banners(736,-1,6,"BELGIQUE",rosso);
    trees(400,870,-1,46,134,6);
    hillside(680,-98,363,89,12,moss,meadow);
    bridge(811,"SPA",evergreen,5.9f);
    // Valley floor, old route and steep right up Raidillon. Preserve
    // the blind left crest without a modern tarmac escape fan.
    hillside(955,-69,156,64,14.7f,moss,meadow);
    hillside(989,78,196,77,21,moss,0x668545);
    trees(821,1171,-1,26,46,6);
    trees(873,1158,1,27,46,5);
    trees(918,1391,-1,50,102,7);
    trees(1006,1440,1,48,98,7);
    tribune(902,-27,3,8);
    banners(897,1,4,"CAMEL",gold);
    piles(978,-1,18,white);
    banners(1028,-1,6,"SPA",evergreen);
    marshalling(1087,1,true);
    cottage(inward(1148,-32),17,11,2,0xc1a889,shale);
    cottage(inward(1200,-47),16,10,2,0xb88769,shale);
    mast(inward(1224,-43),24);
    // Kemmel and Les Combes. The uphill straight has a break in the
    // woods for the access road, a grassy bank and the first sight of
    // the high plateau. The downhill forest closes again at Bruxelles.
    for(int side:{-1,1}){
        trees(1218,1837,side,23,61,6);
        trees(1437,1798,side,64,128,7);
        trees(1907,2141,side,33,78,8);
    }
    banners(1309,-1,8,"GOODYEAR",navy);
    bridge(1587,"BELGIQUE",rosso);
    banners(1802,1,7,"SPA",evergreen);
    marshalling(1860,-1,true);
    hillside(2026,71,216,86,9.1f,meadow,0x8d9a4b);
    camp(2118,-65,6,evergreen);
    tribune(2211,-37,5,12);
    tribune(2292,-48,4,12);
    banners(2171,-1,7,"CAMEL",gold);
    piles(2261,-1,26,white);
    towerCrane(2340,37,19,rosso);
    banners(2361,1,6,"SPA",evergreen);
    trees(2240,2566,-1,55,126,7);
    trees(2430,2691,1,27,89,7);
    cottage(inward(2518,-44),23,12,2,stucco,shale);
    hillside(2773,-63,205,73,14,moss,meadow);
    for(int side:{-1,1})trees(2601,2927,side,29,65,7);
    tribune(2873,-47,4,11);
    trees(2929,3170,-1,34,98,6);
    piles(2955,-1,28,white);
    banners(2834,-1,6,"BELGIQUE",rosso);
    hillside(3080,-75,208,105,15,meadow,0x859546);
    trees(3024,3492,1,27,74,7);
    trees(3236,3544,-1,27,61,8);
    bridge(3308,"GOODYEAR",navy);
    banners(3414,1,7,"SPA",evergreen);
    // Pouhon, Fagnes, Stavelot. The close hillside is on the inside
    // of Pouhon. Looking out across the exit reveals the lower valley.
    hillside(3667,-91,267,111,20,moss,0x667f47);
    trees(3481,4017,-1,19,39,6);
    trees(3577,3829,1,43,92,7);
    tribune(3675,49,4,9);
    banners(3620,1,8,"CAMEL",gold);
    trees(3905,4252,1,40,117,7);
    piles(3918,1,19,white);
    banners(4039,-1,5,"SPA",evergreen);
    towerCrane(4242,-32,16,gold);
    trees(4117,4373,-1,24,63,6);
    trees(4265,4581,1,34,86,6);
    tribune(4392,-41,4,10);
    piles(4384,-1,19,white);
    banners(4508,1,6,"BELGIQUE",rosso);
    hillside(4578,-77,192,85,13,moss,meadow);
    trees(4499,4818,-1,32,67,7);
    trees(4601,4987,1,31,98,6);
    cottage(inward(4810,-57),16,13,2,0xae785f,shale);
    camp(4952,-59,5,rosso);
    banners(4808,-1,6,"GOODYEAR",navy);
    bridge(5109,"SPA",evergreen);
    // Two long cuts through the spruce forest, broken by small banks
    // at Blanchimont and the open approach to the original Bus Stop.
    trees(5040,5632,-1,21,63,5);
    trees(5080,5781,1,22,65,5);
    trees(5240,6031,-1,69,128,7);
    trees(5613,6410,-1,24,51,5);
    trees(5680,6241,1,31,93,6);
    trees(6250,6592,1,45,106,7);
    banners(5398,-1,6,"SPA",evergreen);
    hillside(5520,95,361,105,13,moss,meadow);
    marshalling(5709,1,true);
    banners(5785,1,6,"CAMEL",gold);
    banners(6009,1,6,"BELGIQUE",rosso);
    piles(6032,1,16,white);
    hillside(6196,-94,209,86,16,moss,meadow);
    bridge(6296,"GOODYEAR",navy);
    tribune(6469,-39,4,10);
    tribune(6544,41,4,11);
    piles(6524,1,12,white);
    piles(6564,-1,15,evergreen);
    piles(6661,-1,14,white);
    towerCrane(6620,47,17,gold);
    banners(6614,1,6,"SPA",evergreen);
    trees(6510,6768,-1,39,86,8);
    tribune(6782,-34,4,11);
    banners(6769,-1,6,"MARTINI",navy);
}

void PeriodScene::monza(){
    // Concrete high-speed oval. The road circuit runs through a clear
    // span below the north curve on its way from Lesmo to Ascari.
    // Dimensions in this local survey are reconstructed, including the
    // taper of the banking at the ends of the parabolic sections.
    auto oval=[&](Pt centre,double first,double last,bool north){
        constexpr double radius=320;
        const int spans=int(std::ceil((last-first)*radius/5.7));
        const float throat=g.alt(at(3265))+6.85f;
        auto xy=[&](int i,float r) {
            double a=std::lerp(first,last,double(i)/spans);
            return centre+Pt{std::cos(a),std::sin(a)}*(radius+r);
        };
        auto deck=[&](int i,float r,float lift=0.f) {
            const auto here=xy(i,0);
            const float f=std::min({1.f,i/32.f,(spans-i)/32.f});
            const float bank=f*f*(3-2*f);
            const float approach=north?std::clamp(1.f-(float((here-at(3265)).length())-34)/145,0.f,1.f):0;
            float z=std::lerp(g.alt(here)+.57f+bank*.89f,throat,approach*approach*(3-2*approach));
            return v3(xy(i,r),z+(r+6)*.70f*bank+lift);
        };
        for(int i=0;i<spans;++i){
            auto strip=[&](float l,float h,float m,float q,Paint colour,float tone=1.f) {
                g.quad(deck(i,l,h),deck(i,m,q),deck(i+1,m,q),deck(i+1,l,h),colour,0,tone);
            };
            const float weather=.86f+g.rand()*.13f;
            for(int j=0;j<4;++j) {
                float r=-6+j*3.f;
                strip(r,0,r+2.966f,0,j==0?0x908e77:0xada898,weather);
                strip(r+2.966f,0,r+3,0,0x625e57);
                if((i+j)%6==0)strip(r+.4f,.02f,r+.66f,.02f,0x787463);
            }
            strip(-6,-.74f,-6,0,0x938f82);
            strip(6,0,6,-.74f,0xa9a897);
            strip(6,-.74f,-6,-.74f,0x676358);
            strip(6,.12f,6,1.02f,0x7d827b);
            strip(5.94f,1.02f,6.15f,1.02f,0xb6b3a8);
            strip(-6.02f,0,-6.02f,.35f,0xaaa99c);
            const auto base=xy(i,0);
            if (i%3==0) reserve(base,10.3);
            beam(deck(i,5.99f),deck(i,5.99f,1.1f),.09f,0x59544c);
            if (north && (base-at(3265)).length()<25)continue;
            for(float r:{-4.9f,4.9f}){
                Site pier(g,xy(i,r),normalise(base-centre));
                const float h=deck(i,r).z-pier.base-.49f;
                if(h<=0 || !clear(pier,1,1,1))continue;
                pier.box(0,0,-1.7f,.47f,.93f,h+1.7f,0x9b9887);
                pier.box(0,0,h-.95f,.68f,1.73f,.57f,0x797b71);
                if(r>0 && h>3)beam(pier.p(0,0,.02f),deck(i,-1,-.62f),.25f,0x858176,4);
            }
        }
    };
    oval({986,823},1.98,4.71239,true);
    oval({2030,823},-1.5708,.98,false);
    // Nearly level back straight of the oval, on the other side of
    // the trees from the Gran Premio road.
    for(int x=986;x<2030;x+=9){
        auto p=[&](int k,double b){return g.road({double(std::min(k,2030)),503.+b},b>=5.0 && b<6?.251f:.22f);};
        g.quad(p(x,-6),p(x+9,-6),p(x+9,6),p(x,6),0x878672);
        g.quad(p(x,5),p(x+9,5),p(x+9,5.21),p(x,5.21),0xe7e2c9);
        reserve({x+4.,503},8);
    }

    // The low pit frontage and older timing cabin sit across from the
    // covered tribuna, before the timing line in the imported layout.
    auto clock=inward(-28,35.9);
    clock.box(0,0,-1,10,7,11.74f,0xe4dfc5);
    for(float z:{5.16f,8.74f,12.32f}) {
        clock.box(0,.3f,z,11.9f,8.86f,.42f,0xe2dfd1);
        clock.box(0,1.3f,z+.42f,11.5f,6.14f,2.26f,glass,.49f);
        for(int j=-5;j<=5;j++)clock.box(1.13f*j,4.39f,z+.38f,.07f,.10f,2.4f,cream);
        clock.box(0,.2f,z+2.69f,11.61f,8.94f,.89f,evergreen);
    }
    panel(clock,"MONZA",rosso,10.2f,1.69f,3.82f,3.62f);
    for(int j=-1;j<=1;++j) clock.flag(4.61f*j,1,19.72f,j==-1?evergreen:j?rosso:white);
    reserve(clock.at,9);
    for(int i=-1;i<=1;i++){
        tribune(143*i,-27,8,17,i==0,i>0?evergreen:rosso);
        banners(143*i-44,-1,10,i==0?"ITALIA":"MONZA",i>0?evergreen:rosso);
    }
    trees(-325,331,-1,40,91,4);
    trees(25,373,1,40,76,5);
    tribune(167,37,8,12);
    bridge(309,"AGIP",gold);
    banners(367,-1,10,"CAMEL",gold);
    cottage(inward(438,-39),18,13,2,stucco,clay);
    // Four distinct apexes at the first variante. The exit runs close
    // to the outside wall of the disused track.
    tribune(552,-31,5,13,false,evergreen);
    tribune(629,46,4,15,false,rosso);
    tribune(701,-41,5,12,false,white);
    piles(615,1,17,rosso);
    piles(653,-1,14,white);
    piles(734,1,14,evergreen);
    piles(776,-1,16,rosso);
    towerCrane(653,65,25,gold);
    banners(566,1,8,"MAGNETI",blue);
    banners(680,-1,6,"MONZA",rosso);
    banners(773,-1,5,"FIAT",blue);
    trees(410,853,-1,53,103,6);
    trees(830,1397,1,21,69,5);
    trees(860,1469,-1,22,55,5);
    trees(1051,1701,-1,61,98,7);
    marshalling(1156,-1,true);
    banners(1198,-1,6,"AGIP",gold);
    trees(1360,1823,1,25,66,5);
    trees(1465,1821,-1,23,56,6);
    cottage(inward(1465,49),15,8,2,stucco,clay);
    bridge(1599,"GOODYEAR",navy);
    // Variante della Roggia and the two original, fast Lesmos.
    tribune(1835,49,5,12,false,rosso);
    tribune(1925,-44,4,11,false,evergreen);
    banners(1794,1,6,"ITALIA",evergreen);
    piles(1883,1,16,rosso);
    piles(1921,-1,12,white);
    camp(2006,48,3,clay);
    trees(1948,2332,1,22,84,5);
    trees(2053,2641,-1,27,65,5);
    trees(2305,2864,1,25,61,5);
    banners(2206,-1,9,"AGIP",gold);
    tribune(2245,-35,3,9);
    cottage(inward(2409,46),13,9,2,0xe0bd8a,clay);
    tribune(2554,-40,4,11);
    banners(2564,-1,7,"GOODYEAR",navy);
    trees(2631,3117,-1,24,69,5);
    trees(2774,3174,1,21,54,5);
    bridge(2810,"MONZA",rosso);
    banners(2907,1,5,"FIAT",blue);
    trees(3111,3519,-1,19,51,5);
    trees(3370,3586,1,23,59,5);
    banners(3305,1,7,"AGIP",gold);
    // Offset rostra at Ascari and a series of terraces overlooking the
    // braking zone and widening exit radius at Parabolica.
    towerCrane(3610,-51,23,gold);
    tribune(3601,55,5,13,false,rosso);
    tribune(3741,-49,5,14,false,evergreen);
    tribune(3864,54,6,13,false,rosso);
    piles(3661,1,19,rosso);
    piles(3771,-1,21,white);
    piles(3841,1,15,evergreen);
    banners(3576,1,6,"GOODYEAR",navy);
    banners(3720,-1,7,"MONZA",rosso);
    banners(3846,1,9,"ITALIA",evergreen);
    trees(3621,4023,-1,57,83,6);
    trees(3579,3910,1,53,76,6);
    trees(3909,4659,-1,23,64,5);
    trees(3918,4236,1,22,41,6);
    paddock(inward(4386,80),26);
    van(inward(4332,47),white,true);
    mast(inward(4523,45),21);
    bridge(4247,"FIAT",blue);
    banners(4416,-1,10,"MARTINI",navy);
    tribune(4692,-31,7,12);
    tribune(4860,-49,5,16);
    tribune(4917,-56,4,14);
    tribune(4973,-54,5,15);
    tribune(5096,-48,5,12);
    trees(4691,5248,1,32,93,5);
    trees(4712,5403,-1,59,107,5);
    marshalling(4742,1,true);
    banners(4827,-1,7,"AGIP",gold);
    banners(4956,-1,7,"MONZA",rosso);
    banners(5084,-1,8,"FIAT",blue);
    piles(4899,-1,22,white);
    towerCrane(4937,-68,21,rosso);
    bridge(5321,"ITALIA",evergreen);
    tribune(5403,-30,6,12);
    camp(5392,65,6,rosso);
    trees(5361,5528,-1,49,86,6);
    banners(5432,-1,6,"MONZA",rosso);
}

void PeriodScene::hockenheim(){
    constexpr Paint ultramarine=0x1f479b,signal=0xc73624;
    // West side of the Motodrom, ending at the abrupt transition
    // between the stands, Nordkurve gravel and the first forest ride.
    tribune(-19,-28,10,16,true,ultramarine);
    tribune(139,-30,8,17,true,white);
    tribune(236,-38,4,15,false,signal);
    tribune(292,-46,4,16,false,ultramarine);
    tribune(334,-48,4,15,false,white);
    tribune(419,-37,6,15,false,signal);
    mast(inward(184,-56),29,true);
    mast(inward(404,-69),25,true);
    shed(inward(158,46),21,13,4.8f,white,ultramarine);
    camp(216,68,6,ultramarine);
    banners(-87,-1,10,"HOCKENHEIM",ultramarine);
    banners(74,-1,11,"BOSCH",signal);
    bridge(197,"SACHS",ultramarine);
    banners(253,-1,7,"AGIP",gold);
    banners(342,-1,6,"GOODYEAR",navy);
    piles(299,-1,24,signal);
    towerCrane(383,41,24,signal);
    // The two rows next to the Armco define the quick approach and the
    // shadow of the clearing. Each gap is kept for the access roads,
    // marshal shelters and truck exits at the three braking zones.
    auto forest=[&](int a,int b,int side) {
        trees(a,b,side,15,26,5);
        trees(a+9,b,side,26,47,7);
        trees(a+20,b,side,48,89,10);
    };
    forest(434,1821,-1);
    forest(422,1851,1);
    hillside(753,58,275,72,5,0x546b37,0x647d47);
    banners(636,1,6,"AGFA",ultramarine);
    marshalling(760,-1,true);
    bridge(979,"GOODYEAR",navy);
    banners(1126,-1,8,"SHELL",signal);
    marshalling(1290,-1);
    shed(inward(1477,31),10,6,3.15f,putty,evergreen);
    van(inward(1492,24),white);
    reserve(at(1492,24),5);
    bridge(1620,"BOSCH",signal);
    // Clark chicane and the short buried continuation of the straight.
    tribune(1913,-44,4,9);
    trees(1820,2100,-1,53,92,6);
    trees(1844,2086,1,42,76,6);
    piles(1932,-1,13,signal);
    piles(1986,1,16,white);
    piles(2072,-1,14,ultramarine);
    banners(1870,-1,7,"SACHS",ultramarine);
    banners(1985,1,6,"AGIP",gold);
    towerCrane(1982,-54,23,signal);
    marshalling(2106,1,true);
    forest(2110,3094,-1);
    forest(2118,3114,1);
    banners(2275,1,6,"CAMEL",gold);
    hillside(2361,-49,207,53,8,0x52683a,0x758348);
    marshalling(2510,-1);
    bridge(2718,"AGFA",ultramarine);
    banners(2872,-1,8,"BOSCH",signal);
    // The quick 1980s Ostkurve kink leads into one sustained right-hand arc.
    trees(3078,3574,-1,43,80,5);
    trees(3130,3427,1,27,75,6);
    tribune(3170,-42,4,9,false,signal);
    piles(3202,1,13,ultramarine);
    piles(3244,-1,22,white);
    shed(inward(3307,32),17,6,3.2f,0xbca479,evergreen);
    mast(inward(3322,28),16);
    banners(3162,-1,6,"GOODYEAR",navy);
    banners(3239,-1,6,"HOCKENHEIM",ultramarine);
    banners(3412,-1,9,"BOSCH",signal);
    marshalling(3457,-1,true);
    forest(3520,4430,-1);
    forest(3491,4435,1);
    hillside(3893,53,243,59,6,0x627542,0x77904b);
    banners(3760,1,7,"SACHS",ultramarine);
    bridge(4129,"CAMEL",gold);
    shed(inward(4242,-33),13,7,3.1f,0xb3b69f,ultramarine);
    marshalling(4301,1);
    // The last braking zone in the trees before the stadium.
    trees(4431,4721,1,42,95,6);
    trees(4422,4759,-1,47,81,6);
    tribune(4510,46,4,11,false,ultramarine);
    tribune(4623,-48,5,10);
    towerCrane(4532,-41,18,gold);
    piles(4545,1,15,signal);
    piles(4609,-1,18,white);
    piles(4695,1,11,signal);
    banners(4471,1,8,"AGIP",gold);
    banners(4592,-1,7,"GOODYEAR",navy);
    forest(4755,5454,-1);
    forest(4739,5429,1);
    bridge(4936,"SACHS",ultramarine);
    banners(5169,1,6,"AGFA",ultramarine);
    marshalling(5265,-1,true);
    bridge(5427,"HOCKENHEIM",ultramarine);
    // The grandstands turn with the circuit. Colour bands mark the breaks
    // around the Sachs-Kurve. Floodlight towers rise over the upper rows.
    tribune(5523,-39,7,14,false,signal);
    tribune(5629,-50,6,17,false,white);
    tribune(5752,43,7,16,false,ultramarine);
    tribune(5864,39,5,15,false,white);
    tribune(5932,42,4,17,false,signal);
    tribune(5960,46,3,18,false,ultramarine);
    tribune(5985,46,3,18,false,white);
    tribune(6010,46,3,18,false,signal);
    tribune(6034,46,3,18,false,ultramarine);
    tribune(6080,30,4,15,false,white);
    tribune(6181,-34,3,11,false,signal);
    tribune(6314,-38,5,16,false,ultramarine);
    tribune(6372,-42,5,18,false,white);
    tribune(6430,-41,6,17,false,signal);
    tribune(6491,-41,5,18,false,ultramarine);
    tribune(6542,-37,4,18,false,white);
    tribune(6638,-31,7,16,false,signal);
    for(int k:{5516,5657,5777,5922,5979,6035,6367,6456,6539,6668})
        mast(inward(k,k<=5657 || k>6200?-64:68),k%2?24:28,true);
    banners(5599,-1,7,"SACHS",ultramarine);
    banners(5755,1,9,"AGFA",ultramarine);
    banners(5914,1,7,"BOSCH",signal);
    banners(5963,1,9,"SACHS",ultramarine);
    banners(6034,1,6,"GOODYEAR",navy);
    piles(6000,1,24,ultramarine);
    towerCrane(5796,-31,20,gold);
    marshalling(6103,-1,true);
    banners(6185,1,7,"CAMEL",gold);
    banners(6332,-1,6,"HOCKENHEIM",ultramarine);
    piles(6345,-1,17,signal);
    banners(6465,-1,8,"SACHS",ultramarine);
    bridge(6574,"BOSCH",signal);
    trees(5813,5961,1,65,116,7);
    trees(6268,6538,-1,64,99,7);
}
} // namespace df::graphics::grounds
