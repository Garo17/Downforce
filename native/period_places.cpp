#include "period_scene.hpp"

#include <algorithm>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint coveralls=0xe26129,vest=0xffde73,black=0x21242a,white=0xf4f1e7;
constexpr Paint alloy=0x8d9493,railgrey=0x4f5759,clay=0x9f614a;
}

void PeriodScene::official(Site s,float x,float y,float z,Paint jacket,bool helmet) {
    auto p=[&](float u,float v,float h){return s.p(x+u,y+v,z+h);};
    Paint trousers=jacket==white || jacket==coveralls?jacket:0x2f424f;
    Paint skin=g.rand()>.14f?0xd6a27f:0x93604a;
    for(int j:{-1,1}){
        float a=.15f*j,b=.08f*j;
        s.box(x+a,y+b+.044f,z,.157f,.305f,.105f,black);
        beam(p(a,b,.087f),p(.1f*j,0,.92f),.111f,trousers,6);
    }
    beam(p(0,0,.84f),p(0,0,1.438f),.239f,jacket,8);
    s.box(x,y+.233f,z+1.192f,.32f,.032f,.048f,white);
    s.box(x+.091f,y+.232f,z+1.267f,.069f,.027f,.114f,0x2f363e);
    beam(p(0,0,1.392f),p(0,0,1.571f),.077f,skin,6);
    beam(p(0,.014f,1.51f),p(0,.014f,1.743f),.122f,skin,7);
    s.box(x,y+.137f,z+1.616f,.222f,.047f,.054f,black);
    if(helmet){
        beam(p(0,0,1.658f),p(0,0,1.792f),.164f,white,8);
        s.box(x,y+.10f,z+1.684f,.32f,.245f,.034f,white);
    } else {
        s.box(x,y-.027f,z+1.68f,.27f,.241f,.106f,railgrey);
        s.box(x,y-.11f,z+1.53f,.26f,.086f,.216f,railgrey);
    }
    for(int j:{-1,1}){
        const auto elbow=p(.304f*j,.034f,1.114f);
        float v=helmet?.231f:.374f;
        auto hand=p(j*.158f,v,helmet?1.022f:1.46f);
        beam(p(.163f*j,0,1.372f),elbow,.096f,jacket,5);
        beam(elbow,hand,.076f,jacket,5);
        beam(hand,hand+Vec{.029f,0,.117f},.077f,skin,5);
    }
}

void PeriodScene::marshalling(int k,int side,bool camera) {
    const float r=rail(k,side);
    auto s=inward(k,(r+(camera?5.55f:2.78f))*side);
    const bool tight=round==3 || round==5;
    if (!clear(s,5,3))return;
    for(const auto& [p,radius]:g.reserved)
        if (radius>4 && (p-s.at).length()<radius+2) return;
    if (camera) {
        const float z=tight?3.4f:4.68f;
        for(int j:{-1,1}){
            for(int i:{-1,1}){
                s.box(i*1.59f,j*1.05f,-2,.128f,.12f,z+3.09f,alloy);
                beam(s.p(i*1.59f,j*1.05f,0),s.p(-i*1.59f,j*1.05f,z-.1f),.047f,railgrey);
                beam(s.p(i*1.59f,j*1.05f,0),s.p(i*1.59f,-j*1.05f,z-.1f),.044f,railgrey);
            }
            s.box(0,j*1.05f,z+1.05f,3.41f,.091f,.088f,alloy);
            s.box(j*1.59f,0,z+1.05f,.083f,2.15f,.089f,alloy);
        }
        s.box(0,0,z-.153f,3.48f,2.31f,.16f,clay);
        panel(s,"TV",0x315980,3.36f,.77f,z-.67f,1.15f);
        official(s,-.53f,-.31f,z,vest,false);
        for(float x:{-1.03f,-.03f,-.53f})
            beam(s.p(x,x==-.53f?.86f:.27f,z),s.p(-.53f,.4f,z+1.27f),.044f,black);
        s.box(-.53f,.34f,z+1.26f,.45f,.84f,.45f,railgrey);
        beam(s.p(-.53f,.73f,z+1.51f),s.p(-.53f,1.34f,z+1.51f),.18f,black,9);
        s.box(-.53f,1.34f,z+1.37f,.31f,.094f,.28f,0x244255,.57f);
        s.box(-.28f,.28f,z+1.53f,.038f,.22f,.09f,red);
        if(!tight) official(s,.75f,-.28f,z,0x227399,false);
    } else {
        float z=g.rand()>.58f?.63f:.29f;
        s.box(0,0,-.9f,3.79f,1.73f,z+.9f,0x949188);
        s.box(0,.79f,z,3.54f,.11f,.68f,cream);
        panel(s,std::to_string(std::max(1,k/100)),trim,1.45f,.63f,z+.06f,.89f);
        for(float x:{-1.75f,1.75f}) {
            s.box(x,0,z,.081f,.095f,2.54f,railgrey);
            s.box(x,.61f,z,.077f,.086f,.83f,railgrey);
        }
        if(tight || k%3) {
            s.box(0,0,z+2.29f,3.81f,1.84f,.124f,cream);
            s.box(0,.9f,z+2.17f,3.79f,.07f,.24f,trim);
        }
        official(s,-.49f,.16f,z,coveralls);
        official(s,.41f,-.17f,z,round==15 || round==6?white:coveralls);
        for(int j=0;j<3;++j){
            float x=1.11f+j*.22f;
            s.box(x,0,z,.048f,.042f,1.97f,clay);
            s.box(x,.02f,z+1.22f,.146f,.089f,.71f,j==0?gold:j==1?0x266aba:0x52ad4c);
        }
        beam(s.p(-1.1f,.627f,z),s.p(-1.1f,.627f,z+.85f),.149f,red,7);
        s.box(-1.1f,.627f,z+.84f,.24f,.13f,.161f,black);
    }
    reserve(s.at,2.66);
}

