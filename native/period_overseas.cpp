#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint white=0xf1eee0,slate=0x404c51,green=0x197248,blue=0x204e96,navy=0x17366b;
constexpr Paint roof=0x9e5535,ochre=0xd29c58,glass=0x456676,warm=0xe6d7b9,mint=0x90ae9c,alloy=0x929798;

// Frusta are also used for open, spoked roofs and the circular galleries
// on the old Expo pavilions. Each ring has its own actual depth.
void ring(Site s,float u,float v,float bottom,float top,float r0,float r1,Paint colour,int sides=32) {
    auto edge=[&](int i,float z,float r){
        return s.p(u+r*std::cos(i*tau/sides),v+r*std::sin(i*tau/sides),z);
    };
    for(int i=0;i<sides;i++)
        s.park.quad(edge(i,bottom,r0),edge(i+1,bottom,r0),edge(i+1,top,r1),edge(i,top,r1),colour,.13f);
}

void pool(Park& g,Pt a,Pt b,Pt c,Pt d,float level,Paint paint,int slices) {
    const Pt direction=b-a,side=c-d;
    for (int i=0;i<slices;i++) {
        const auto u=a+direction*(double(i)/slices),v=d+side*(double(i)/slices);
        g.quad(v3(u,level),v3(v,level),v3(v+side*(1./slices),level),v3(u+direction*(1./slices),level),
               paint,.55f,.97f+.06f*g.rand());
        for(int j=0;j<18;++j) {
            auto p=u+(v-u)*g.rand()+direction*(g.rand()/slices);
            auto longEdge=normalise(direction)*(1+g.rand()*5);
            auto shortEdge=normalise(v-u)*(.18+g.rand()*.26);
            g.quad(v3(p,level+.02f),v3(p+longEdge,level+.02f),v3(p+longEdge+shortEdge,level+.02f),
                   v3(p+shortEdge,level+.02f),0x9db3ae,.7f,.76f+.22f*g.rand());
        }
    }
}
} // namespace

void PeriodScene::brazil(){
    // Jacarepaguá. The grid and the return straight run almost side by
    // side, a narrow fan of metal bleachers facing the garages. Keep
    // the sightline across the flat centre to the lagoon and Barra.
    tribune(-45,-26,10,17,true,green);
    tribune(107,-27,7,16,false,0xd6a529);
    tribune(228,-32,6,13);
    tribune(364,-44,5,11);
    tribune(538,-41,4,9);
    banners(-214,-1,9,"RIO",green);
    banners(-44,-1,7,"BRASIL",0x19498e);
    banners(83,-1,10,"RIO",green);
    bridge(254,"JACAREPAGUA",green);
    // Timing drum and radio lattice beyond the end of the garage row.
    auto relay=inward(165,34);
    ring(relay,0,0,-.95f,4.5f,3.8f,3.8f,white);
    for(int j=0;j<2;++j) {
        float z=4.5f+j*3.02f;
        ring(relay,0,0,z,z+.53f,6.4f,6.46f,j?green:cream);
        ring(relay,0,0,z+.53f,z+2.73f,5.4f,5.86f,glass);
        ring(relay,0,0,z+2.73f,z+3.04f,6.52f,6.52f,white);
        for(int i=0;i<20;i++) {
            float u=i*tau/20;
            beam(relay.p(5.42f*std::cos(u),5.42f*std::sin(u),z+.47f),
                 relay.p(5.89f*std::cos(u),5.89f*std::sin(u),z+2.74f),.077f,white,4);
        }
    }
    ring(relay,0,0,10.54f,10.67f,6.55f,0,green);
    relay.flag(-1,0,15.44f,green);
    reserve(relay.at,7);
    mast(inward(140,45),32);
    camp(15,78,14,green);
    shed(inward(-95,97),47,26,6.4f,warm,0xa56d44);
    shed(inward(35,105),68,24,5.7f,white,green);
    paddock(inward(106,117),13);
    towerCrane(448,-36,14,0xcba236);
    // Carlos Pace and the folded inner loop. Riders can see the opposite
    // strip of asphalt through gaps in the low masonry and palm clumps.
    trees(460,893,-1,44,94,21);
    banners(506,-1,7,"GOODYEAR",navy);
    banners(793,1,6,"BRASIL",green);
    piles(883,1,31,white);
    tribune(889,45,4,10);
    bridge(1127,"RIO",blue);
    trees(1130,1456,1,42,84,18);
    trees(1220,1456,-1,36,52,24);
    camp(1324,50,6,ochre);
    banners(1320,1,8,"IPIRANGA",0x2469ad);
    mast(inward(1587,25),21,true);
    tribune(1670,-38,4,10);
    banners(1625,-1,7,"BRASIL",green);
    piles(1700,-1,16,white);
    tribune(1872,45,4,12);
    towerCrane(1934,37,18,gold);
    trees(1750,2145,1,63,112,13);
    bridge(2125,"GOODYEAR",navy);
    for(int i=0;i<8;i++){
        Site site=inward(2170+i*84,77+g.rand()*78);
        auto shade=i%2?0xd7d1b7:0xc1c4b9;
        shed(site,32+g.rand()*19,16,4.1f+i%4,shade,i%3?slate:green);
    }
    trees(2200,2935,1,35,60,15);
    banners(2305,1,6,"RIO",green);
    banners(2710,1,11,"BRAHMA",red);
    tribune(2982,52,6,12);
    banners(2933,1,8,"RIO",blue);
    piles(3048,1,29,cream);
    // Sul and the lake-end curves. A broad, low waterline with alternating
    // flats, taller hotel blocks and the wooded mountains behind.
    pool(g,{-220,790},{1480,790},{1590,1185},{-300,1185},.17f,0x457578,73);
    pool(g,{-285,-87},{-83,42},{-73,793},{-265,790},.13f,0x507a77,19);
    trees(3190,3640,1,28,68,12);
    trees(3650,4020,1,30,53,14);
    for(int j=0;j<20;++j){
        float x=-174.f+j*83;
        Site horizon(g,{x,1181.+g.rand()*126},{.12,-1});
        tower(horizon,26+g.rand()*27,17,6+int(g.rng()%12),j%3?0xd6cfb6:0xadbfc2,j%2?2:0);
    }
    for(int j=0;j<7;++j)
        tower(Site(g,{-345.+64*g.rand(),126.+85*j},{.96,.21}),38,20,6+int(g.rng()%7),warm,j%2?0:2);
    tribune(3470,-38,3,9);
    camp(3551,52,5,warm);
    banners(3535,1,4,"RIO",blue);
    banners(3796,1,6,"BRASIL",green);
    piles(3831,1,28,white);
    bridge(4040,"BRASIL",green);
    trees(4080,4330,-1,50,78,14);
    camp(4165,45,9,green);
    tribune(4265,42,5,12);
    towerCrane(4370,38,17,0xe1b440);
    mast(inward(4500,32),17,true);
    trees(4410,4585,1,42,67,17);
    banners(4550,-1,7,"GOODYEAR",navy);
    piles(4640,-1,24,red);
    tribune(4680,-45,4,11);
    tribune(4815,-29,5,14);
    trees(4770,4860,1,30,56,11);
    bridge(4838,"RIO DE JANEIRO",0x154986);
}

