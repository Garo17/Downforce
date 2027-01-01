#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint pearl=0xf1ede3,ash=0x94928c,onyx=0x292f35,blue=0x194899,navy=0x1b335b;
constexpr Paint vermilion=0xc03929,mustard=0xf4bd33,green=0x256349,terracotta=0x975138;
constexpr Paint grass=0x77934e,straw=0xbbaa68,dry=0x9b934d,loam=0x946945;

// Laid to the sampled ground in small bays. Keep the disused concrete
// at Silverstone broken by farm tracks, paddocks and patches of turf.
void runway(PeriodScene& scene,Pt start,Pt end,float halfWidth,bool live,float lift) {
    auto& g=scene.g;
    const auto axis=normalise(end-start),across=axis.right();
    const int count=int((end-start).length()/6);
    auto point=[&](float t,float r){return start+axis*t+across*r;};
    for(int i=0;i<count;++i) {
        float a=i*6.f,b=a+6;
        Site s(g,point(a+3,0),axis);
        if(!scene.clear(s,halfWidth*2+6,8,1.8f))continue;
        auto slab=[&](float l,float r,float h,Paint paint){
            g.ground(point(a,l),point(b,l),point(b,r),point(a,r),paint,h);
        };
        if(live) {
            slab(-halfWidth,halfWidth,lift,i%19==17?0x666665:0x68696a);
            for(float j:{-1.f,1.f})slab(j*(halfWidth-.19f),j*halfWidth,lift+.031f,pearl);
            if(i%8<4)slab(-.21f,.21f,lift+.031f,pearl);
            if(i==4 || i==5 || i==count-6 || i==count-5)
                for(int j=-5;j<=5;++j)if(j)slab(j*2.26f-.65f,j*2.26f+.65f,lift+.032f,pearl);
        }else{
            for(int j=-3;j<3;++j) {
                float l=j*halfWidth/3;
                Paint paint=(i/6+j)%5==0?0x938e84:(i+j)%7?0xaba798:0xb4afa2;
                if(std::abs(j)==3 && i%19>14)continue;
                slab(l,l+halfWidth/3-.13f,lift,paint);
            }
            if(i%7==1)slab(-.19f,.19f,lift+.031f,cream);
        }
        if (i%2==1)scene.reserve(s.at,halfWidth+.52);
    }
}

void wind(PeriodScene& scene,Site s,float high) {
    scene.beam(s.p(0,0,-.7f),s.p(0,0,high),.061f,pearl,6);
    auto ring=[&](int k,int j){
        float t=k*.2f,r=.48f-t*.284f;
        return s.p(r*std::cos(tau*j/9),t*3.78f,high+.25f-.85f*t*t+r*std::sin(tau*j/9));
    };
    for(int k=0;k<5;++k)for(int j=0;j<9;++j)
        scene.g.quad(ring(k,j),ring(k,j+1),ring(k+1,j+1),ring(k+1,j),k%2?pearl:0xe26721);
    scene.reserve(s.at,3);
}

void aircraft(PeriodScene& scene,Site s,Paint trim) {
    auto& g=scene.g;
    if(!scene.clear(s,13.8f,14))return;
    auto ring=[&](int k,int j) {
        constexpr float along[]={6.36f,5.67f,4.35f,3.51f,-1.47f,-4.31f,-6.12f};
        constexpr float radius[]={.045f,.51f,.76f,.83f,.82f,.48f,.14f};
        return s.p(std::cos(tau*j/12)*radius[k],along[k],1.74f+(k>4?.21f*(k-4):0)+radius[k]*std::sin(tau*j/12));
    };
    for(int i=0;i<6;++i)for(int j=0;j<12;++j){
        const Paint colour=(j==5 || j==11)?trim:i==2 && j<6?navy:pearl;
        g.quad(ring(i,j),ring(i,j+1),ring(i+1,j+1),ring(i+1,j),colour,.28f);
    }
    for(float l:{-1.f,1.f}) {
        auto foil=[&](float y,float h,float length,float depth){
            const auto a=s.p(0,y,h),b=s.p(0,y-depth,h);
            const auto c=s.p(l*length,y-depth*1.74f,h+.47f),d=s.p(l*length,y-depth*1.31f,h+.47f);
            const Vec under{0,0,-.14f};
            g.quad(a,b,c,d,pearl,.21f);
            g.quad(d+under,c+under,b+under,a+under,ash);
            g.quad(a,d,d+under,a+under,steel);
            g.quad(c,b,b+under,c+under,ash);
            g.quad(c,d,d+under,c+under,trim);
        };
        foil(1.3f,1.23f,6.62f,2.09f);
        foil(-4.49f,4.13f,2.38f,.98f);
        scene.beam(s.p(l*1.02f,-1.77f,2.03f),s.p(l*1.1f,-3.8f,2.23f),.456f,pearl,10);
        scene.beam(s.p(l*1.02f,-1.73f,2.03f),s.p(l*1.1f,-3.93f,2.23f),.332f,onyx,10);
        for(int j=0;j<5;++j)s.box(l*.811f,2.83f-.87f*j,1.76f,.047f,.39f,.32f,navy,.45f);
        s.box(l*.116f,-5.06f,2.36f,.136f,1.31f,1.77f,pearl);
        g.quad(s.p(l*.17f,-3.81f,2.13f),s.p(l*.17f,-6.1f,2.04f),s.p(l*.17f,-5.83f,4.27f),
               s.p(l*.17f,-5.04f,4.31f),trim);
    }
    for(float j:{-1.f,0.f,1.f}){
        const float x=1.49f*j,y=j?-.94f:4.23f;
        scene.beam(s.p(x,y,.30f),s.p(x,y,1.24f),.092f,steel);
        scene.beam(s.p(x-.109f,y,.30f),s.p(x+.109f,y,.30f),.31f,onyx,8);
    }
    scene.reserve(s.at,8);
}
}