void PeriodScene::startLights() {
    if(!c.period)return;
    const int side=c.period->side;
    int k=29;
    while(k<81 && g.cell(at(k,side*(rail(k,side)+.72f)))==1)k+=3;
    Site s(g,at(k),heading(k)*-1);
    float r=(rail(k,side)+.72f)*side;
    if(g.cell(s.xy(r))==1)return;
    for(float u:{-.48f,.48f}) {
        s.box(r,u,-.6f,.267f,.29f,7.41f,railgrey);
        s.box(r*.51f,u,6.28f,std::abs(r)+.3f,.231f,.237f,steel);
        beam(s.p(r,u,4.37f),s.p(r*.42f,u,6.3f),.107f,steel);
    }
    // Race-weekend fascia, with the four red and green pairs below.
    if(round!=3 && round!=5){
        s.box(r*.49f,0,6.62f,std::abs(r)+.66f,.63f,.22f,railgrey);
        panel(s,g.venue.banner,trim,std::min(12.8f,std::abs(r)*1.53f),1.66f,6.55f,.63f);
        for(float x:{-5.f,0.f,5.f})
            s.box(x,0,6.42f,.13f,1.15f,1.81f,steel);
        s.box(0,0,8.21f,12.88f,1.26f,.15f,steel);
    }
    s.box(0,0,4.93f,3.37f,.98f,1.53f,black);
    for(float x:{-1.18f,-.43f,.43f,1.18f}) {
        s.box(x,.74f,6.13f,.685f,.67f,.078f,black);
        s.box(x,.74f,5.58f,.685f,.67f,.078f,black);
        for(float z:{5.29f,5.87f}){
            beam(s.p(x,.49f,z),s.p(x,.57f,z),.236f,railgrey,10);
            const auto a=s.p(x,.588f,z);
            for(int j=0;j<12;j++){
                auto rim=[&](int k){return a+Vec{float(-s.face.right().x)*.192f*std::cos(k*tau/12),
                                                 float(-s.face.right().y)*.192f*std::cos(k*tau/12),.192f*std::sin(k*tau/12)};};
                g.quad(rim(j),rim(j+1),a,a,z>5.5f?0x792527:0x254532,.29f);
            }
        }
    }
}

void PeriodScene::mast(Site s,float h,bool lamps) {
    if(g.cell(s.at)==1)return;
    beam(s.p(0,0,-.49f),s.p(0,0,h),.119f,railgrey,7);
    if(lamps){
        s.box(0,.04f,h-1.84f,4.26f,.51f,1.89f,railgrey);
        for(int i=-2;i<=2;i++) for(int j=0;j<2;j++) {
            s.box(i*.805f,.34f,h-j*.85f-.89f,.72f,.17f,.685f,0xbfc7ca,.31f);
            s.box(i*.805f,.45f,h-j*.85f-.71f,.59f,.06f,.46f,0xf1e9cd);
        }
    } else {
        for(int j:{-1,1}){
            beam(s.p(j*1.1f,0,-1),s.p(j*.23f,0,h-2),.097f,alloy);
            for(float z=1;z<h-4;z+=1.22f)
                beam(s.p(j*(1.12f-z*.89f/h),0,z),s.p(0,0,z+1.14f),.038f,steel,4);
        }
        s.box(0,0,h-2.1f,1.48f,1.56f,.161f,white);
        s.box(0,0,h-.29f,.25f,.25f,.416f,red);
    }
    reserve(s.at,1.6);
}

