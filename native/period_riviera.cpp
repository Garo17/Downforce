#include "period_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::graphics::grounds {
namespace {
// Port Hercule before the modern land reclamation. This is a local
// registration to the 3,328 m route, in metres in the game's survey.
constexpr Pt coast[]={{119,412},{126,339},{166,301},{227,290},{259,260},{281,225},{290,165},
    {367,111},{393,107},{425,135},{503,220},{550,273},{578,307},{611,316},
    {672,379},{748,434},{852,477},{906,488},{971,482},{1030,460},{1094,428},{1153,396},{1200,364}};
constexpr Paint honey=0xe8cca5,peach=0xdca687,ochre=0xc88954,porcelain=0xf5efde,shutter=0x52614f;
constexpr Paint midnight=0x243957,burgundy=0x9d2432,slate=0x313c42,window=0x386477,putty=0xb9b5a6;
constexpr Paint stone[]={honey,0xecdabb,peach,0xddd6cc,0xdfa674,0xd0b6a3,0xe8dabb,0xcc9f7f};
constexpr Paint cloth[]={midnight,0xa74635,0x2d6264,porcelain,0x6499a3};
constexpr float level=-1.38f;
}

double harbourEdge(double x){
    if (x<coast[0].x) return 900;
    auto b=std::ranges::upper_bound(coast,x,{},&Pt::x);
    if (b==std::end(coast))return coast[std::size(coast)-1].y;
    auto a=b-1;
    return std::lerp(a->y,b->y,(x-a->x)/(b->x-a->x));
}

