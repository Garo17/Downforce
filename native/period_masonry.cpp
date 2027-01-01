#include "period_scene.hpp"

#include <algorithm>
#include <cmath>

namespace df::graphics::grounds {
namespace {
constexpr Paint glass=0x3d5964, iron=0x495456, concrete=0xaaa698, white=0xf3f0e8, black=0x272729;
constexpr Paint carColours[]={white,0xd1d5d1,0x2962a4,0x566251,0x9d3b32,0x58534e,0xb3946a,0x3c6792};
constexpr Paint shirts[]={white,0x215693,0xebce81,0xc13829,0x1c4845,0xa59585,white,0x548593,0x444858,
    0xa45745,0x617a55,0xebd8b9,0x5b729d,0xa62736,0x2b3692,0x2d6165};
constexpr Paint hats[]={white,0x363334,0xc89952,0xc03325,0x252a2d,0x594132,0x354f86};
constexpr Paint skins[]={0xd7a07d,0x9a6444,0xe6bd94,0xcc9063,0xe8b68a};
}

void PeriodScene::crowd(Site& s,int rows,int seats,float rise,float pitch,bool roof,Paint colour) {
    const float w=.72f*seats,top=.92f+rows*rise,d=rows*pitch;
    const float front=d*.5f,back=-front;
    for (int row=0;row<rows;++row) {
        const float z=.85f+row*rise,y=front-(.5f+row)*pitch;
        s.box(0,y,z-.19f,w,pitch+.03f,.19f,concrete);
        s.box(0,y-.14f,z,w,.36f,.22f,row%4?0x7e8991:colour);
        s.box(0,y+pitch*.46f,z-.18f,w,.07f,.17f,0xb6b0a1);
        for (int j=0;j<seats;++j) {
            const float x=(j-(seats-1)*.5f)*.72f;
            if (j==1 || j==seats-2) {
                s.box(x,y+.14f,z-.04f,.69f,.56f,.12f,0xafa690);
                s.box(x,y+.34f,z-.14f,.69f,.18f,.14f,cream);
                continue;
            }
            if (g.rand()<(round==5?.29f:.09f)) continue;
            const auto coat=g.rand()<.12f?colour:shirts[g.rng()%std::size(shirts)];
            const auto cap=hats[g.rng()%std::size(hats)],skin=skins[g.rng()%std::size(skins)];
            const auto trousers=g.rand()<.6f?0x344150:0x5d5751;
            const float neck=z+.76f+g.rand()*.19f;
            auto face=[&](float a,float b,float bottom,float high,float depth,Paint hue) {
                g.quad(s.p(x+a,y+depth,bottom),s.p(x+a,y+depth,high),s.p(x+b,y+depth,high),s.p(x+b,y+depth,bottom),hue);
            };
            face(-.19f,.19f,z+.24f,neck,.05f,coat);
            face(-.12f,.12f,neck,neck+.23f,.11f,skin);
            face(-.139f,.139f,neck+.18f,neck+.28f,.125f,cap);
            g.quad(s.p(x-.2f,y-.21f,neck),s.p(x+.2f,y-.21f,neck),s.p(x+.2f,y+.06f,neck),s.p(x-.2f,y+.06f,neck),coat);
            g.quad(s.p(x-.12f,y-.13f,neck+.28f),s.p(x+.12f,y-.13f,neck+.28f),
                   s.p(x+.12f,y+.15f,neck+.28f),s.p(x-.12f,y+.15f,neck+.28f),cap);
            for(int sign:{-1,1}) {
                const float arm=sign*.215f,leg=sign*.108f;
                const float high=(g.rand()>.93f)?neck+.37f:neck-.11f;
                face(arm-.055f,arm+.055f,z+.37f,high,.10f,coat);
                face(arm-.047f,arm+.047f,high,high+.102f,.11f,skin);
                face(leg-.085f,leg+.085f,z-.055f,z+.30f,.285f,trousers);
                g.quad(s.p(x+leg-.09f,y,z+.32f),s.p(x+leg+.09f,y,z+.32f),
                       s.p(x+leg+.09f,y+.29f,z+.30f),s.p(x+leg-.09f,y+.29f,z+.30f),trousers);
            }
            if (!roof && row>0 && j%9==3 && row%4==1 && g.rand()<.27f) {
                s.box(x+.12f,y,neck-.28f,.04f,.04f,.93f,steel);
                auto rim=[&](int m){return s.p(x+.12f+.65f*std::cos(m*tau/10),y+.65f*std::sin(m*tau/10),neck+.55f);};
                const auto tip=s.p(x+.12f,y,neck+.81f);
                for(int m=0;m<10;++m) g.quad(rim(m),rim(m+1),tip,tip,m%2?colour:cream);
            }
        }
    }
    for (int i=0;i<=4;i++) {
        const float x=(i-2)*w*.247f;
        s.box(x,back,-2.6f,.12f,.13f,top+3.73f,iron,.12f);
        s.box(x,front,-1.4f,.09f,.10f,3.12f,steel,.18f);
        beam(s.p(x,front,.47f),s.p(x,back,top-.44f),.119f,iron,4);
        beam(s.p(x,0,-.88f),s.p(x,back,top-.66f),.068f,steel,4);
    }
    for (float x:{-w*.5f+.32f,w*.5f-.32f}) {
        beam(s.p(x,front,1.79f),s.p(x,back,top+.98f),.039f,white,4);
        for(float j=0;j<rows;j+=2) s.box(x,front-(j+.42f)*pitch,.72f+rise*j,.063f,.063f,1.25f,steel);
    }
    for (float h:{.94f,1.35f,1.73f}) s.box(0,front,h,w,.042f,.047f,white);
    for (float h:{top+.5f,top+1.f}) s.box(0,back,h,w,.065f,.064f,steel);
    if (roof) {
        const float high=top+3.1f;
        for (float x:{-w*.49f,0.f,w*.49f}) {
            s.box(x,back,top,.19f,.20f,3.17f,iron);
            beam(s.p(x,back,top+1.5f),s.p(x,front*.67f,high+.48f),.12f,steel,4);
            beam(s.p(x,back,high-.1f),s.p(x,front+.2f,high+.54f),.11f,white,4);
        }
        g.quad(s.p(-w*.5f,back-.8f,high),s.p(w*.5f,back-.8f,high),
               s.p(w*.5f,front+.45f,high+.8f),s.p(-w*.5f,front+.45f,high+.8f),0xebe7d9,.10f);
        s.box(0,front+.41f,high+.19f,w,.14f,.63f,colour);
        s.box(0,front+.45f,high+.72f,w,.16f,.12f,white);
    }
}

void PeriodScene::tribune(int station,float offset,int blocks,int rows,bool roof,Paint colour) {
    if (!colour) colour=trim;
    const auto axis=heading(station),normal=axis.right();
    const auto center=at(station,offset);
    for (int i=0;i<blocks;++i) {
        auto origin=center+axis*((i-.5*(blocks-1))*17.42);
        Site s(g,origin,normal*(offset>0?-1:1));
        if (!clear(s,17.28f,rows*.83f,2.4f)) continue;
        bool overlap=false;
        for (auto& [p,r]:g.reserved)
            if (r>=5 && (p-origin).length()<r+6) {overlap=true;break;}
        if (overlap) continue;
        s.base=std::min(g.alt(s.xy(-6,2)),g.alt(s.xy(6,2)))+.27f;
        crowd(s,rows,24,.48f,.83f,roof,colour);
        if (i%2==0) s.flag(6,-rows*.42f,rows*.48f+(roof?7.f:4.3f),colour);
        reserve(s.at,9.2);
    }
}

void PeriodScene::van(Site s,Paint colour,bool bus) {
    const float w=bus?2.54f:1.84f,d=bus?9.8f:4.35f;
    const float roof=bus?3.25f:1.49f;
    s.box(0,0,.26f,w,d,.64f,colour,.4f);
    s.box(0,.15f,.9f,w-.12f,d-(bus?.42f:1.69f),roof-.93f,glass,.48f);
    s.box(0,.15f,roof-.05f,w-.08f,d-(bus?.39f:1.58f),.11f,bus?white:colour,.28f);
    s.box(0,-d*.5f,.43f,w-.07f,.11f,.11f,black);
    for (int j:{-1,1}) {
        const float x=j*w*.49f;
        s.box(x*.74f,d*.50f,.62f,.39f,.055f,.16f,0xfbf2c6);
        s.box(x*.72f,-d*.5f,.67f,.38f,.056f,.18f,red);
        for (float a:{-.31f,.31f}) {
            s.box(x,d*a,.07f,.13f,bus?.89f:.66f,bus?.77f:.55f,black);
            s.box(x*1.04f,d*a,.24f,.107f,.33f,.25f,steel,.25f);
        }
        if(bus) {
            s.box(x,-.97f,.9f,.13f,7.92f,2.19f,colour);
            s.box(x*1.01f,0,1.38f,.12f,9.4f,.31f,white);
            s.box(x,3.27f,.87f,.11f,2.82f,.79f,colour);
        }
    }
}
void PeriodScene::paddock(Site s,int bays) {
    for(int i=0;i<bays;++i){
        auto p=s.xy(float(i)*4.18f,0);
        Site truck(g,p,s.face);
        if (!clear(truck,3.25f,11,1.5f)) continue;
        van(truck,(i%3==0?trim:carColours[g.rng()%8]),true);
        reserve(p,4.6);
    }
}

void PeriodScene::pitBuildings() {
    const auto& lane=*c.period;
    const int side=lane.side;
    const float width=float(lane.width*.5);
    const bool narrow=round==3 || round==5;
    const bool portable=narrow || round==6;
    const bool glazed=round==1 || round==2 || round==4 || round==7 || round==8 || round==9;
    const float depth=narrow?6.f:11.f;
    const float sill=width+(narrow?4.35f:5.18f);
    const int count=narrow?4:round==7?6:7;
    const auto colour=round==2 || round==12?0xb7392d:trim;
    for (int j=-count;j<=count;++j) {
        const auto s=lane.centreBox+12*j;
        auto axis=lane.axis(s);
        Site garage(g,lane.point(s,side*(sill+depth*.5f)),axis.right()*-side);
        if (!clear(garage,11.92f,depth,.71f)) continue;
        const float floor=g.alt(garage.xy(0,depth*.5f));
        garage.base=floor;
        reserve(garage.at,8.5);
        const float y=depth*.5f;
        const auto fascia=std::abs(j)<=4?std::array<Paint,3>{0x224785,0xb43223,0x287261}[(j+4)/3]:colour;
        const float high=portable?3.53f:4.21f;
        garage.box(0,0,-2.15f,11.99f,depth,2.21f,concrete);
        garage.box(0,.01f-y,0,11.93f,.27f,high,portable?0xa09e90:0x646764);
        garage.box(0,y-3.8f,0,11.90f,.38f,high,0x343b3c);
        for (float x:{-5.88f,0.f,5.88f}) garage.box(x,0,0,.28f,depth,high,portable?steel:0xd1c9b4);
        garage.box(0,.19f,high-.32f,12.04f,depth+.78f,.36f,0xbfbeb7);
        for (int m:{-1,1}) {
            const float x=m*2.96f;
            garage.box(x,y-1.9f,.55f,2.62f,.64f,.55f,fascia);
            for (int l=0;l<3;++l) garage.box(x,y-1.56f,.62f+.14f*l,2.52f,.04f,.026f,steel);
            garage.box(x,y-1.65f,1.14f,.70f,.48f,.47f,0x191f22);
            garage.box(x,y-1.39f,1.23f,.54f,.05f,.31f,0x557372,.37f);
            for(int l=-2;l<=2;++l) garage.box(x+l*.43f,y-3.2f,1.5f,.26f,.17f,.41f,l%2?red:cream);
            const auto shutter=std::abs(j)>4 && (m+j)%2 ? high-1.36f:.34f;
            garage.box(x,y-.22f,high-.53f-shutter,5.61f,.17f,shutter,0xb1b3b0);
            for(float z=.21f;z<shutter;z+=.22f)
                garage.box(x,y-.113f,high-.52f-z,5.58f,.04f,.027f,0x737976);
            garage.box(x,y-.87f,high-.41f,3.82f,.2f,.071f,0xffefc3);
            garage.box(x,y+.1f,high-1.01f,5.94f,.17f,.72f,fascia);
            Site label(g,garage.xy(x,y+.22f),garage.face);
            label.base=floor;
            panel(label,std::to_string(2*(count-j)+(m>0?1:2)),fascia,.98f,.65f,high-.97f,.07f);
        }
        garage.box(0,y+.28f,high-.27f,12,.18f,.27f,fascia);
        if (round==12) {
            // The first-floor press room was completed the following summer.
            // Let the exposed uprights, cantilever beams and open balustrade
            // show against the trees, with a partial canopy over the boxes.
            for(float x:{-5.86f,0.f,5.86f}) {
                garage.box(x,.3f-y,high,.18f,.22f,3.36f,iron);
                garage.box(x,y-.82f,high,.18f,.22f,3.36f,iron);
                garage.box(x,.58f,high+3.18f,.18f,depth+1.66f,.18f,iron);
                beam(garage.p(x,y-.82f,high+2.02f),garage.p(x,y+1.1f,high+3.19f),.076f,concrete,4);
            }
            garage.box(0,y-.81f,high,12,.14f,1.04f,0xd5d4c6);
            garage.box(0,y+.52f,high+3.36f,12,1.94f,.18f,white);
            garage.box(0,y+1.47f,high+3.31f,12,.17f,.25f,colour);
        } else if (glazed) {
            garage.box(0,-.42f,high,11.98f,depth-1.56f,2.66f,glass,.35f);
            garage.box(0,-.42f,high,12,depth-1.37f,.77f,0xd8d5c8);
            for(float x=-5.84f;x<=6;x+=1.47f) garage.box(x,y-1.16f,high,.086f,.11f,2.73f,cream);
            garage.box(0,-.33f,high+2.66f,12.04f,depth+.10f,.33f,white);
            garage.box(0,y-.24f,high+2.53f,12.05f,.15f,.38f,colour);
            if (j%3==0) garage.box(.31f,-1.45f,high+3.02f,4.51f,2.8f,.69f,steel,.14f);
        } else {
            for(float x=-5.9f;x<=6;x+=2.38f)
                garage.box(x,y+.24f,high,.063f,.067f,1.02f,steel);
            garage.box(0,y+.24f,high+.97f,12,.068f,.065f,white);
            for (int l=0;l<10;++l) {
                const float x=float(l)-4.52f;
                garage.box(x,y-.2f,high,.41f,.33f,1.27f,shirts[g.rng()%16]);
                garage.box(x,y-.17f,high+1.27f,.225f,.23f,.26f,skins[g.rng()%5]);
            }
        }
        if (j%2==0) garage.flag(-5,y-.64f,high+(glazed?6.25f:4.21f),colour);
        if (j%3==0 && std::abs(j)<=3) {
            auto mark=[&](float x0,float y0,float x1,float y1) {
                auto p=[&](float x,float l){return lane.point(s+x,l*side);};
                g.ground(p(x0,y0),p(x0,y1),p(x1,y1),p(x1,y0),0xf4dd84,.026f);
            };
            mark(-2.83f,width-.34f,2.7f,width-.23f);
            mark(-2.83f,width-3.01f,2.7f,width-2.88f);
            mark(2.65f,width-3.01f,2.81f,width-.23f);
            mark(-1.64f,width-2.85f,-1.49f,width-.28f);
        }
    }
    const double stall=lane.centreBox;
    if (!narrow) {
        const double u=stall+101;
        Site control(g,lane.point(u,side*(sill+4.21)),lane.axis(u).right()*-side);
        if (round!=2 && round!=12 && round!=13 && clear(control,14,9)) {
            control.box(0,0,-1.9f,11,8,7.6f,0xdad6c3);
            for (int j=0;j<2;++j) {
                control.box(0,0,5.7f+j*2.6f,13.5f,9.45f,2.56f,glass,.5f);
                for (float x=-6.7f;x<=6.8f;x+=1.34f)
                    control.box(x,4.75f,5.7f+j*2.6f,.12f,.09f,2.54f,white);
                control.box(0,0,7.85f+j*2.6f,14,9.9f,.52f,white);
            }
            control.box(0,0,10.95f,14.37f,10,.21f,trim);
            panel(control,g.venue.banner,trim,10.97f,1.28f,4.32f,4.16f);
            for(int j=-2;j<=2;++j) control.box(j*1.1f,1.4f,11.12f,.067f,.072f,j==0?9.2f:3.77f,steel);
            reserve(control.at,9);
        }
        paddock(Site(g,lane.point(stall+side*65,side*(sill+depth+12)),lane.axis(stall).right()*-side),30);
    }
    // Paint the branch, including the lateral service strip and hatch
    // at each end. Keep all markings on the same mesh as the tyres.
    for (int k=4;k<int(lane.length)-4;++k) {
        auto ribbon=[&](float a,float b,Paint paint) {
            g.ground(lane.point(k,a*side),lane.point(k+1,a*side),lane.point(k+1,b*side),lane.point(k,b*side),paint,.024f);
        };
        if (k<60 || k+72>lane.length) ribbon(0,.16f,0xd7b24d);
        if (std::abs(k-stall)>101) continue;
        ribbon(-.26f,-.13f,0xe0c472);
        if (k%4<2) ribbon(width-.11f,width+.01f,cream);
        const auto p=lane.point(k,-side*(width+1.12f));
        if (k%4 || g.cell(p)==1) continue;
        Site wall(g,p,lane.axis(k).right()*side);
        if (!clear(wall,4.21f,.53f,.12f)) continue;
        wall.box(0,0,-.3f,4.05f,.55f,1.27f,0xaea99c);
        wall.box(0,0,.96f,4.05f,.61f,.11f,white);
        if (k%12==0) {
            wall.box(0,.40f,1.17f,3.81f,.46f,.10f,0x7d7770);
            wall.box(-.41f,.16f,1.27f,.76f,.44f,.47f,0x292e30);
            wall.box(-.41f,.405f,1.34f,.56f,.05f,.30f,0x477770);
            for(float x:{-1.66f,1.65f}) wall.box(x,0,1.02f,.065f,.065f,1.76f,steel);
            wall.box(0,.12f,2.72f,3.95f,1.2f,.13f,colour);
            wall.box(.87f,.61f,.41f,.44f,.35f,1.12f,white);
            wall.box(.87f,.57f,1.53f,.245f,.22f,.29f,0xd5a580);
            wall.box(.87f,.57f,1.77f,.29f,.30f,.096f,colour);
        }
    }
    // Full grid markings remain visible during a single-car session.
    for(int j=g.carCount==1?6:g.carCount;j<26;++j) {
        const int k=-(4+j/2*10+(j%2)*3);
        const double sideMark=j%2?1.85:-1.85;
        if (std::abs(lane.bends[wrap(k)])>.09) break;
        auto f=heading(k),r=f.right(),p=at(k,sideMark)+f*2.38;
        g.ground(p-r,p+r,p+r+f*.12,p-r+f*.12,0xd9d5c5,.022f);
        for(int q:{-1,1}) {
            auto a=p+r*q;
            g.ground(a,a-f*1.41,a-f*1.41-r*(q*.115),a-r*(q*.115),0xd9d5c5,.022f);
        }
    }
}


// Facades face the road in the site's local frame. The long faces have
// individual bays, reveal strips, shutters and recessed spandrels. Give
// oblique views a return, parapet, plant room and a finished rear wall.
void PeriodScene::tower(Site s,float w,float d,int floors,Paint paint,int style) {
    const float storey=style==1?3.74f:3.13f;
    const float h=floors*storey+.65f;
    const float a=w*.5f,b=d*.5f;
    const bool glazed=style==1 || style==4, terrace=style==2 || style==3;
    const Paint shadow=glazed?0x355566:0x47535a,lintel=glazed?0x829194:0xeadac1;
    auto strip=[&](float x,float y,float z,float l,float t,Paint colour,float shine=.08f) {
        g.quad(s.p(x,y,z),s.p(x,y,z+t),s.p(x+l,y,z+t),s.p(x+l,y,z),colour,shine);
    };
    auto flank=[&](float x,float z,float depth,float height,Paint colour,float y=0) {
        const float p=x<0?depth*.5f:-depth*.5f;
        g.quad(s.p(x,y+p,z),s.p(x,y+p,z+height),s.p(x,y-p,z+height),s.p(x,y-p,z),colour,.19f);
    };
    auto back=[&](float x,float y,float z,float length,float high,Paint colour) {
        strip(x+length,-b-y,z,-length,high,colour,.17f);
    };
    s.box(0,0,-std::max(d*.45f,5.f),w,d,h+std::max(d*.45f,5.f),paint);
    s.box(0,0,h,w+.36f,d+.34f,.41f,lintel);
    if(w>10 && d>6){
        s.box(-.16f*w,.09f*d,h+.4f,w*.38f,d*.47f,1.7f,paint);
        s.box(-.16f*w,.09f*d,h+2.1f,w*.39f,d*.49f,.14f,iron);
        s.box(w*.3f,0,h+.4f,w*.17f,d*.24f,1.27f,steel);
        if(floors>4) {
            s.box(-.2f*w,0,h+2.2f,.107f,.105f,4.f,iron);
            for(int i=0;i<4;++i) s.box(-.2f*w,0,h+4+i*.52f,1.6f,.065f,.066f,iron);
        }
    }
    const int bays=std::max(2,int(w/(glazed?2.58f:3.82f)));
    const float unit=(w-.68f)/bays;
    const int sideBays=std::max(2,int(d/(glazed?2.68f:3.68f)));
    const float endWidth=d*(style==0?.53f:.84f),step=endWidth/sideBays;
    // The route doubles back on some of these blocks. Carry the window
    // rhythm and shadow courses around all four faces. Continuous piers
    // cost one quad apiece even on a high-rise.
    for(int j=0;j<=sideBays;++j) {
        const float width=step*(glazed?.085f:terrace?.21f:.36f);
        const float y=step*j-endWidth*.5f;
        for(int sign:{-1,1}) {
            flank((a+.052f)*sign,.29f,width,h-.44f,paint,y);
            if(!glazed)flank((a+.065f)*sign,.28f,.103f,h-.41f,lintel,y+width*.45f);
        }
    }
    for(int j=0;j<=bays;j++) {
        const float x=-a+.34f+j*unit;
        const float width=std::min(.59f,unit*(glazed?.091f:.31f));
        back(x-width*.5f,.070f,.42f,width,h-.52f,paint);
        if(!glazed)back(x-width*.43f,.079f,.42f,.092f,h-.48f,lintel);
    }
    if (style==4 || style==0) {
        const float lift=style==4?1.15f:.47f;
        s.box(0,0,h-.48f,w+.75f,d+.82f,.18f,lintel);
        s.box(0,0,h-.39f,w+.29f,d+.37f,.32f,paint);
        if (floors>5) for(int sign:{-1,1})
            s.box((a-.8f)*sign,0,h+.27f,1.54f,d+.31f,lift,paint);
    }
    for(int floor=0;floor<floors;++floor) {
        const float z=.57f+storey*floor;
        const float window=glazed?storey-.83f:1.85f;
        const Paint colour=glazed && (floor%3==1) ? 0x446577:shadow;
        if(glazed || terrace) {
            strip(-a+.26f,b+.026f,z+.4f,w-.52f,window,colour,.38f);
            strip(-a+.22f,b+.066f,z+.47f,w-.44f,.148f,iron);
        }
        for(int i=0;i<bays;++i) {
            const float x=-a+.34f+unit*i;
            if(!glazed && !terrace) {
                strip(x+unit*.15f,b+.023f,z+.53f,unit*.67f,window,style==5?0x4b6558:colour,.34f);
                strip(x+unit*.47f,b+.033f,z+.52f,.098f,window,lintel);
                strip(x+unit*.11f,b+.042f,z+.44f,unit*.74f,.135f,lintel);
                if(style==5 && floor%3==1)
                    strip(x+unit*.12f,b+.054f,z+1.5f,unit*.73f,.96f,0x858e81);
            } else {
                strip(x,b+.046f,z+.34f,unit*.09f,window+.13f,lintel);
                if(!glazed && g.rand()>.64f)
                    strip(x+unit*.51f,b+.055f,z+.38f,unit*.46f,window,0xbfbdb3);
            }
        }
        for(int j:{-1,1}) {
            flank((a+.018f)*j,z+.66f,endWidth,window*.87f,colour);
            flank((a+.032f)*j,z+.52f,endWidth+.16f,.14f,lintel);
            flank((a+.029f)*j,z+1.01f+window*.42f,endWidth,.083f,steel);
            if(terrace && floor%3==1)
                flank((a+.04f)*j,z+.636f,endWidth*.39f,window*.85f,0x71766d);
        }
        back(-a+.35f,.022f,z+.66f,w-.7f,window*.82f,colour);
        back(-a+.30f,.042f,z+.55f,w-.60f,.11f,lintel);
        if (!glazed) back(-a+.34f,.029f,z+1.89f,w-.68f,.087f,steel);
        if(terrace) {
            const Paint rail=style==3?0x627c7f:lintel;
            s.box(0,b+.48f,z-.17f,w+.12f,1.37f,.24f,lintel);
            strip(-a,b+1.165f,z,w,.49f,rail);
            strip(-a,b+1.19f,z+.81f,w,.081f,rail);
            for(int k=0;k<=bays*2;k++)
                strip(-a+.1f+k*(w-.25f)/(bays*2),b+1.18f,z+.38f,.064f,.48f,rail);
            if(style==3 && floor%3!=0) {
                const Paint shade=floor%2?0x496d58:0x9d5346;
                for(int i=0;i<bays;i+=2) {
                    float x=-a+.22f+i*unit;
                    if(g.rand()<.33f)continue;
                    g.quad(s.p(x,b,z+2.76f),s.p(x+unit,b,z+2.76f),s.p(x+unit,b+1.32f,z+2.28f),
                           s.p(x,b+1.32f,z+2.28f),shade);
                    strip(x,b+1.33f,z+2.1f,unit,.19f,shade);
                }
            }
        }
    }
    if (w>9 && (round==3 || round==5)) {
        // Recessed shop doors, pilasters, shop glass and a shallow hood.
        const auto awning=terrace?0x48674f:style==4?0x725343:0x385c6e;
        const float dd=terrace?1.51f:.94f;
        strip(-a+.5f,b+.101f,.17f,w-1.f,2.25f,0x314855,.45f);
        for(int j=0;j<=bays;++j) {
            const float x=-a+.51f+(w-1.08f)*j/bays;
            strip(x-.077f,b+.135f,.07f,.154f,2.72f,lintel);
            if (j!=bays && j%3)
                strip(x+.21f,b+.16f,.38f,unit*.37f,1.12f,j%2?0x887865:0x686c64);
        }
        s.box(0,b+dd*.49f,2.65f,w-.21f,dd+.1f,.22f,awning);
        strip(-a+.24f,b+dd+.093f,2.42f,w-.48f,.29f,awning);
        strip(-a+.24f,b+dd+.102f,2.4f,w-.48f,.054f,cream);
        for (int sign:{-1,1}) {
            s.box(sign*.74f,b+.177f,.07f,1.41f,.09f,2.46f,0x253d43,.38f);
            s.box(sign*.11f,b+.25f,.76f,.06f,.11f,.51f,steel);
        }
    }
    if(style==4) for(float x=-a;x<=a+.01f;x+=w/6)
        s.box(x,b+.22f,-1,.71f,.65f,h+1.98f,paint);
    reserve(s.at,std::hypot(a,b)+.4f);
}
void PeriodScene::towerBlock(int k,float offset,float w,float d,int floors,Paint paint,int style) {
    auto s=inward(k,offset);
    if (clear(s,w,d,2)) tower(s,w,d,floors,paint,style);
}

void PeriodScene::cottage(Site s,float w,float d,int floors,Paint paint,Paint roof) {
    if(!clear(s,w+1,d+1,1.5f))return;
    float h=floors*3.17f+.4f,a=w*.5f+.37f,b=d*.5f+.45f;
    const float ridge=h+std::min(3.7f,d*.36f);
    s.box(0,0,-3.96f,w,d,h+4,paint);
    for(int sign:{-1,1}) {
        const float y=b*sign,x=a*sign;
        g.quad(s.p(-x,0,ridge),s.p(x,0,ridge),s.p(x,y,h),s.p(-x,y,h),roof);
        g.quad(s.p(x,-y,h),s.p(x,y,h),s.p(x,0,ridge),s.p(x,0,ridge),paint);
        s.box(0,y,h-.16f,2*a,.15f,.2f,0x7c7364);
        for(int i=0;i<floors;++i)for(float bay=-a+2.1f;bay<a-1;bay+=3.38f){
            float z=1.14f+i*3.17f;
            s.box(bay,sign*d*.5f,z,1.42f,.12f,1.64f,glass,.24f);
            s.box(bay,sign*d*.5f,z-.11f,1.66f,.31f,.17f,cream);
            for(float k:{-1.f,1.f}) s.box(bay+k*.906f,sign*d*.5f,z,.48f,.17f,1.67f,0x526054);
        }
    }
    s.box(-a*.47f,-.51f,h,.74f,.76f,ridge-h+.87f,paint);
    s.box(-a*.47f,-.51f,ridge+.87f,.96f,.98f,.28f,roof);
    reserve(s.at,std::hypot(a,b));
}
} // namespace df::graphics::grounds