void PeriodScene::towerCrane(int k,float offset,float high,Paint paint) {
    auto s=inward(k,offset);
    if (!clear(s,6,9)) return;
    van(s,paint,true);
    s.box(0,-1.1f,2.67f,3.65f,3.2f,1.88f,paint);
    for(float x:{-1.f,1.f}) {
        s.box(x*1.76f,-1.18f,.02f,.38f,.5f,2.76f,black);
        s.box(x*1.76f,-1.18f,0,1.09f,1.2f,.19f,railgrey);
        for(float y:{-.65f,.65f})
            beam(s.p(x*.69f,-1.1f+y,3.56f),s.p(7+x*.46f,2+y*.58f,high),.133f,paint);
        for(int j=0;j<13;j++) {
            float t=j/13.f,a=(j+1)/13.f;
            auto r=[&](float u,float n){return s.p(7*u+x*(.69f-.23f*u),-1.1f+3.1f*u+n*(.65f-.27f*u),3.56f+(high-3.56f)*u);};
            beam(r(t,1),r(a,-1),.069f,paint,4);
            beam(r(t,-1),r(a,1),.059f,paint,4);
        }
    }
    s.box(7,2,high-1,1.25f,1.27f,1.38f,paint);
    beam(s.p(7,2,high),s.p(7,2,high-6),.024f,railgrey);
    s.box(7,2,high-6.5f,.65f,.49f,.61f,black);
    reserve(s.at,6);
}

void PeriodScene::shed(Site s,float w,float d,float h,Paint paint,Paint edging){
    if(!clear(s,w,d,2)) return;
    const float b=.5f*d,a=.5f*w;
    s.box(0,0,-3,w,d,h+3,paint);
    for(float j:{-1.f,1.f}) {
        g.quad(s.p(-j*(a+.41f),0,h+1.75f),s.p(j*(a+.41f),0,h+1.75f),
               s.p(j*(a+.41f),j*(b+.59f),h),s.p(-j*(a+.41f),j*(b+.59f),h),0xbabcb4,.12f);
        g.quad(s.p(j*a,-j*b,h),s.p(j*a,j*b,h),s.p(j*a,0,h+1.75f),s.p(j*a,0,h+1.75f),edging);
        s.box(0,b*j,h-.33f,w+.85f,.34f,.43f,edging);
        s.box(j*a,0,h-1.47f,.25f,d-.31f,.96f,0x465e6c,.32f);
    }
    int doors=std::max(1,int(w/7.1f));
    float bay=(w-.8f)/doors;
    for(int i=0;i<doors;++i) {
        float x=(i+.5f-doors*.5f)*bay;
        s.box(x,b,-.17f,bay-.57f,.17f,h-.49f,0x848d8b,.17f);
        s.box(x,b+.12f,h*.52f,bay-1,.15f,.71f,0x37494e,.26f);
        s.box(x,b+.14f,0,.091f,.13f,h-.6f,railgrey);
        s.box(x-bay*.5f,b+.16f,-1,.27f,.31f,h+.78f,cream);
    }
    reserve(s.at,std::hypot(a,b));
}

void PeriodScene::piles(int k,int side,int count,Paint paint){
    for(int i=0;i<count;++i){
        auto u=k+i;
        auto r=rail(u,side);
        Site s=inward(u,(r-.71f)*side);
        if (r<edge(u)+2 || g.cell(s.at)==1)continue;
        for(int j=0;j<5;++j){
            float z=j*.25f;
            auto colour=i%8>=4?paint:black;
            beam(s.p(0,0,z),s.p(0,0,z+.233f),.467f,colour,8);
            if(j==4) {
                auto q=[&](int t,float radius) {return s.p(radius*std::cos(t*tau/8),radius*std::sin(t*tau/8),z+.236f);};
                for (int l=0;l<8;++l)g.quad(q(l,.46f),q(l+1,.46f),q(l+1,.21f),q(l,.21f),colour);
            }
        }
        s.box(0,.469f,.39f,1.07f,.041f,.48f,(i%8>=4)?paint:0x252629);
    }
}