void PeriodScene::france(){
    // Airfield on the south-west side of the circuit. The runway runs
    // parallel to the pits and emerges behind the lower tribunes.
    const Pt arp{331,493},axis=normalise(Pt{.797,.602});
    runway(*this,arp-axis*814,arp+axis*802,15,true,.12f);
    auto flight=[&](float along,float out){return arp+axis*along+axis.right()*out;};
    auto apron=[&](int first,int last,float side,float width){
        for(int i=first;i<last;i+=5)for(int j=0;j<5;++j){
            float r=side+width*.2f*j,t=r+width*.2f;
            g.ground(flight(i,r),flight(i+5,r),flight(i+5,t),flight(i,t),j==0?0x807b74:0x9b988d,.16f);
        }
    };
    apron(-70,192,15,83);
    apron(-269,-257,15,51);
    apron(-257,-54,55,11);
    for(int i=0;i<4;i++){
        const int x=i*52-35;
        Site hangar(g,flight(x,114),axis.right()*-1);
        shed(hangar,46,30,9.9f,0xd3d3ca,blue);
        if(i==2)panel(hangar,"LE CASTELLET",blue,19.63f,1.58f,8.63f,15.25f);
        aircraft(*this,Site(g,flight(x+2,65),Pt{.91,-.43}),i%2?navy:vermilion);
    }
    aircraft(*this,Site(g,flight(143,54),Pt{.55,-.83}),navy);
    wind(*this,Site(g,flight(-152,24),axis),8.1f);
    wind(*this,Site(g,flight(261,24),axis),7.4f);
    // Low concrete tower with a projecting octagonal cab and a rotating
    // beacon housing above the field apron.
    auto tower=Site(g,flight(186,103),axis.right()*-1);
    tower.box(0,0,-1,7,7,14,0xd3cebc);
    for(int j=0;j<8;++j){
        auto p=[&](int t,float h,float r){return tower.p(std::cos(t*tau/8)*r,std::sin(t*tau/8)*r,h);};
        for(int k=0;k<3;++k){
            constexpr float radius[]={4.36f,6.1f,6.56f,6.7f},ht[]={11.86f,13.54f,16.54f,17.f};
            g.quad(p(j,ht[k],radius[k]),p(j+1,ht[k],radius[k]),p(j+1,ht[k+1],radius[k+1]),
                   p(j,ht[k+1],radius[k+1]),k==1?0x34505c:pearl,.26f);
        }
        beam(p(j,13.51f,6.11f),p(j,16.57f,6.59f),.09f,pearl);
        auto o=tower.p(0,0,17);
        g.quad(o,p(j,17,6.7f),p(j+1,17,6.7f),o,ash);
    }
    mast(tower,20.1f);
    reserve(tower.at,8);
    tribune(54,-28,7,15,true,blue);
    tribune(-98,-31,7,13,false,vermilion);
    tribune(181,-31,5,12,false,pearl);
    banners(-99,-1,11,"PAUL RICARD",blue);
    banners(48,-1,10,"FRANCE",vermilion);
    bridge(228,"ELF",blue);
    trees(-277,187,-1,47,66,8);
    shed(inward(-35,94),34,18,5,0xddd8c6,blue);
    paddock(inward(126,71),19);
    mast(inward(79,57),22);
    trees(164,398,1,41,71,8);
    // Closed continuation of the long course. Two short paint scars on
    // the old strip and the tyre row make La Bretelle unambiguous.
    auto closed=[&](int k,bool before,int metres){
        const Pt dir=heading(k)*(before?-1:1);
        for(int i=24;i<metres;i+=3) {
            auto p=[&](int a,double b){return at(k)+dir*a+dir.right()*b;};
            if(!clear(Site(g,p(i,0),dir),14,5,1))continue;
            g.ground(p(i,-6),p(i+3,-6),p(i+3,6),p(i,6),0x6e6d6a,.084f);
            for(int s:{-1,1})g.ground(p(i,5.65*s),p(i+3,5.65*s),p(i+3,5.86*s),p(i,5.86*s),cream,.117f);
        }
    };
    closed(487,false,232);
    closed(711,true,272);
    tribune(400,-31,6,11,false,blue);
    tribune(531,-46,3,13,false,vermilion);
    tribune(652,-51,4,11,false,blue);
    banners(417,-1,7,"GOODYEAR",navy);
    banners(506,-1,4,"RICARD",blue);
    banners(573,1,4,"ELF",blue);
    piles(505,-1,21,vermilion);
    piles(548,1,15,pearl);
    piles(658,-1,23,blue);
    towerCrane(603,-59,19,mustard);
    camp(732,-54,5,vermilion);
    // A long, open fast run to Signes with low scrub on the limestone.
    banners(691,-1,8,"PAUL RICARD",blue);
    bridge(836,"GOODYEAR",navy);
    trees(760,1029,-1,39,72,9);
    trees(918,1231,1,37,82,9);
    hillside(996,-71,302,83,8,0x837e45,straw);
    shed(inward(1078,42),17,9,3.7f,pearl,blue);
    marshalling(1120,-1,true);
    trees(1178,1483,-1,31,89,6);
    banners(1297,1,7,"ELF",blue);
    mast(inward(1425,29),22);
    camp(1488,-66,6,blue);
    bridge(1552,"FRANCE",vermilion);
    trees(1532,1887,-1,51,96,6);
    trees(1436,1700,1,44,82,10);
    hillside(1652,-78,283,104,8.5f,dry,straw);
    banners(1682,-1,9,"GOODYEAR",navy);
    banners(1827,-1,9,"CAMEL",gold);
    tribune(1902,-56,6,11,false,blue);
    piles(1905,-1,22,blue);
    marshalling(2023,-1,true);
    // Double Droite du Beausset, Bendor, the esses and the slow return
    // onto the straight. Terracotta roofs behind the pine line.
    trees(1902,2390,-1,45,88,6);
    trees(2226,2498,1,31,67,8);
    banners(2142,-1,8,"ELF",blue);
    banners(2261,-1,9,"PAUL RICARD",blue);
    piles(2248,-1,14,pearl);
    piles(2361,-1,21,vermilion);
    tribune(2433,-46,5,11);
    banners(2450,-1,7,"FRANCE",vermilion);
    towerCrane(2473,46,22,blue);
    cottage(inward(2533,-103),17,10,2,0xe4ccaa,terracotta);
    trees(2409,2656,-1,53,96,7);
    camp(2670,-56,5,blue);
    tribune(2683,-41,4,9);
    piles(2680,-1,11,blue);
    banners(2726,1,4,"AGIP",gold);
    piles(2840,1,13,pearl);
    trees(2858,3218,-1,38,72,7);
    trees(2923,3258,1,36,69,8);
    banners(2961,1,7,"ELF",blue);
    bridge(3044,"RICARD",blue);
    cottage(inward(3123,-81),23,12,1,0xd9bd8c,terracotta);
    hillside(3152,-102,229,96,6,loam,straw);
    tribune(3291,42,5,12,false,blue);
    banners(3344,1,8,"GOODYEAR",navy);
    piles(3369,1,18,pearl);
    trees(3301,n-10,1,54,79,8);
    tribune(3466,-52,4,12);
    tribune(3551,-51,4,14,false,vermilion);
    piles(3504,-1,26,blue);
    towerCrane(3508,-65,19,mustard);
    banners(3501,-1,6,"PAUL RICARD",blue);
    bridge(3632,"ELF",blue);
    marshalling(3629,-1,true);
}