void PeriodScene::monaco(){
    // One flat, recessed harbour with stone facing. The western swim
    // stadium sits on its own platform. Seaward openings line the tunnel.
    auto lip=[&](double x){return Pt{x,harbourEdge(x)};};
    for(int i=0;i<270;++i) {
        const auto p=lip(120.+4*i),q=lip(124.+4*i);
        g.quad(v3(p,level),v3(q,level),v3({q.x,1200},level),v3({p.x,1200},level),
               0x286677,.56f,.98f+.038f*g.rand());
        const auto d=normalise(q-p).right()*-1;
        const auto a=p+d*2.2,b=q+d*2.2;
        const float top=g.alt(a)+.095f,next=g.alt(b)+.095f;
        g.quad(v3(q,-2.23f),v3(p,-2.23f),v3(p,top),v3(q,next),0x847d70,.13f);
        g.quad(v3(p,top),v3(q,next),v3(b,next),v3(a,top),0xd9ccae);
        if(i%3==1) {
            Site moor(g,p+d,normalise(q-p));
            moor.base=top;
            moor.box(0,0,-.09f,.34f,.37f,.49f,slate);
            moor.box(0,0,.39f,.57f,.51f,.11f,slate);
        }
        for(int j=0;j<24;j++){
            auto u=p+Pt{g.rand()*3,9+g.rand()*370},v=u+Pt{1.34+g.rand()*6,-.58};
            g.quad(v3(u,level+.02f),v3(v,level+.02f),v3(v+Pt{.22,.27},level+.02f),
                   v3(u+Pt{.22,.27},level+.02f),0x76a9ac,.63f,.71f+.34f*g.rand());
        }
    }
    // Boats face away from their berth. Pointed bow, flared hull,
    // cabin glass, saloon awning, sun decks, rails and standing rigging.
    auto yacht=[&](Pt p,Pt dir,float size,bool sail) {
        Site s(g,p,dir);
        s.base=level;
        const float w=(sail?.114f:.142f)*size;
        const auto accent=cloth[g.rng()%std::size(cloth)];
        auto bow=[&](float x,float y,float z){return s.p(w*x,size*y,z);};
        constexpr float y[]={-.5f,-.29f,.21f,.39f,.5f},x[]={.79f,.99f,1,.59f,.018f};
        for(float sign:{-1.f,1.f})for(int j=0;j<4;++j) {
            float u=sign*x[j],v=sign*x[j+1];
            auto a=bow(u,y[j],1.12f),b=bow(v,y[j+1],1.12f);
            g.quad(bow(u*.91f,y[j],-.16f),bow(v*.91f,y[j+1],-.16f),b,a,porcelain,.24f);
            g.quad(bow(0,y[j],1.12f),a,b,bow(0,y[j+1],1.12f),honey);
            beam(a,b,.078f,accent);
            beam(a,bow(u,y[j],1.8f),.04f,steel,4);
            beam(bow(u,y[j],1.8f),bow(v,y[j+1],1.8f),.043f,steel,4);
        }
        s.box(0,-size*.49f,-.2f,w*1.55f,.25f,1.37f,porcelain);
        s.box(0,-size*.09f,1.1f,w*1.63f,size*.47f,.91f,porcelain);
        s.box(0,-size*.09f,1.97f,w*1.47f,size*.42f,.97f,window,.64f);
        s.box(0,-size*.09f,2.94f,w*1.77f,size*.49f,.24f,porcelain,.24f);
        for(float sign:{-1.f,1.f})for(float j:{-.28f,-.18f,-.06f,.04f,.117f})
            s.box(sign*.75f*w,size*j,1.88f,.077f,.141f,1.14f,porcelain);
        if(sail){
            float peak=size*1.08f+3;
            beam(s.p(0,0,2.13f),s.p(0,0,peak),.093f,putty,6);
            beam(s.p(0,0,4.1f),s.p(.1f,-size*.39f,4.11f),.243f,accent);
            for(float sign:{-1.f,1.f})
                beam(s.p(w*.72f*sign,size*.43f*sign,1.29f),s.p(0,0,peak-.96f),.027f,porcelain,4);
            s.box(0,0,peak*.67f,w,.104f,.128f,porcelain);
            s.flag(0,-size*.46f,3.67f,accent);
        } else {
            s.box(0,-.53f,3.14f,w*1.24f,size*.27f,1.05f,porcelain);
            s.box(0,-.53f,4.1f,w*1.15f,size*.23f,.96f,window,.52f);
            s.box(0,-.53f,5.05f,w*1.37f,size*.3f,.25f,accent);
            s.box(0,-.81f,5.3f,.14f,.16f,2.81f,slate);
            s.box(0,-.81f,6.58f,2.27f,.48f,.31f,porcelain);
            if(size>22) {
                official(s,.4f,-size*.404f,1.11f,porcelain,false);
                official(s,-.76f,-size*.413f,1.11f,red,false);
            }
        }
    };
    for(int i=0;i<26;++i) {
        float x=297+i*11.f;
        yacht({x,harbourEdge(x)+29},{-.19,.98},14+g.rand()*13,i%3==1);
    }
    for(int i=0;i<15;++i) {
        float x=133+i*10.f;
        yacht({x,427.+g.rand()*11},{.12,1},15+g.rand()*11,i%2==1);
    }
    for(int i=0;i<21;++i) {
        float x=582+i*14.f;
        yacht({x,harbourEdge(x)+30},{-.3,1},19+g.rand()*14,i%4==0);
    }
    for(int i=0;i<17;++i)yacht({302.+14*i,395},{0,-1},17+g.rand()*14,i%4!=0);
    for(int j:{0,1}){
        Site pier(g,{376.,419.+57*j},{0,1});
        pier.base=level;
        pier.box(0,0,-1,411,5.28f,1.66f,putty);
        for(int i=0;i<25;i++) pier.box(i*16.8f-201,0,.58f,.35f,.34f,1.4f,slate);
    }
    for(int j=0;j<22;++j)yacht({198.+16.4*j,503},{0,1},18+g.rand()*17,j%3==0);
    auto pool=Site(g,{201,335},{0,1});
    pool.base=.28f;
    pool.box(0,0,-4,81,61,4.48f,porcelain);
    pool.box(0,0,.48f,50,25,.08f,0x3f9eaf,.42f);
    for(int l=-4;l<=4;++l)pool.box(0,l*2.5f,.563f,50,.124f,.08f,cream);
    pool.box(0,23,.431f,65,7,3.74f,honey);
    pool.box(0,23,4.17f,67,8,.46f,porcelain);
    pool.box(-31,0,.39f,2,3,8,porcelain);
    for(int i=1;i<=3;i++)pool.box(-28.5f,0,i*2.81f,7,3.1f,.16f,porcelain);
    // The lower quay is separated from the ramp to Casino by rock
    // retaining walls. Set the base independently at each end.
    for(int k=360;k<694;k+=3){
        auto a=at(k,8.1),b=at(k+3,8.1),q=at(k,9.3),u=at(k+3,9.3);
        float x=g.alt(at(k)),y=g.alt(at(k+3));
        g.quad(v3(q,-1.5f),v3(u,-1.5f),v3(u,y+.37f),v3(q,x+.37f),k%11?0xa3947d:0x958a77);
        g.quad(v3(a,x+.41f),v3(b,y+.41f),v3(u,y+.41f),v3(q,x+.41f),honey);
        if(k%12==0)beam(v3(q,-.21f),v3(q,x+.41f),.37f,putty,6);
    }
    // Protective city blocks, with a second row climbing out of the
    // valley. Keep the harbour side open along the entire waterfront.
    auto apartments=[&](int first,int last,int side,float start,float d,int lo,int range,int style,int space){
        for(int k=first;k<last;k+=space) {
            auto s=inward(k,side*(start+g.rand()*3.6f));
            float w=space-1.64f-g.rand()*2.9f;
            if(!clear(s,w,d,1.68f))continue;
            s.base=std::min(g.alt(s.xy(w*.46f,d*.44f)),g.alt(s.xy(-w*.46f,d*.44f)));
            tower(s,w,d,lo+int(g.rng()%range),stone[g.rng()%8],style);
        }
    };
    apartments(-184,257,-1,21,16,5,6,3,23);
    apartments(-231,289,-1,54,22,7,11,2,32);
    apartments(376,710,-1,21,19,5,5,5,24);
    apartments(387,715,-1,58,28,8,8,2,35);
    apartments(722,832,-1,63,21,5,4,5,24);
    apartments(1008,1188,-1,33,22,5,6,3,29);
    apartments(1025,1210,-1,91,26,9,9,2,35);
    apartments(1216,1334,-1,68,21,9,7,2,28);
    apartments(1466,1544,-1,29,14,4,5,0,25);
    apartments(3058,3156,-1,25,16,4,3,5,23);
    apartments(3010,3150,-1,76,21,5,4,0,31);
    hillside(446,-202,552,198,93,0x6c7352,0x959375);
    hillside(1174,-288,493,238,133,0x706d4b,0x898865);
    for(int i=0;i<24;i++){
        float x=-67+g.rand()*1152;
        auto s=Site(g,{x,-95.-g.rand()*113},{.1,1});
        const float terrace=g.rand()*37.f;
        s.box(0,0,-4,44,36,terrace+4,0x927b60);
        s.base+=terrace;
        tower(s,26+g.rand()*15,27,7+int(g.rng()%9),stone[i%8],i%2?0:2);
    }
    // Sainte Dévote. The little church and the viaduct occupy the
    // hollow at the end of the grid. The sea is already on the right
    // as the driver accelerates up Beau Rivage.
    auto chapel=inward(298,-24);
    chapel.box(0,0,-2,11.4f,19.7f,10,0xdcc198);
    for(int sign:{-1,1}){
        g.quad(chapel.p(sign*6.1f,-10,8),chapel.p(sign*6.1f,10,8),
               chapel.p(0,10,11.07f),chapel.p(0,-10,11.07f),0xb15d3a);
    }
    chapel.box(0,10,0,2.6f,.19f,4.22f,0x785236);
    chapel.box(0,10,5.14f,1.54f,.22f,1.58f,window);
    chapel.box(-4,-2,6,4.2f,4.2f,9.4f,honey);
    chapel.box(-4,-2,15.4f,4.83f,4.85f,.53f,porcelain);
    chapel.box(-4,-2,15.88f,.15f,.17f,2.81f,slate);
    chapel.box(-4,-2,17.84f,1.58f,.13f,.18f,slate);
    reserve(chapel.at,14);
    tribune(198,18,3,9);
    tribune(325,-19,2,7);
    banners(75,-1,6,"MONACO",burgundy);
    bridge(142,"MONTE CARLO",burgundy,5.21f);
    banners(213,-1,5,"MARTINI",midnight);
    piles(288,-1,13,red);
    banners(367,1,6,"MONACO",burgundy);
    banners(540,-1,5,"CANON",red);
    trees(548,802,-1,12,18,13);
    trees(631,851,1,12,29,12);
    // Casino Square. Projecting sides, coupled columns, copper caps,
    // ornate front, clock and a recessed upper gallery.
    auto casino=inward(973,34);
    auto dome=[&](Site s,float x,float y,float z,float r,Paint paint){
        auto point=[&](int a,int h){float t=tau*h/24;
            return s.p(x+r*std::cos(a*tau/16)*std::cos(t),y+r*std::sin(a*tau/16)*std::cos(t),z+1.43f*r*std::sin(t));};
        for(int i=0;i<16;i++)for(int j=0;j<6;j++)
            g.quad(point(i,j),point(i+1,j),point(i+1,j+1),point(i,j+1),paint,.25f);
        s.box(x,y,z+r*1.38f,.24f,.24f,2.6f,ochre);
    };
    casino.box(0,0,-6,59,28,20.31f,honey);
    casino.box(0,0,14.21f,60.31f,29.5f,1.1f,porcelain);
    casino.box(0,0,15.27f,53,22,3.91f,shutter);
    for(int i=-8;i<=8;i++) {
        float x=i*3.36f;
        for(int j=0;j<2;++j){
            casino.box(x,14.29f,1.08f+6.41f*j,2.41f,.66f,4.77f,window,.39f);
            casino.box(x,14.75f,5.8f+6.41f*j,2.91f,.39f,.43f,porcelain);
        }
        beam(casino.p(x-1.56f,14.74f,-.2f),casino.p(x-1.56f,14.74f,13.66f),.32f,porcelain,7);
    }
    for(float x:{-11.f,11.f}){
        casino.box(x,13.91f,-.44f,7.5f,6.47f,21.86f,honey);
        for(float m:{-2.89f,2.89f})casino.box(x+m,17,-.31f,.68f,.8f,21.72f,porcelain);
        for(float z:{.37f,7.15f,15.09f})casino.box(x,17.18f,z,3.25f,.42f,4.04f,window);
        casino.box(x,13.94f,20.93f,8.36f,7.32f,.74f,porcelain);
        dome(casino,x,13.91f,21.61f,3.66f,0x5f8275);
        casino.flag(x,13.91f,31,burgundy);
    }
    casino.box(0,16.6f,6.23f,16,6.2f,.69f,porcelain);
    panel(casino,"CASINO",0x61412d,13,1.72f,11.87f,15.24f);
    dome(casino,0,-4,16,9.8f,0x648377);
    reserve(casino.at,31);
    towerBlock(889,-31,46,25,6,honey,5);
    towerBlock(1063,31,61,26,6,0xe5c58a,3);
    banners(759,1,4,"MONACO",burgundy);
    trees(949,1039,-1,14,19,12);
    trees(1010,1146,1,14,18,15);
    piles(1191,-1,13,porcelain);
    // Mirabeau, Loews and Portier. The island kerb is kept inside the
    // hairpin and the terraced hotel follows the roof of the tunnel.
    trees(1207,1340,1,12,22,10);
    banners(1296,1,5,"LOEWS",midnight);
    tribune(1321,24,2,7);
    banners(1450,-1,4,"MONACO",red);
    for(int u=1618;u<=1893;u+=31) {
        auto s=inward(u,19);
        s.base=g.alt(at(u))+7.62f;
        // Foundations must remain on the hill side of the bore.
        if(!clear(s,30,19,1))continue;
        tower(s,30.64f,19,6+(u-1618)/65,honey,2);
        s.box(0,12.54f,-.05f,31.23f,9.7f,1.93f,porcelain);
    }
    for(int u=1602;u<1900;u+=5){
        auto a=Site(g,at(u),heading(u)*-1);
        for(float x:{-4.27f,4.27f}){
            a.box(x,0,6.29f,.44f,3.3f,.17f,0xffe1a7,.3f);
            a.box(x,0,6.26f,.21f,2.84f,.044f,0xfff0ce,.54f);
        }
    }
    promenade(1906,2131,-1,0xd9c49b);
    banners(1925,1,8,"MONACO",burgundy);
    towerCrane(2077,23,23,gold);
    banners(2079,1,5,"GOODYEAR",midnight);
    piles(2145,1,12,red);
    banners(2254,1,6,"MARTINI",midnight);
    // Along the quay to Tabac and the temporary seating above the pool.
    promenade(2255,2460,-1,0xab9e93);
    tribune(2404,19,4,10);
    banners(2426,1,4,"MONACO",red);
    tribune(2535,22,6,13);
    tribune(2627,20,3,11);
    tribune(2729,18,3,11);
    tribune(2847,18,3,10);
    banners(2660,1,5,"CANON",red);
    banners(2781,1,4,"MONACO",burgundy);
    piles(2791,1,9,porcelain);
    towerCrane(2885,-25,22,ochre);
    // Rascasse and the last sharp pair. A projecting terrace sits on
    // the inside with striped awnings above the armco.
    auto cafe=inward(3001,22);
    if(clear(cafe,19,11,1.1f)) {
        tower(cafe,18,10,2,peach,2);
        for(int j=0;j<18;j++)cafe.box(j-8.51f,5.79f,3.56f,.99f,2.77f,.31f,j%2?red:porcelain);
        panel(cafe,"LA RASCASSE",burgundy,13,1.01f,4.16f,6.4f);
    }
    banners(2956,-1,4,"MONACO",burgundy);
    piles(3020,-1,12,porcelain);
    tribune(3069,-25,2,7);
    trees(3091,3261,-1,33,46,13);
    banners(3181,-1,9,"MARTINI",midnight);
    for(int k=0;k<n;k+=32) {
        if(k>1570 && k<1930)continue;
        int side=(k/32)%3?-1:1;
        auto s=inward(k,side*(rail(k,side)+1.03f));
        if(!clear(s,.9f,1))continue;
        beam(s.p(0,0,-.2f),s.p(0,0,5.96f),.082f,slate,6);
        beam(s.p(0,0,5.91f),s.p(0,1.44f,6.68f),.063f,slate,5);
        s.box(0,1.59f,6.59f,.38f,1.02f,.16f,0xc4c2b8);
    }
}
} // namespace df::graphics::grounds