void PeriodScene::mexico(){
    // Full Peraltada and the sports park. The adjacent copper dome is
    // west of the racing oval. The later Foro Sol cut is absent.
    Site palacio(g,{-192,155},{0,1});
    ring(palacio,0,0,-2,11,91,81,0xb1a997,48);
    ring(palacio,0,0,11,16,81,74,0x695c52,48);
    auto roofPoint=[&](int i,int j) {
        float a=i*tau/48,t=j*tau/32;
        float r=77*std::cos(t);
        return palacio.p(r*std::cos(a),r*std::sin(a),15+28*std::sin(t));
    };
    for(int i=0;i<48;++i) {
        for(int j=0;j<8;++j) {
            auto p=roofPoint(i,j),q=roofPoint(i+1,j),r=roofPoint(i+1,j+1),t=roofPoint(i,j+1);
            g.quad(p,q,r,t,j%2==i%2?0xb57146:0xac673e,.34f);
            if(i%2==0)beam(p,r,.48f,0xad8a60,4);
            else beam(t,q,.48f,0x713f2c,4);
        }
        if(i%2==0){
            float a=i*tau/48;
            auto p=palacio.p(91*std::cos(a),91*std::sin(a),0);
            beam(p,roofPoint(i-1,0),1.2f,0xc5bcaa);
            beam(p,roofPoint(i+1,0),1.2f,0xc5bcaa);
        }
    }
    // The main tribunes run along the long opening straight across
    // from the pit banks. A second tier of open seats faces the Esses.
    tribune(-92,-27,8,15,true,green);
    tribune(58,-28,9,18,true,red);
    tribune(200,-31,7,16);
    tribune(364,-31,7,13);
    camp(-17,76,12,green);
    for(int u:{-120,215,415,654,810})mast(inward(u,-51),25,true);
    shed(inward(183,78),69,27,5.6f,warm,red);
    shed(inward(310,67),60,23,6,white,green);
    banners(-147,-1,8,"MEXICO",green);
    banners(15,-1,6,"CAMEL",0xf7bb56);
    bridge(207,"HERMANOS RODRIGUEZ",green);
    trees(345,940,-1,39,69,10);
    trees(471,901,1,35,60,10);
    for(int j=0;j<9;j++) {
        auto s=inward(460+j*71,-122-j%4*16);
        tower(s,42,20,4+j%4,j%3?warm:0xb9a486,0);
    }
    banners(562,1,8,"CORONA",navy);
    bridge(708,"MEXICO",red);
    banners(915,-1,9,"GOODYEAR",navy);
    tribune(990,-44,6,14);
    tribune(1091,-46,4,12);
    piles(1041,-1,39,white);
    towerCrane(1179,36,16,ochre);
    banners(1232,-1,4,"MEXICO",green);
    tribune(1284,-44,4,12);
    trees(1045,1335,-1,56,101,8);
    trees(1180,1744,1,31,62,10);
    trees(1340,1899,-1,36,84,9);
    hillside(1480,-132,325,89,8.6f,0x91854b,0xa79756);
    camp(1593,-61,7,0x257346);
    mast(inward(1673,-35),27,true);
    bridge(1563,"GOODYEAR",navy);
    banners(1690,1,7,"MEXICO",red);
    piles(1878,1,19,white);
    tribune(1902,43,5,10);
    tribune(2045,-49,4,12);
    banners(2080,-1,5,"CORONA",navy);
    trees(1932,2376,-1,54,104,7);
    trees(2160,2300,1,37,61,10);
    for(int k:{2165,2470,2808,3034}){
        mast(inward(k,-31),24,true);
        towerBlock(k,-99,41,18,2,warm,1);
    }
    // Turn after turn the two rows of trees part and close up again.
    // Running-track lamps and small grandstands break the canopy.
    trees(2240,3190,-1,29,67,7);
    trees(2320,3130,1,27,59,8);
    trees(2380,3180,1,65,116,9);
    tribune(2405,-41,3,8);
    banners(2373,-1,6,"CAMEL",gold);
    piles(2510,1,16,white);
    tribune(2600,40,4,9);
    tribune(2751,-43,4,9);
    camp(2892,49,5,red);
    banners(2840,1,6,"MEXICO",green);
    banners(3005,-1,6,"GOODYEAR",navy);
    piles(3060,-1,18,white);
    bridge(3204,"MEXICO",green);
    trees(3250,3660,-1,40,92,8);
    trees(3530,4110,-1,36,61,12);
    tribune(3320,43,5,10);
    tribune(3520,39,6,11);
    mast(inward(3430,53),27,true);
    // Open athletics fields in the oval. Painted foul lines and the
    // low wall let the eye follow the banking round to the pit mouth.
    Site field(g,{315,200},{.198,.98});
    for(float x:{-61.f,61.f})
        g.ground(field.xy(x,-48),field.xy(x+.23f,-48),field.xy(x+.23f,44),field.xy(x,44),0xdacb94);
    for(float y:{-48.f,44.f,0.f})
        g.ground(field.xy(-61,y),field.xy(-61,y+.23f),field.xy(61,y+.23f),field.xy(61,y),0xdacb94);
    for(int k:{3520,3730,4060,4240})mast(inward(k,58),32,true);
    banners(3640,-1,9,"CORONA",navy);
    bridge(3698,"PERALTADA",red);
    tribune(3800,-49,6,11);
    banners(3862,-1,10,"MEXICO",green);
    tribune(3976,-37,5,10);
    piles(3994,-1,27,white);
    towerCrane(4117,-37,18,gold);
    tribune(4150,-39,5,11);
    banners(4087,-1,6,"GOODYEAR",navy);
    banners(4210,-1,9,"CAMEL",gold);
    trees(4110,4380,-1,62,128,12);
}