void PeriodScene::silverstone(){
    // Remnants of the wartime triangular field, the old T2 profiles and
    // farm machinery. These hardstandings are scenery outside the rails.
    runway(*this,{158,410},{1678,811},19,false,.105f);
    runway(*this,{335,916},{1180,128},16,false,.146f);
    runway(*this,{701,341},{1450,1071},16,false,.187f);
    auto hangar=[&](int k,float offset,float w,float d,Paint end){
        Site s=inward(k,offset);
        if(!clear(s,w+3,d+4,1))return;
        float a=w*.5f,b=d*.5f;
        s.box(0,0,-1.96f,w,d,10.53f,0x81857c);
        for(float j:{-1.f,1.f}) {
            g.quad(s.p(-j*a,0,10.62f),s.p(j*a,0,10.62f),s.p(j*a,j*b,8.54f),s.p(-j*a,j*b,8.54f),0x626866);
            g.quad(s.p(j*a,-b,8.51f),s.p(j*a,b,8.51f),s.p(j*a,0,10.65f),s.p(j*a,0,10.65f),end);
            s.box(j*a,0,6.45f,.18f,d,.89f,0x414a4e);
            for(int i=-6;i<=6;++i)s.box(j*a,i*(b/6.2f),-.55f,.24f,.11f,8.92f,ash);
        }
        for(int i=-6;i<=6;++i) {
            float x=i*w/13.f;
            s.box(x,b,0,w/13-.07f,.27f,8.46f,i<-4 || i>=4?end:0x424c49);
            s.box(x,b+.18f,5.59f,w/13-.24f,.12f,.81f,0x4e6163,.32f);
            s.box(x-w/26,b+.1f,0,.125f,.24f,8.5f,pearl);
            for(float j:{-1.f,1.f})
                beam(s.p(x,j*b,8.73f),s.p(x,0,10.73f),.138f,0x90918b,4);
        }
        s.box(0,b+.12f,8.36f,w+1,.58f,.44f,end);
        reserve(s.at,std::hypot(a,b));
    };
    // Low pit row, Woodcote seating and the village of temporary
    // marquees and transporters behind the pits on the way to Copse.
    tribune(-150,-32,7,14,false,blue);
    tribune(-21,-28,7,15,true,green);
    tribune(114,-30,8,13,true,blue);
    tribune(242,-31,6,12,false,vermilion);
    banners(-138,-1,10,"SILVERSTONE",green);
    banners(35,-1,10,"BRITISH GP",blue);
    bridge(219,"GOODYEAR",navy);
    mast(inward(133,-59),31);
    camp(110,65,12,vermilion);
    camp(215,72,8,blue);
    shed(inward(259,44),38,15,4.76f,0xc1b49c,green);
    paddock(inward(279,91),23);
    trees(149,366,-1,47,83,8);
    towerCrane(326,44,19,mustard);
    // Copse, the open left arc of Maggotts and the single long
    // Becketts. Hay-coloured stubble and hedgerows break the skyline.
    tribune(384,-46,6,14,false,green);
    tribune(487,-55,6,14,false,blue);
    tribune(589,-42,4,12);
    piles(458,-1,26,vermilion);
    banners(392,-1,9,"GOODYEAR",navy);
    banners(528,-1,7,"LUCAS",green);
    trees(426,769,-1,62,96,7);
    trees(663,854,1,37,69,10);
    mast(inward(722,35),16);
    cottage(inward(761,-95),18,10,2,0x9a6145,0x5a5250);
    shed(inward(833,-67),26,13,4.01f,0xb0ae90,green);
    banners(857,1,6,"CANON",vermilion);
    tribune(961,45,5,10);
    hillside(995,-54,226,74,4.8f,grass,0x8e9f56);
    trees(1027,1151,-1,52,74,8);
    marshalling(1122,1,true);
    banners(1160,-1,7,"CAMEL",gold);
    camp(1192,-65,10,green);
    tribune(1290,-51,5,13,false,blue);
    tribune(1382,-53,5,12,false,green);
    tribune(1473,-48,4,11);
    towerCrane(1332,45,25,vermilion);
    piles(1350,-1,21,blue);
    banners(1324,-1,7,"LUCAS",green);
    wind(*this,inward(1513,61),7.41f);
    trees(1542,1686,-1,68,107,8);
    // Two ribbed wartime sheds face Hangar Straight. The long spectator
    // bank on the far side opens out towards the Stowe access road.
    hangar(1729,68,59,28,0x4f634c);
    hangar(1817,69,59,29,0x586761);
    van(inward(1813,38),pearl,true);
    mast(inward(1874,48),17);
    banners(1667,-1,8,"SHELL",vermilion);
    bridge(1941,"GOODYEAR",navy);
    trees(1821,2144,-1,75,97,8);
    hillside(2063,-67,344,93,5.3f,grass,0x96a55c);
    banners(2129,1,8,"CANON",vermilion);
    marshalling(2205,-1,true);
    camp(2263,-63,7,blue);
    tribune(2393,-40,5,12,false,blue);
    tribune(2493,-54,6,14,false,green);
    tribune(2592,-54,5,13);
    trees(2380,2778,-1,76,91,9);
    banners(2407,-1,8,"SILVERSTONE",green);
    banners(2540,-1,9,"GOODYEAR",navy);
    piles(2507,-1,32,vermilion);
    towerCrane(2579,43,21,mustard);
    // Old uninterrupted descent to Club and the long run up to Abbey.
    trees(2637,2823,1,50,78,9);
    banners(2732,-1,8,"LUCAS",green);
    shed(inward(2813,-55),18,10,3.86f,0xaf936a,0x616a56);
    cottage(inward(2847,-83),16,9,2,0xa56043,0x524746);
    camp(2922,-48,6,vermilion);
    tribune(3068,-45,6,11);
    tribune(3179,-46,6,12,false,green);
    tribune(3293,-43,6,12,false,blue);
    banners(3077,-1,7,"CANON",vermilion);
    banners(3193,-1,9,"BRITISH GP",blue);
    piles(3173,-1,27,vermilion);
    trees(3156,3544,-1,63,93,7);
    hillside(3374,65,254,87,6,grass,0x92a65c);
    bridge(3507,"SILVERSTONE",green);
    banners(3590,1,9,"GOODYEAR",navy);
    trees(3541,3754,-1,26,47,8);
    mast(inward(3726,44),21);
    tribune(3742,54,4,10);
    // Bridge and the offset chicane used from 1987. Leave the inside
    // open to the temporary paddock and the service vehicles.
    trees(3784,4029,-1,31,65,7);
    bridge(3918,"DAILY EXPRESS",navy);
    banners(3943,1,7,"SHELL",vermilion);
    paddock(inward(4117,68),16);
    camp(4058,107,6,green);
    tribune(4113,-39,6,12,false,vermilion);
    tribune(4248,-54,4,13,false,green);
    tribune(4309,-44,4,13);
    tribune(4438,-39,7,14,true,blue);
    tribune(4548,-44,5,15,true,green);
    piles(4229,1,15,blue);
    piles(4309,-1,21,pearl);
    banners(4193,-1,7,"GOODYEAR",navy);
    banners(4320,-1,8,"LUCAS",green);
    towerCrane(4415,55,23,vermilion);
    trees(4258,4593,-1,67,118,7);
    banners(4511,-1,7,"BRITISH GP",blue);
    shed(inward(4564,72),23,15,4.7f,0xb5977e,green);
    marshalling(4632,-1,true);
}