void PeriodScene::camp(int k,float offset,int count,Paint paint){
    auto base=inward(k,offset);
    for(int j=0;j<count;++j) {
        auto p=base.xy((j-.5f*(count-1))*7.72f,g.rand()*4-2);
        auto s=Site(g,p,base.face+base.face.right()*(g.rand()*.44-.22));
        if(!clear(s,7.2f,7))continue;
        Paint canvas=j%3==1?paint:j%3==2?0xb9c3b0:cream;
        for(float sign:{-1.f,1.f}) {
            g.quad(s.p(-sign*3.41f,0,3.86f),s.p(sign*3.41f,0,3.86f),
                   s.p(sign*3.41f,sign*3.21f,2.33f),s.p(-sign*3.41f,sign*3.21f,2.33f),canvas);
            s.box(sign*3.26f,0,-.37f,.12f,6.2f,2.75f,canvas);
            s.box(sign*3.31f,3.17f,-.27f,.109f,.119f,2.6f,railgrey);
        }
        s.box(0,-3.13f,-.24f,6.65f,.13f,2.58f,canvas);
        s.box(0,3.17f,2.08f,6.73f,.11f,.25f,canvas);
        s.box(0,.17f,-.17f,4.33f,.94f,1.13f,white);
        if(j%3==0) s.flag(3.12f,2.96f,5.47f,paint);
        reserve(s.at,4.53f);
    }
}

void PeriodScene::promenade(int first,int last,int side,Paint base) {
    for (int k=first;k<last;k+=2) {
        auto a=inward(k,side*(rail(k,side)+.72f)),b=inward(k+2,side*(rail(k+2,side)+.72f));
        if (g.cell(a.at)==1 || (b.at-a.at).length()>4)continue;
        g.quad(a.p(0,0,-.54f),b.p(0,0,-.54f),b.p(0,0,.94f),a.p(0,0,.94f),base);
        g.quad(a.p(0,0,.94f),b.p(0,0,.94f),b.p(0,-.65f,.94f),a.p(0,-.65f,.94f),steel);
        a.box(0,-.13f,.91f,.089f,.089f,.82f,alloy);
        beam(a.p(0,-.13f,1.69f),b.p(0,-.13f,1.69f),.07f,alloy);
    }
}

void PeriodScene::pond(int first,int last,int side,float apron,float width,Paint water){
    // Narrow strips laid inside the towpath. Skip any crossing and stop
    // the band where a tight bend would turn the far bank inside out.
    for(int k=first;k<last;k+=4) {
        for(float j=0;j<width;j+=4){
            auto a=at(k,side*(apron+j)),b=at(k+4,side*(apron+j));
            auto p=at(k+4,side*(apron+j+4)),q=at(k,side*(apron+j+4));
            if((p-q).length()>14 || (p-q).x*heading(k).x+(p-q).y*heading(k).y<.66)continue;
            if(g.cell(a)>0 || g.cell(b)>0 || g.cell(p)>0 || g.cell(q)>0)continue;
            g.quad(g.road(a,.08f),g.road(b,.08f),g.road(p,.08f),g.road(q,.08f),water,.61f,.93f+g.rand()*.08f);
        }
    }
}

void PeriodScene::locations(){
    switch(round){
        case 1: brazil();break;
        case 2: imola();break;
        case 3: monaco();break;
        case 4: mexico();break;
        case 5: phoenix();break;
        case 6: canada();break;
        case 7: france();break;
        case 8: silverstone();break;
        case 9: hockenheim();break;
        case 10: hungary();break;
        case 11: spa();break;
        case 12: monza();break;
        case 13: estoril();break;
        case 14: jerez();break;
        case 15: japan();break;
    }
    startLights();
    // Race observers have sight of the end of a braking zone. Place the
    // TV rostrum at the outside of the exit, looking back towards them.
    if(c.period) {
        int j=0;
        for(int k:c.period->turnIn){
            const int side=c.period->bends[wrap(k+12)]<0?1:-1;
            if (round==3 && k>1570 && k<1910)continue;
            marshalling(k+8,side);
            if (j++%2==0) marshalling(k+64,side,true);
        }
    }
}
} // namespace df::graphics::grounds