void PeriodScene::phoenix(){
    // Survey x runs east, y south. The blocks and the continuation of
    // the public cross streets follow the 1989 Jefferson/Madison loop.
    constexpr Pt north{0,-1},south{0,1},west{-1,0},east{1,0};
    constexpr Paint sandstone=0xc89671,limestone=0xe2c7a3,bronze=0x92603d;
    auto city=[&](int x,int y,Pt face,float w,float d,int n,Paint stone,int style) {
        Site s(g,{double(x),double(y)},face);
        if(clear(s,w,d,1.3f))tower(s,w,d,n,stone,style);
    };
    // Painted road islands, cuts across the closed cross streets and
    // the closely spaced traffic signals over the original crown.
    auto crosswalk=[&](int k,int side,bool signal) {
        auto s=Site(g,at(k),heading(k)*-1);
        auto across=[&](float y,float t,Paint colour){
            const float v=edge(k)-.25f;
            g.ground(s.xy(-v,y),s.xy(v,y),s.xy(v,y+t),s.xy(-v,y+t),colour,.029f);
        };
        across(0,.151f,white);
        across(3.41f,.15f,white);
        across(6.41f,.44f,0xe1d7b7);
        for(int j=-5;j<=5;++j){
            float a=j*.85f;
            g.ground(s.xy(a,0),s.xy(a+.34f,0),s.xy(a+.34f,3.5f),s.xy(a,3.5f),0xcac2a5,.029f);
        }
        if(!signal) return;
        float x=side*(rail(k,side)+.75f);
        if(g.cell(s.xy(x))==1) return;
        beam(s.p(x,0,-1),s.p(x,0,6.83f),.139f,0x7c8483);
        beam(s.p(x,0,6.46f),s.p(-1.87f*side,0,6.46f),.11f,0x7c8483);
        beam(s.p(x,0,5.65f),s.p(.67f*x,0,6.46f),.068f,0x7c8483);
        for(float j:{-1.47f,2.05f}) {
            s.box(j*side,0,5.17f,.63f,.38f,1.33f,slate);
            for(int u=0;u<3;u++)s.box(j*side,.209f,5.29f+u*.38f,.33f,.06f,.29f,0x252620);
        }
        auto board=s;
        board.at=s.xy(x*.71f,.18f);
        panel(board,k<1200?"JEFFERSON":k<1870?"MONROE":k<2880?"WASHINGTON":"ADAMS",green,3.32f,.51f,5.83f);
    };
    for(int u:{149,277,408,552,675,793,1201,1421,1624,1853,2079,2197,2324,2452,2570,2694,2796,2907,3132,3249})
        crosswalk(u,u%2?1:-1,u%3!=0);
    for(int k=80;k<n-75;k+=43) {
        const int side=(k/43)%2==1?-1:1;
        auto s=inward(k,side*(rail(k,side)+2.51f));
        if(!clear(s,.8f,.7f,1))continue;
        beam(s.p(0,0,-1),s.p(0,0,7.54f),.091f,alloy);
        beam(s.p(0,0,7.52f),s.p(0,2.91f,8.47f),.071f,alloy);
        s.box(0,3.21f,8.33f,.53f,1.21f,.31f,slate);
        s.box(0,3.21f,8.27f,.39f,1.1f,.08f,0xf2d9a2);
        if(k%3)g.planting.push_back(s.xy(4.75f,-2.43f));
    }
    // Sheds and lease buildings south of Jefferson, and the temporary
    // three-storey timing scaffold opposite the main spectator block.
    tribune(-41,20,8,12,true,0xc64339);
    tribune(82,23,5,11,false,blue);
    tribune(192,21,4,11);
    bridge(147,"PHOENIX",0x153f78);
    banners(-82,1,7,"USA",red);
    banners(26,1,8,"PHOENIX",blue);
    auto timing=inward(106,-25);
    for(int j=0;j<3;++j) {
        timing.box(0,0,3.5f*j-.47f,11,5.41f,.77f,white);
        timing.box(0,-.62f,j*3.5f+.3f,10,4,2.83f,glass,.37f);
        for(int u=-3;u<=3;u++)
            timing.box(u*1.68f,1.88f,j*3.5f+.21f,.13f,.32f,3.28f,cream);
        timing.box(0,2.2f,j*3.5f+.28f,10.44f,.46f,.72f,red);
    }
    timing.box(0,0,10.24f,11.15f,6.6f,.34f,white);
    timing.flag(3.24f,0,14,blue);
    timing.flag(-3.24f,0,14,red);
    reserve(timing.at,7);
    for(int i=0;i<6;i++){
        city(212+i*53,468,north,48,36,2+i%2,i%3==0?sandstone:limestone,i%2?0:1);
        shed(Site(g,{170.+68*i,528},north),49,33,6.5f,0xaa9984,slate);
    }
    for(auto u:{270,363,500,572,635}) {
        auto p=inward(u,44);
        if(clear(p,7,11))van(p,white,true);
    }
    city(539,439,north,98,41,5,0xb58766,4);
    city(651,443,north,77,47,3,limestone,0);
    city(733,432,north,66,34,2,0x9d604b,1);
    city(824,445,north,77,49,5,0xc69b79,4);
    city(765,511,north,124,43,3,warm,0);
    // The 1963 Phoenix Municipal Building stood south of Washington.
    // A flared ground arcade, closely spaced concrete sunscreens and a
    // separate round council chamber face the landscaped block. Keep
    // the plaza across Third open, before the 1994 garage was built.
    Site offices(g,{482,317},south);
    constexpr Paint precast=0xddd0ba;
    offices.box(0,0,-.41f,66,26,5.2f,glass,.34f);
    offices.box(0,0,4.78f,74,31,30.38f,0x425564,.29f);
    offices.box(0,0,35.1f,76,33,.97f,precast);
    offices.box(.72f,2.8f,36,32,13,3.17f,0xab9781);
    offices.box(.72f,2.8f,39.1f,33,13.5f,.29f,precast);
    for(int j=0;j<=9;++j)
        offices.box(0,0,4.48f+j*3.388f,76,33,.59f,precast);
    for(int side:{-1,1}) {
        for(int j=-15;j<=15;++j)offices.box(j*2.51f,15.91f*side,4.52f,.33f,1.65f,31.35f,precast);
        for(int j=-6;j<=6;++j)offices.box(37.4f*side,j*2.67f,4.52f,1.37f,.32f,31.35f,precast);
        for(int j=-6;j<=6;++j) {
            const float x=j*5.81f,y=side*15.35f;
            offices.box(x,y,-.28f,.89f,1.26f,3.45f,precast);
            for (int sign:{-1,1}) {
                auto a=offices.p(x+sign*.445f,y+side*.61f,2.64f);
                for(int k=1;k<=6;++k) {
                    auto p=offices.p(x+sign*(.45f+2.48f*(1-std::cos(k*tau/24))),y+side*.61f,
                                     2.64f+1.97f*std::sin(k*tau/24));
                    g.quad(a,p,{p.x,p.y,offices.base+4.73f},{a.x,a.y,offices.base+4.73f},precast);
                    a=p;
                }
            }
            offices.box(x,y,2.92f,.91f,1.24f,1.81f,precast);
        }
    }
    reserve(offices.at,39);
    Site council(g,{496,358},south);
    ring(council,0,0,-.31f,2.7f,15,15,bronze);
    ring(council,0,0,2.69f,8.48f,14.21f,14.21f,0xb88c67);
    ring(council,0,0,8.34f,8.83f,15.56f,15.56f,precast);
    ring(council,0,0,8.82f,9.48f,15.56f,0,0xab9a85);
    for(int j=0;j<32;++j) {
        const float x=14.67f*std::cos(j*tau/32),y=14.67f*std::sin(j*tau/32);
        council.box(x,y,2.49f,.68f,.69f,5.98f,precast);
        beam(council.p(x,y,7.21f),council.p(x*1.04f-y*.091f,y*1.04f+x*.091f,8.42f),.41f,precast,5);
    }
    reserve(council.at,17);
    for(int i=0;i<4;++i) {
        Site planter(g,{448.+i*7.14,358.},south);
        planter.box(0,0,-.13f,5.1f,14.2f,.83f,0x9c7356);
        planter.box(0,0,.68f,4.72f,13.72f,.11f,0x536039);
        g.planting.push_back(planter.xy(0,4));
        g.planting.push_back(planter.xy(0,-4));
    }
    // Paddock offices on the hardstanding, parallel to the pit sheds.
    for(int j:{0,1}) {
        Site lot(g,{280.+100*j,338},south);
        lot.box(0,0,-.34f,88,82,.381f,0x736b60);
        for(int l:{-1,1}) {
            lot.box(0,l*40,-.083f,87,.91f,.36f,0xc3b69e);
            lot.box(l*43,0,-.083f,1,80,.36f,0xc3b69e);
            for(int m=0;m<16;++m) {
                float x=m*4.91f-37.77f;
                lot.box(x,31.12f*l,.045f,.145f,8,.017f,0xc5b997);
                if((m+j)%5==2) continue;
                Site car(g,lot.xy(x+2.24f,31.12f*l),l>0?north:south);
                van(car,m%4==0?white:m%4==1?0x3a5164:m%4==2?0x954b3c:0xa7a193);
            }
        }
        for(int m=0;m<8;++m) {
            const float x=(m-3.5f)*9.91f;
            lot.box(x,0,.11f,9.6f,13,3.26f,m%4?0xdec9ae:0xcfb094);
            lot.box(x,6.5f,1.33f,8.62f,.19f,1.34f,glass,.24f);
            for(int l:{-1,1}) {
                g.quad(lot.p(x-4.96f,7.22f*l,3.27f),lot.p(x+4.96f,7.22f*l,3.27f),
                       lot.p(x+4.96f,0,5.68f),lot.p(x-4.96f,0,5.68f),m%3?white:0x325580);
                g.quad(lot.p(x+4.95f*l,7.19f,3.27f),lot.p(x+4.95f*l,-7.19f,3.27f),
                       lot.p(x+4.95f*l,0,5.67f),lot.p(x+4.95f*l,0,5.67f),white);
            }
        }
        reserve(lot.at,42);
    }
    // Kerbed pavements and access stubs carry on through the public
    // streets. Keep the turns, pit fork and both dividers unobstructed.
    struct Stub {int x,y;float w,d;};
    constexpr Stub stubs[]={{330,336,12,91},{431,322,12,69},{547,336,10,91},
        {692,337,12,92},{784,337,11,87},{884,337,11,87},{1009,337,11,87},
        {1158,335,12,90},{1182,437,11,70},{913,471,70,10},{1075,69,11,36}};
    for(auto [x,y,w,d]:stubs) {
        Site street(g,{double(x),double(y)},south);
        if (!clear(street,w+3,d+.2f,.45f)) continue;
        street.box(0,0,-.41f,w,d,.472f,0x5b5855);
        street.box(0,0,.064f,.13f,d,.01f,0xd3af56);
        for(float sign:{-1.f,1.f})
            street.box((w*.5f+.33f)*sign,0,-.4f,.71f,d,.68f,0xb7ad99);
    }
    // The original first block juts down to Madison then returns along
    // Second. There is no later arena or 1991 dogleg through that site.
    piles(566,-1,13,white);
    tribune(604,-24,3,10);
    city(972,458,north,68,51,2,limestone,0);
    city(873,594,north,111,53,3,0xb48a68,1);
    city(1017,588,north,98,61,2,warm,0);
    tribune(756,28,4,10);
    banners(713,1,6,"PHOENIX",red);
    shed(Site(g,{1106,553},north),89,45,8,limestone,0x765d4a);
    shed(Site(g,{1235,569},north),96,62,7,sandstone,0x684835);
    tribune(1066,25,6,12);
    tribune(1175,25,4,9);
    bridge(1118,"USA",blue);
    banners(1239,1,6,"PHOENIX",red);
    // Civic Plaza. A flat hall with deep fins, bronze band windows,
    // stepped entrances and rooftop machinery between Fifth and Third.
    auto hall=[&](Site s,float w,float d,float h){
        s.box(0,0,-1,w,d,h+1,sandstone);
        s.box(0,0,h-4.21f,w+1,d+1,3.14f,0x4e5353,.27f);
        s.box(0,0,h-.91f,w+4,d+4,1.45f,limestone);
        for(float i=-w*.5f+1;i<w*.5f;i+=5.1f) {
            s.box(i,d*.5f+.38f,-.31f,1.24f,2,h,limestone);
            s.box(i,-d*.5f-.38f,-.31f,1.24f,2,h,limestone);
        }
        for(float j:{-1.f,1.f}) {
            s.box(j*w*.29f,0,h+.4f,w*.23f,d*.38f,1.65f,slate);
            s.box(j*w*.5f,0,3.2f,2,d,2.3f,glass);
            s.box(j*w*.5f,0,5.48f,6,d,.64f,warm);
        }
        reserve(s.at,std::hypot(w,d)*.47f);
    };
    hall(Site(g,{1274,159},east),148,153,16);
    hall(Site(g,{1270,368},east),124,139,14);
    hall(Site(g,{1084,190},south),109,101,17);
    city(1475,355,west,99,89,4,limestone,0);
    city(1450,197,west,94,48,5,0xb78a77,4);
    city(1460,65,west,88,61,4,warm,1);
    tribune(1535,24,5,9);
    piles(1630,1,15,white);
    // The twin bell towers of St Mary's face the short Monroe leg.
    auto church=Site(g,{1270,-10},south);
    church.box(0,0,-1,28,57,16,cream);
    for(float j:{-1.f,1.f}){
        church.box(j*12,20,-1,6.8f,8.1f,23,0xeedec1);
        church.box(j*12,20,21.89f,7.3f,8.65f,.54f,white);
        ring(church,j*12,20,22.4f,25.7f,3.36f,1.13f,roof);
        church.box(j*12,20,25.42f,.19f,.19f,2.68f,slate);
        church.box(j*12,20,27.19f,1.61f,.19f,.2f,slate);
        for(int k=0;k<3;k++)church.box(j*12+(k-1)*1.91f,24.11f,16.57f,1.12f,.29f,3.93f,0x534439);
        g.quad(church.p(-j*13.2f,-28,18),church.p(-j*13.2f,28,18),church.p(0,28,22),church.p(0,-28,22),roof);
    }
    ring(church,0,-11,15,24,10,6,0xf3e5c6);
    ring(church,0,-11,24,29,6,0,roof);
    banners(1691,1,7,"USA",blue);
    city(1385,-59,south,64,80,5,bronze,4);
    city(1151,-38,south,83,82,5,warm,1);
    city(1012,-51,south,69,62,14,limestone,4);
    // Hotel on Second, recognisable by the projecting round restaurant.
    city(969,114,south,83,61,21,0xb48663,4);
    auto hotel=Site(g,{972,127},south);
    ring(hotel,0,0,72,82,12,12,bronze);
    ring(hotel,0,0,82,85,14,25,0xaba28d);
    ring(hotel,0,0,85,89,25,25,0x3d535c);
    ring(hotel,0,0,89,90,25.7f,25.7f,cream);
    ring(hotel,0,0,90,92,25.7f,0,0x9e846d);
    trees(1842,2080,1,16,32,15);
    tribune(1954,24,4,10);
    banners(2035,1,5,"PHOENIX",red);
    city(1094,344,north,104,84,3,0xbd8a69,0);
    // Washington, looking west. Vary massing and setbacks by block.
    bridge(2171,"PHOENIX",red);
    city(955,332,north,73,59,6,limestone,0);
    city(830,339,north,70,62,11,0xb68f76,4);
    city(739,345,north,63,68,4,warm,0);
    city(923,206,south,107,62,4,0xbc8a66,1);
    city(823,188,south,66,62,18,0x93847b,1);
    city(752,207,south,53,75,10,0xb78a6e,4);
    city(662,204,south,66,86,11,limestone,0);
    city(571,211,south,57,72,12,0x976e5e,1);
    for(int j=0;j<10;++j) {
        Site car(g,{471.+3.53*j,233},south);
        if (j!=3) van(car,j%2?0x426082:cream);
    }
    city(863,67,west,60,51,29,0xaa8568,4);
    city(690,42,south,77,58,25,0xb29d83,1);
    // City and County Building, built around a six-storey central tower.
    city(616,340,north,40,68,6,0xd1a481,0);
    for(int side:{-1,1})city(616+side*40,337,north,39,61,4,0xd1a481,0);
    Site municipal(g,{616,305},north);
    for(int j=-4;j<=4;j++)municipal.box(j*3.8f,0,-1,1.37f,7,18.42f,limestone);
    municipal.box(0,0,17.21f,37,9,1.01f,warm);
    municipal.box(0,0,20.21f,19,6,1.42f,sandstone);
    municipal.flag(0,0,28,blue);
    banners(2384,-1,6,"USA",red);
    banners(2540,1,7,"CAMEL",gold);
    trees(2270,2700,-1,14,19,21);
    tribune(2709,23,5,12);
    bridge(2685,"ARIZONA",blue);
    piles(2803,-1,17,red);
    city(388,208,south,99,71,4,0xb28e76,1);
    city(568,76,west,86,59,7,limestone,0);
    city(426,74,south,106,60,6,sandstone,4);
    city(310,63,south,70,61,2,warm,1);
    city(151,96,east,56,49,3,0xb28a67,0);
    city(147,201,east,90,52,2,limestone,1);
    city(259,215,west,58,61,4,0xbd9072,0);
    // Asphalt car parks and the open western turn back to Jefferson.
    tribune(3042,25,5,8);
    banners(3115,1,3,"PHOENIX",blue);
    tribune(3392,28,4,12);
    tribune(3506,26,3,12);
    tribune(3630,24,5,9);
    piles(3535,1,19,white);
    for (int j=0;j<3;j++)for(int i=0;i<14;i++){
        Site parking(g,{101.+3.38*i,310.+j*9},north);
        if(i%6!=2)van(parking,i%4?0x876956:0x324f70);
    }
    trees(3300,3660,1,34,63,16);
    towerCrane(3470,41,16,ochre);
    banners(3597,1,5,"ARIZONA",0xb85328);
    city(-73,247,east,90,64,3,limestone,0);
    city(-69,362,east,94,60,3,sandstone,1);
}