namespace {
// The spectator banks are part of the ground, with each person and
// flag placed on the same triangles that support the grass slope.
void enclosure(PeriodScene& scene,int station,float offset,float width,float depth,float high,
               Paint grassPaint,std::array<Paint,3> flag,int occupancy=65){
    auto& g=scene.g;
    auto site=scene.inward(station,offset);
    constexpr int rows=15;
    const int cols=int(width/1.6f);
    std::vector<std::array<Vec,rows+1>> bank(cols+1);
    auto node=[&](int i,int j){
        float x=i*2.f/cols-1,y=float(j)/rows;
        Pt p=site.xy(width*x*.5f,(.5f-y)*depth);
        const float bank=std::max(0.f,std::min(1.f,(1.f-std::abs(x))*4));
        float lift=high*bank*(y>.73f?(1.f-y)/.27f:y/.73f);
        if(lift>0 && !scene.clear(Site(g,p,site.face),4,5,1))lift=0;
        return g.road(p,lift-.18f);
    };
    for(int i=0;i<=cols;++i) for(int j=0;j<=rows;++j)bank[i][j]=node(i,j);
    const auto across=v3(site.face.right()*-1),front=v3(site.face);
    auto paintBanner=[&](Vec o){
        scene.beam(o-Vec{0,0,.13f},o+Vec{0,0,4.77f},.035f,steel,5);
        Vec wave=across*2.26f+front*.47f;
        for(int t=0;t<3;t++) {
            auto a=o+Vec{0,0,4.72f-.44f*t};
            Vec step{0,0,.434f},billow=wave*.5f+front*.24f;
            g.quad(a,a-step,a+billow-step,a+billow,flag[t]);
            g.quad(a+billow,a+billow-step,a+wave-step,a+wave,flag[t]);
        }
    };
    constexpr Paint shirts[]={pearl,navy,0x8a472d,0x81654b,vermilion,0x7d847d,0xd6bf85,green,0x826381,0x5a7da7,mustard};
    for(int i=0;i<cols;++i)for(int j=0;j<rows;++j) {
        auto a=bank[i][j],b=bank[i+1][j],d=bank[i+1][j+1],e=bank[i][j+1];
        g.quad(a,e,d,b,grassPaint,0,.966f+.058f*g.rand());
        if(j>10 || j<1 || i<.12f*cols || i>.88f*cols)continue;
        auto foot=(a+d)*.5f;
        if(foot.z<.2f+g.alt({foot.x,foot.y}))continue;
        if(j==10 && i%20==8)paintBanner(foot);
        if(i%18==5 || g.rand()*100>occupancy)continue;
        for(int m:{-1,1}) {
            auto footPoint=foot+(b-a)*(.24f*m);
            float h=1.31f+g.rand()*.26f;
            auto patch=[&](Vec lo,Vec hi,float radius,Paint paint) {
                auto ext=across*radius,f=front*radius;
                g.quad(lo-ext,hi-ext,hi+ext,lo+ext,paint);
                g.quad(lo-f,hi-f,hi+f,lo+f,paint,0,.82f);
            };
            auto hip=footPoint+Vec{0,0,h*.49f},shoulder=footPoint+Vec{0,0,h};
            patch(footPoint-Vec{0,0,.25f},hip,.17f,g.rand()>.56f?0x485563:onyx);
            auto chest=g.rand()<.21f?flag[g.rng()%3]:shirts[g.rng()%std::size(shirts)];
            patch(hip,shoulder,.223f,chest);
            patch(shoulder,shoulder+Vec{0,0,.246f},.127f,0xc38f67);
            if(g.rand()>.36f)patch(shoulder+Vec{0,0,.18f},shoulder+Vec{0,0,.27f},.14f,g.rand()>.5f?pearl:chest);
        }
    }
    for(float x=-width*.5f;x<width*.5f;x+=depth*.37f)scene.reserve(site.xy(x,0),depth*.51f);
}
}

void PeriodScene::hungary(){
    constexpr std::array<Paint,3> national{vermilion,pearl,green};
    // Crest of the bowl. The grandstand colours and the low box line
    // follow the alignment of the original timing straight.
    tribune(-75,-31,8,16,true,vermilion);
    tribune(71,-32,8,16,true,pearl);
    tribune(199,-32,6,15,false,green);
    banners(-98,-1,9,"MAGYAR",vermilion);
    banners(30,-1,10,"HUNGARORING",green);
    banners(183,-1,8,"BUDAPEST",vermilion);
    mast(inward(178,54),25);
    shed(inward(222,46),22,11,5.16f,0xd3cab3,green);
    camp(171,86,10,green);
    paddock(inward(283,62),18);
    trees(-161,321,-1,58,86,9);
    bridge(273,"GOODYEAR",navy);
    // Long opening right, then the steepest descent and the bottom of
    // the circuit. Banks of fans look back over the lower return leg.
    enclosure(*this,364,-56,141,49,10.5f,straw,national);
    tribune(456,-56,5,12,false,vermilion);
    enclosure(*this,539,-65,139,42,10.5f,dry,national,71);
    towerCrane(432,41,23,mustard);
    piles(469,-1,21,vermilion);
    banners(410,-1,8,"CAMEL",gold);
    banners(527,-1,7,"MAGYAR",green);
    hillside(461,-107,305,95,17,dry,0xb2a962);
    trees(397,623,-1,91,146,8);
    trees(536,719,1,30,48,7);
    banners(648,1,7,"AGIP",gold);
    hillside(697,-64,169,71,8,grass,0x8b984f);
    trees(701,931,-1,36,76,6);
    banners(756,1,7,"GOODYEAR",navy);
    tribune(821,47,3,9);
    piles(812,1,17,pearl);
    shed(inward(890,-43),10,8,3.76f,pearl,green);
    marshalling(930,1,true);
    // In 1989 the redundant dogleg over the spring had gone. Keep this
    // climb open and sight the overbridge against the far brow.
    trees(970,1184,-1,42,88,6);
    piles(1020,-1,15,green);
    banners(1028,-1,7,"BUDAPEST",vermilion);
    hillside(1116,62,154,87,14,grass,0x879755);
    enclosure(*this,1217,-56,175,61,13.5f,dry,national,50);
    trees(1198,1452,1,41,76,7);
    bridge(1324,"HUNGARORING",green);
    hillside(1367,-104,221,83,12,loam,straw);
    tribune(1461,42,4,12,false,green);
    banners(1421,1,7,"CAMEL",gold);
    piles(1484,1,20,vermilion);
    trees(1468,1644,-1,37,74,7);
    towerCrane(1550,47,21,mustard);
    // Brown summer pasture, white farm buildings and a shallow ridge
    // around the far end of the track.
    cottage(inward(1632,-94),17,10,1,0xeee0c8,terracotta);
    cottage(inward(1656,-119),14,9,2,0xdbca9c,terracotta);
    trees(1609,1807,1,33,71,6);
    enclosure(*this,1714,-65,112,54,9,straw,national,53);
    banners(1679,-1,8,"AGIP",gold);
    banners(1806,-1,6,"GOODYEAR",navy);
    piles(1786,-1,19,pearl);
    camp(1878,-38,8,green);
    trees(1861,2037,-1,48,79,7);
    marshalling(1934,1);
    tribune(2013,-42,5,11);
    banners(1999,-1,7,"BUDAPEST",vermilion);
    piles(2070,-1,14,vermilion);
    piles(2117,1,11,green);
    shed(inward(2168,-48),11,8,3.8f,0xceb68b,green);
    // Linked changes of direction, with views back towards the
    // straight across the open hollow.
    trees(2177,2363,-1,36,98,6);
    banners(2221,1,7,"HUNGARORING",green);
    piles(2267,1,17,pearl);
    hillside(2355,87,192,97,5.6f,grass,0x8d9950);
    enclosure(*this,2443,-61,127,48,8.5f,dry,national,47);
    banners(2401,-1,7,"CAMEL",gold);
    trees(2486,2722,-1,42,75,8);
    trees(2557,2764,1,33,65,9);
    marshalling(2628,1,true);
    bridge(2702,"AGIP",gold);
    tribune(2791,-44,4,11);
    banners(2785,-1,8,"GOODYEAR",navy);
    piles(2801,-1,16,green);
    hillside(2856,-72,172,74,11,grass,dry);
    trees(2815,3003,1,59,103,7);
    // The last descent swings down below a ridge of standing spectators.
    enclosure(*this,2972,-58,126,51,9,straw,national,66);
    banners(3002,-1,6,"BUDAPEST",vermilion);
    piles(3068,-1,16,pearl);
    towerCrane(3061,47,23,mustard);
    trees(3104,3282,-1,49,88,7);
    camp(3167,-62,6,green);
    banners(3226,1,6,"MAGYAR",green);
    tribune(3349,48,4,13,false,pearl);
    tribune(3429,49,4,14,false,green);
    piles(3396,1,23,vermilion);
    trees(3362,3507,1,62,118,6);
    banners(3401,1,8,"CAMEL",gold);
    marshalling(3511,-1,true);
    shed(inward(3541,57),16,11,4.26f,0xe6d8b7,green);
    enclosure(*this,3617,-64,147,61,12,dry,national,78);
    tribune(3719,-47,5,14,false,vermilion);
    tribune(3803,-37,4,13,false,green);
    piles(3630,-1,23,pearl);
    banners(3562,-1,6,"AGIP",gold);
    banners(3686,-1,8,"BUDAPEST",vermilion);
    bridge(3835,"HUNGARORING",green);
}