void PeriodScene::canada() {
    // The long rowing basin is outside the left fence on the return
    // from the island hairpin. The curving south shore faces the river.
    pool(g,{-69,-203},{2157,-203},{2157,-14},{-69,-14},3.72f,0x466970,89);
    pool(g,{-180,285},{295,295},{879,648},{-212,702},3.71f,0x466a71,61);
    pool(g,{879,638},{2020,576},{2300,1040},{383,1111},5.88f,0x426975,64);
    for(int i=0;i<24;i++){
        Site pontoon(g,{90.+i*73,-35},{0,-1});
        pontoon.base=3.76f;
        for(int j=0;j<6;j++)pontoon.box(0,18.f*j,0,.57f,.57f,.29f,j%2?cream:red);
    }
    // A narrow, covered straight stand. Use the 1988 pits opposite it.
    tribune(-65,23,8,13,true,red);
    tribune(72,25,7,13,false,navy);
    tribune(192,25,4,10);
    banners(-116,1,10,"MOLSON",navy);
    banners(9,1,11,"CANADA",red);
    bridge(147,"MONTREAL",red);
    mast(inward(-118,41),26);
    for(int u:{-69,0,70})camp(u,57,6,red);
    trees(47,246,1,64,106,12);
    trees(156,325,-1,22,44,13);
    tribune(299,-32,5,14);
    tribune(367,-33,4,13);
    tribune(442,-31,4,11);
    piles(294,1,15,white);
    banners(361,-1,6,"MOLSON",navy);
    towerCrane(422,-32,16,gold);
    trees(451,739,-1,20,56,8);
    trees(425,659,1,22,79,9);
    bridge(672,"CANADA",red);
    banners(701,-1,6,"MONTREAL",navy);
    piles(765,-1,20,red);
    trees(746,1060,1,24,78,7);
    trees(797,1150,-1,24,60,8);
    marshalling(974,-1,true);
    tribune(1038,-31,3,8);
    // After the first chicane, park traffic crosses via the elevated
    // service road. A solid concrete deck casts a deep band of shade.
    auto flyover=[&](int k,float w){
        Site s(g,at(k),heading(k)*-1);
        const float z=5.41f;
        s.box(0,0,z,114,w,1.05f,0xa6a398);
        for(float sign:{-1.f,1.f}){
            s.box(0,sign*w*.5f,z+.89f,114,.3f,.94f,0xc4c1b0);
            for(int j=0;j<4;++j){
                const float x=(13.4f+13*j)*sign;
                s.box(x,0,-5,1.3f,w-2,z+5.7f,0x959386);
                s.box(x,0,z-1.22f,3.86f,w-1.66f,1.33f,0xaeab99);
                reserve(s.xy(x,0),w*.57f);
            }
        }
        panel(s,"CANADA",red,21,1.71f,z+.1f,w*.5f+.23f);
    };
    flyover(1135,12.6f);
    trees(1154,1455,1,22,52,8);
    banners(1191,1,6,"MOLSON",navy);
    tribune(1265,33,3,9);
    piles(1270,1,18,red);
    trees(1331,1670,-1,22,38,10);
    promenade(1360,1734,-1,0x9d9d8b);
    trees(1430,1860,1,19,69,8);
    banners(1565,1,6,"CANADA",red);
    // French pavilion of Expo 67, prior to conversion to a casino.
    // Receding white terraces are visible between the island poplars.
    Site pav(g,{1031,244},{0,-1});
    for(int j=0;j<5;j++) {
        float z=j*5.43f,r=32.f+2.1f*j;
        ring(pav,0,0,z-.45f,z+4.83f,r,r,glass,42);
        ring(pav,0,0,z+4.73f,z+5.51f,r+4.71f,r+4.71f,white,42);
        ring(pav,0,0,z+5.51f,z+5.52f,r+4.71f,0,white,42);
        for(int i=0;i<28;i++){
            const float a=i*tau/28;
            float x=(r+1.65f)*std::cos(a),y=(r+1.65f)*std::sin(a);
            pav.box(x,y,z,.37f,.41f,5.3f,white);
        }
    }
    reserve(pav.at,51);
    tower(Site(g,{1145,212},{.55,-.85}),58,37,6,white,1);
    // The American pavilion on the other island had lost its skin in
    // 1976. Just a triangulated, open sphere on the western skyline.
    Site sphere(g,{12,637},{0,1});
    sphere.base=3.6f;
    sphere.box(0,0,-4,66,71,4.57f,0x71796d);
    auto geo=[&](int i,int j){
        const float a=(i+(j%2)*.5f)*tau/31,t=-.68f+j*2.25f/14;
        return sphere.p(38*std::cos(a)*std::cos(t),38*std::sin(a)*std::cos(t),24+38*std::sin(t));
    };
    for(int j=0;j<14;j++)for(int i=0;i<31;i++){
        beam(geo(i,j),geo(i+1,j),.186f,0xaebbbc,4);
        beam(geo(i,j),geo(i,j+1),.16f,0xc4cccc,4);
        beam(geo(i,j),geo(i+(j%2?1:-1),j+1),.15f,0xa5b1b5,4);
    }
    for(int j=0;j<18;j++) {
        float x=-113.f+89*j;
        tower(Site(g,{x,1050.+g.rand()*188},{0,-1}),37+g.rand()*31,38,8+int(g.rng()%21),j%3?0xadb3ac:0x9b917f,1);
    }
    trees(1750,2231,-1,24,67,10);
    trees(1825,2281,1,26,61,7);
    bridge(1841,"MOLSON",navy);
    banners(1955,-1,6,"MONTREAL",red);
    tribune(2028,-30,4,12);
    piles(2044,-1,15,white);
    towerCrane(2088,29,17,gold);
    trees(2199,2576,-1,19,54,9);
    trees(2190,2547,1,23,62,8);
    bridge(2475,"CANADA",red);
    banners(2494,1,6,"MOLSON",navy);
    tribune(2586,-30,6,11);
    tribune(2709,-44,5,13);
    tribune(2746,-52,4,14);
    tribune(2802,-33,4,12);
    banners(2678,-1,4,"MONTREAL",red);
    piles(2724,-1,35,white);
    towerCrane(2776,-31,15,red);
    marshalling(2770,-1,true);
    // Old pit approach and the fast Casino kinks on the basin straight.
    shed(inward(3000,55),43,13,4.6f,0xb8b1a1,0x995541);
    banners(2950,-1,7,"CANADA",red);
    trees(2882,3360,-1,21,36,9);
    trees(3070,3666,1,23,73,7);
    promenade(3340,3900,-1,0x6f7471);
    trees(3481,3900,-1,18,31,15);
    bridge(3410,"MOLSON",navy);
    banners(3540,1,9,"MONTREAL",red);
    trees(3686,3904,1,20,51,9);
    tribune(3908,32,5,10);
    piles(3941,-1,25,red);
    banners(3976,1,6,"CANADA",red);
    tribune(4040,33,5,13);
    trees(4071,4216,1,30,66,10);
    bridge(4106,"MONTREAL",red);
}