void PeriodScene::estoril(){
    constexpr std::array<Paint,3> club{green,pearl,vermilion};
    // Race control and press terrace of the original pit complex. The
    // modern rebuilding, tunnels and tower came later.
    Site box=inward(61,29.5);
    box.box(0,0,-1,16,8,6.12f,0xeee5c7);
    box.box(0,.41f,5.12f,17.28f,9.46f,.33f,0xf6f2db);
    box.box(0,-.28f,5.45f,15.43f,6.26f,2.42f,0x445559,.52f);
    for(int i=-6;i<=6;++i)
        box.box(1.23f*i,2.88f,5.47f,.13f,.18f,2.36f,pearl);
    for(float j:{-1.f,1.f}){
        box.box(j*7.84f,1.65f,5.12f,.36f,6.33f,3.05f,pearl);
        box.box(j*7.98f,3.81f,-.42f,.47f,1.04f,5.61f,terracotta);
    }
    box.box(0,.63f,7.87f,17.11f,9.52f,.57f,0xe2dbc7);
    box.box(0,5.36f,8,17.22f,.21f,.39f,green);
    panel(box,"ESTORIL",green,13.36f,1.5f,3.12f,4.16f);
    for(int j=-2;j<=2;++j) {
        box.box(3.03f*j,4.94f,5.28f,.066f,.063f,1.33f,steel);
        box.flag(3.37f*j,-3.28f,12.36f,j%2?green:vermilion);
    }
    box.box(0,4.94f,6.56f,15.7f,.066f,.067f,steel);
    reserve(box.at,11);
    tribune(-188,-28,7,14,true,green);
    tribune(-53,-27,8,16,true,pearl);
    tribune(89,-29,8,14,true,vermilion);
    tribune(229,-33,7,13,false,green);
    banners(-144,-1,8,"ESTORIL",green);
    banners(-33,-1,9,"PORTUGAL",vermilion);
    banners(83,-1,9,"GALP",0xe06821);
    mast(inward(-149,48),24);
    camp(119,59,7,pearl);
    shed(inward(151,45),34,16,4.77f,0xe7dbc4,green);
    trees(-183,294,-1,62,103,9);
    bridge(225,"GOODYEAR",navy);
    // The opening pair of fast rights below the red roofs.
    enclosure(*this,355,-65,166,51,8,straw,club,58);
    tribune(431,-49,5,13,false,green);
    trees(372,594,-1,71,138,8);
    towerCrane(419,43,19,mustard);
    banners(363,-1,8,"CAMEL",gold);
    piles(411,-1,21,pearl);
    cottage(inward(517,-92),16,10,1,0xffe6c6,terracotta);
    cottage(inward(566,-81),12,8,2,0xf1d9ad,terracotta);
    trees(530,717,1,27,62,8);
    banners(604,-1,8,"ESTORIL",green);
    hillside(662,-74,182,106,11,grass,dry);
    trees(665,843,-1,33,78,6);
    marshalling(706,-1,true);
    // Close, opposing legs around the tight third corner and turn four.
    bridge(821,"AGIP",gold);
    camp(865,-44,7,green);
    tribune(967,-46,4,11);
    banners(921,-1,7,"PORTUGAL",vermilion);
    piles(972,-1,20,green);
    trees(981,1138,-1,36,72,8);
    trees(1086,1202,1,33,52,6);
    banners(1133,1,6,"GALP",0xe06821);
    mast(inward(1151,-39),15);
    piles(1248,1,21,pearl);
    tribune(1274,41,4,10);
    trees(1246,1368,1,49,81,7);
    banners(1290,1,7,"CAMEL",gold);
    marshalling(1442,-1,true);
    trees(1416,1638,-1,29,57,6);
    // The climbing leg and the high back straight overlook a patchwork
    // of pale fields, a few windbreaks and small isolated quintas.
    shed(inward(1532,56),18,11,4.1f,0xd3c299,terracotta);
    banners(1552,-1,7,"GOODYEAR",navy);
    trees(1550,1806,1,42,71,8);
    cottage(inward(1652,80),22,11,2,0xffefcb,terracotta);
    hillside(1751,65,156,68,6,loam,dry);
    trees(1762,1953,-1,33,56,7);
    bridge(1822,"ESTORIL",green);
    towerCrane(2000,-44,18,mustard);
    tribune(2026,-47,5,10);
    banners(2037,1,7,"GALP",0xe06821);
    piles(2084,1,21,vermilion);
    trees(2096,2263,1,37,81,7);
    banners(2169,1,7,"GOODYEAR",navy);
    shed(inward(2296,-48),13,9,3.83f,0xd9c1a6,terracotta);
    // The tight interior right, then the original uninterrupted
    // rising sweep through Tanque. No later low-speed diversion.
    trees(2278,2502,1,21,57,7);
    banners(2375,-1,7,"AGIP",gold);
    marshalling(2457,1,true);
    tribune(2567,-39,4,11,false,green);
    banners(2550,-1,8,"PORTUGAL",vermilion);
    piles(2585,-1,19,pearl);
    hillside(2662,-86,161,91,9,dry,straw);
    trees(2633,2838,-1,38,79,6);
    trees(2738,2862,1,30,54,7);
    bridge(2780,"GALP",0xe06821);
    cottage(inward(2827,-112),18,13,2,0xf5deb0,terracotta);
    banners(2852,-1,8,"ESTORIL",green);
    enclosure(*this,2924,-59,123,48,10,dry,club,48);
    trees(2868,3182,1,34,76,6);
    hillside(3051,-96,210,101,15,dry,straw);
    trees(3029,3193,-1,31,66,7);
    banners(3078,-1,8,"CAMEL",gold);
    piles(3105,-1,18,green);
    marshalling(3173,-1,true);
    piles(3228,1,17,pearl);
    // The long final parabolic right. Red tiled roofs are visible as
    // the road falls towards the pit entry.
    for(int i=0;i<6;++i){
        auto s=inward(3244+i*29,-96-17.f*(i%2));
        cottage(s,13+(i%3)*3.f,10,1+i%2,0xf9e5be,terracotta);
    }
    tribune(3366,-52,5,12);
    tribune(3478,-57,6,14,false,green);
    enclosure(*this,3589,-62,155,55,9,straw,club);
    trees(3287,3631,-1,68,115,6);
    trees(3303,3593,1,29,76,7);
    banners(3312,-1,7,"GOODYEAR",navy);
    banners(3452,-1,7,"PORTUGAL",vermilion);
    banners(3595,-1,7,"GALP",0xe06821);
    piles(3520,-1,21,vermilion);
    towerCrane(3626,51,21,mustard);
    trees(3669,4025,-1,40,81,7);
    camp(3777,-36,7,green);
    bridge(3804,"ESTORIL",green);
    tribune(3928,-32,6,11);
    banners(3892,-1,8,"CAMEL",gold);
    trees(3875,4132,1,33,76,9);
    paddock(inward(4141,56),18);
    mast(inward(4101,-63),24);
}

void PeriodScene::jerez(){
    // Position registered against the circuit survey. The four observation
    // levels, three enclosed, overlook the short start/finish straight
    // from a separate knoll inside the original circuit.
    constexpr std::array<Paint,3> national{vermilion,mustard,vermilion};
    constexpr Paint lime=0xf9efd9,stone=0xcd9c61,sherry=0xa1251d;
    const Pt top{686,557};
    const float crown=g.alt(at(4000))+29.5f;
    Site lookout(g,top,at(4000)-top);
    lookout.base=crown;
    auto ring=[&](int i,int j){
        const double a=tau*i/44;
        const float l=j/8.f;
        double r=std::lerp(13.,73.+8.7*std::sin(a*3)+5.3*std::cos(a*5),double(l));
        auto p=top+Pt{std::cos(a),std::sin(a)}*r;
        auto h=std::lerp(crown,g.alt(p)-.26f,l*l*(3-2*l));
        return v3(p,h);
    };
    for(int i=0;i<44;++i){
        g.quad(ring(i,0),ring(i+1,0),v3(top,crown),v3(top,crown),0xb9a478);
        for(int j=0;j<8;++j) {
            g.quad(ring(i,j),ring(i,j+1),ring(i+1,j+1),ring(i+1,j),j<4?dry:straw,0,.91f+g.rand()*.11f);
        }
    }
    reserve(top,68);
    lookout.box(0,0,-.3f,4.31f,4.31f,22.1f,pearl);
    for(int j:{-1,1}){
        lookout.box(j*2.1f,0,0,.52f,4.83f,20.94f,0xd9cbae);
        for(int k=0;k<6;++k)lookout.box(j*2.4f,0,k*1.47f+1.3f,.054f,1.29f,1.05f,0x5c6162);
    }
    for(int f=0;f<4;++f){
        const float z=10.55f+3.29f*f;
        const float w=f>=2?10.f:8.1f;
        lookout.box(0,0,z,w,w,.43f,lime);
        if(f<3){
            lookout.box(0,0,z+.43f,w-.48f,w-.48f,2.86f,0x354d55,.47f);
            for(int j:{-1,1})for(int k=-3;k<=3;k++) {
                lookout.box(j*(.5f*w-.19f),w*k*.152f,z+.42f,.18f,.134f,2.87f,lime);
                lookout.box(w*k*.152f,j*(.5f*w-.19f),z+.42f,.134f,.18f,2.87f,lime);
            }
        }
        for(int j:{-1,1}){
            lookout.box(0,j*w*.5f,z,w,.113f,.8f,sherry);
            lookout.box(j*w*.5f,0,z,.113f,w,.8f,sherry);
            if(f==3)lookout.box(0,j*w*.5f,z+.88f,w,.09f,.18f,cream);
        }
    }
    panel(lookout,"TIO PEPE",sherry,9.97f,1.15f,20.53f,5.13f);
    // Rooftop bottle-shaped sign. Simplified as painted solid geometry.
    beam(lookout.p(0,0,21.69f),lookout.p(0,0,27.7f),1.21f,0x213527,16);
    beam(lookout.p(0,0,27.3f),lookout.p(0,0,28.41f),.92f,0x213527,16);
    beam(lookout.p(0,0,28.18f),lookout.p(0,0,30.44f),.58f,sherry,12);
    beam(lookout.p(0,0,29.37f),lookout.p(0,0,29.78f),1.89f,sherry,16);
    beam(lookout.p(0,0,23.1f),lookout.p(0,0,25.38f),1.28f,lime,16);
    // Grandstands on the right. The garage row and narrow service
    // road sit on the left, without the later over-track annex.
    tribune(-138,29,6,14,false,vermilion);
    tribune(-20,29,7,16,true,mustard);
    tribune(106,28,7,17,true,vermilion);
    tribune(230,32,6,12,false,pearl);
    banners(-162,1,8,"JEREZ",sherry);
    banners(-46,1,9,"ESPANA",vermilion);
    banners(104,1,9,"REPSOL",navy);
    trees(-146,218,1,62,88,9);
    mast(inward(91,-51),21);
    camp(173,-64,9,vermilion);
    shed(inward(196,-42),24,12,4.16f,lime,sherry);
    bridge(213,"TIO PEPE",sherry);
    // Fast start to the climb with the dry cutting below the second
    // corner. White farmhouses face the olive groves.
    enclosure(*this,327,-59,141,46,9,dry,national,61);
    tribune(395,-40,4,13,false,vermilion);
    towerCrane(363,44,20,mustard);
    piles(346,-1,26,vermilion);
    banners(316,-1,7,"AGIP",gold);
    trees(401,560,-1,51,92,10);
    camp(466,-36,5,vermilion);
    banners(482,-1,6,"JEREZ",sherry);
    tribune(560,-44,5,11);
    piles(571,-1,17,pearl);
    banners(608,-1,6,"CAMEL",gold);
    trees(594,707,1,31,69,7);
    hillside(693,-69,151,76,9,0xb6915d,0xc4a973);
    piles(708,1,17,vermilion);
    banners(738,1,7,"REPSOL",navy);
    bridge(827,"GOODYEAR",navy);
    trees(802,985,-1,34,74,8);
    cottage(inward(882,73),17,11,2,lime,terracotta);
    cottage(inward(918,89),14,9,1,lime,terracotta);
    tribune(977,41,4,10,false,mustard);
    banners(958,1,8,"TIO PEPE",sherry);
    piles(963,1,18,pearl);
    // Changes of direction through the original inner loop. Sightline
    // to the tower on the right as the course drops south.
    trees(1019,1194,-1,46,87,9);
    marshalling(1093,-1,true);
    enclosure(*this,1152,-61,125,46,8.5f,stone,national,52);
    banners(1101,-1,8,"ESPANA",vermilion);
    piles(1148,-1,19,vermilion);
    shed(inward(1242,-58),16,8,4.11f,lime,green);
    trees(1230,1443,-1,56,94,11);
    banners(1262,-1,8,"AGIP",gold);
    piles(1334,-1,17,pearl);
    tribune(1322,-42,4,11);
    banners(1401,1,6,"JEREZ",sherry);
    mast(inward(1476,-36),16);
    camp(1498,-57,6,blue);
    piles(1538,1,14,vermilion);
    piles(1609,-1,16,pearl);
    trees(1540,1722,-1,42,94,9);
    // Dry Sack. The gravel lies at the foot of an occupied natural bank.
    bridge(1713,"REPSOL",navy);
    marshalling(1784,1,true);
    banners(1798,-1,8,"GOODYEAR",navy);
    enclosure(*this,1872,-61,136,45,11,straw,national,70);
    tribune(1954,-57,4,13,false,vermilion);
    tribune(2019,-47,4,12,false,mustard);
    towerCrane(1966,58,24,mustard);
    piles(1939,-1,31,vermilion);
    banners(1923,-1,8,"CAMEL",gold);
    trees(1944,2239,-1,62,108,9);
    trees(2079,2254,1,37,66,8);
    banners(2143,1,7,"TIO PEPE",sherry);
    // Return up to the high, flowing lefts beyond the hairpin.
    hillside(2251,-65,159,75,10,loam,straw);
    marshalling(2243,1,true);
    cottage(inward(2358,67),17,10,1,lime,terracotta);
    trees(2302,2533,1,33,57,7);
    bridge(2410,"JEREZ",sherry);
    banners(2470,1,6,"REPSOL",navy);
    hillside(2529,-81,192,76,12,dry,stone);
    tribune(2561,44,4,10);
    piles(2609,1,21,pearl);
    camp(2651,39,7,green);
    trees(2607,2802,-1,40,76,7);
    banners(2731,-1,6,"AGIP",gold);
    enclosure(*this,2869,-57,131,44,8.5f,straw,national,43);
    piles(2871,-1,19,vermilion);
    banners(2904,-1,6,"ESPANA",vermilion);
    trees(2876,3099,1,41,73,7);
    mast(inward(2978,-52),18);
    tribune(3029,-46,4,11,false,vermilion);
    banners(3027,-1,6,"GOODYEAR",navy);
    trees(3109,3247,-1,43,79,8);
    // Fast sweep, then a short braking chute down to Ducados.
    bridge(3183,"CAMEL",gold);
    marshalling(3238,1,true);
    enclosure(*this,3336,-62,144,47,10,straw,national,55);
    banners(3271,-1,8,"JEREZ",sherry);
    piles(3345,-1,17,pearl);
    trees(3398,3556,1,31,56,7);
    camp(3431,-57,6,blue);
    banners(3478,-1,7,"REPSOL",navy);
    piles(3540,-1,19,vermilion);
    mast(inward(3598,-38),16);
    tribune(3667,42,5,13);
    bridge(3691,"DUCADOS",blue);
    tribune(3788,46,5,14,false,pearl);
    tribune(3871,53,4,15,false,vermilion);
    tribune(3943,47,4,13,false,mustard);
    trees(3704,3940,1,62,103,8);
    banners(3774,1,8,"GOODYEAR",navy);
    banners(3872,1,7,"DUCADOS",blue);
    piles(3883,1,25,vermilion);
    towerCrane(3884,76,24,mustard);
    banners(3985,1,6,"TIO PEPE",sherry);
}
} // namespace df::graphics::grounds