void PeriodScene::japan(){
    // Retain the dedicated Japanese grid, garages, marshal decks,
    // chicane, crossing and incident access roads built by suzuka().
    // The 1991 observation wheel and the later west buildings are absent.
    // Enclose the public end of the paddock with the lower service sheds.
    for(int k:{-62,4,73,143}) {
        auto service=inward(k,79);
        shed(service,55,18,5.8f,white,navy);
    }
    mast(inward(-49,103),27);
    mast(inward(149,-55),23,true);
    camp(49,-72,12,red);
    trees(-277,308,-1,88,131,14);
    trees(193,531,1,44,87,10);
    banners(202,-1,6,"HONDA",red);
    camp(323,-57,8,blue);
    // First and Second Curves. Where the plateau falls away the top
    // of the grandstand is backed by the rim of spectator embankments.
    hillside(565,-101,228,77,11.3f,0x788746,0x839350);
    trees(349,816,-1,63,98,8);
    trees(447,831,1,28,53,10);
    banners(682,-1,7,"SUZUKA",navy);
    piles(656,-1,19,white);
    marshalling(681,-1,true);
    camp(807,-63,6,red);
    // Changeable sightlines in the Esses. The stands remain on the
    // outside of the climb, below the front of the east paddock.
    trees(792,1085,-1,32,69,8);
    trees(950,1354,1,57,93,9);
    hillside(1122,-77,158,56,8.8f,0x698346,0x798853);
    banners(1089,-1,8,"HONDA",red);
    piles(1021,-1,15,white);
    camp(1168,-48,5,blue);
    trees(1170,1538,-1,57,126,8);
    trees(1333,1570,1,50,87,10);
    marshalling(1461,-1,true);
    banners(1604,1,5,"DUNLOP",gold);
    // Eyewitness lap-chart position. This single bank overlooks both
    // Dunlop and the first flick of the original Casio Triangle.
    hillside(1810,42,80,42,4.25f,0x708548,0x829649);
    auto bank=inward(1810,42);
    reserve(bank.at,29);
    for(int i=0;i<11;++i) {
        float x=(i-5)*3.67f;
        const float top=g.alt(bank.xy(x))-bank.base+3.82f-.0027f*x*x;
        official(bank,x,0,top,i%3?white:red,false);
        if(i==1 || i==9) bank.flag(x,-1,top+4.91f,red);
    }
    trees(1720,2057,-1,30,62,9);
    trees(1899,2129,1,37,63,12);
    banners(2013,-1,6,"JAPAN",navy);
    shed(inward(2076,-63),26,14,4.5f,0xa9b5b6,blue);
    trees(2092,2290,-1,49,89,8);
    trees(2111,2200,1,33,47,8);
    piles(2123,-1,18,white);
    piles(2276,-1,15,white);
    marshalling(2210,-1,true);
    // Preserve the space under the flyover and the approach from
    // Degner. Low abutments, close planting at the hairpin and farm
    // roofs on the far ridge frame the open western half of the lap.
    trees(2476,2787,1,48,79,8);
    trees(2511,2679,-1,35,56,10);
    trees(2717,2906,1,57,102,6);
    banners(2655,1,5,"JAPAN",red);
    piles(2734,1,16,white);
    tribune(2813,43,3,8);
    hillside(2749,104,175,59,10,0x586c43,0x72894e);
    trees(2881,3325,-1,23,65,7);
    trees(2899,3316,1,35,87,7);
    hillside(3135,94,287,91,14,0x536d3c,0x769050);
    bridge(3013,"SUZUKA",navy);
    banners(3215,-1,6,"HONDA",red);
    marshalling(3233,1,true);
    for (int k:{3401,3468,3510,3590}) {
        cottage(inward(k,123),17,12,2,0xe1d6bb,slate);
        shed(inward(k,171),29,12,4.6f,0xb9b8aa,navy);
    }
    trees(3271,3587,1,39,91,9);
    trees(3348,3820,-1,28,50,8);
    // Spoon. Two distinct grassy shoulders with a longer sightline
    // over the second apex, then the downhill run to the bridge deck.
    banners(3492,1,8,"GOODYEAR",navy);
    hillside(3679,93,142,71,10.7f,0x607944,0x7d914e);
    trees(3590,3940,1,42,65,7);
    piles(3628,1,21,white);
    tribune(3816,47,4,10);
    marshalling(3815,1,true);
    banners(3867,1,6,"SUZUKA",blue);
    trees(3914,4565,1,32,61,7);
    trees(3992,4553,-1,32,62,8);
    hillside(4253,91,336,112,15,0x55733e,0x72854b);
    banners(4295,-1,5,"HONDA",red);
    shed(inward(4373,167),38,19,6.3f,0x9eaab0,slate);
    trees(4550,4655,-1,28,49,9);
    marshalling(4561,1,true);
    banners(4610,1,6,"JAPAN",red);
    trees(4835,5132,-1,53,108,7);
    tribune(4924,-42,3,9);
    hillside(4970,-102,138,65,11.6f,0x66834a,0x758c48);
    piles(4861,1,19,white);
    marshalling(5009,-1,true);
    banners(5045,-1,5,"CASIO",navy);
    // Keep the gap at the escape road open for DF-89 rescue activity.
    camp(5190,-87,8,red);
    camp(5420,-86,8,navy);
    trees(5125,5552,-1,109,152,9);
    mast(inward(5266,-86),28);
    tribune(5497,-43,5,12);
    trees(5480,5662,-1,57,97,11);
    banners(5540,-1,7,"HONDA",red);
}
} // namespace df::graphics::grounds
