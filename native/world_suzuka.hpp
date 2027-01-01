#pragma once

#include "world_detail.hpp"
#include "suzuka_pit.hpp"
#include "adelaide_photo.hpp"
#include "rescue.hpp"

namespace df::graphics::grounds {
namespace {
constexpr Paint snow=0xf0eee4, vermilion=0xd72228, blue=0x16518c, concrete=0xbebfbb,
    slate=0x515e64, glass=0x375360, charcoal=0x262c32, ochre=0xf6be30;

void japaneseFlag(Site& s,float h)
{
    s.box(0,0,-.4f,.10f,.10f,h+.53f,steel,.25f);
    const auto edge=[&](float x,float y){
        return s.p(x,.15f*std::sin(x*3.4f),h-y-.07f*x);
    };
    for (int j=0;j<12;++j) {
        float a=2.4f*j/12,b=a+.2f;
        auto u=edge(a,0),v=edge(b,0),w=edge(b,1.6f),z=edge(a,1.6f);
        s.park.quad(u,v,w,z,snow);
        s.park.quad(z,w,v,u,snow);
    }
    for (int j=0;j<24;++j) {
        auto p=[&](int i){return edge(1.2f+.49f*std::cos(i*tau/24),.8f+.49f*std::sin(i*tau/24));};
        for (int side:{-1,1}) {
            Vec shift=v3(s.face*(side*.055));
            auto a=edge(1.2f,.8f)+shift,b=p(j)+shift,c=p(j+1)+shift;
            if (side<0) std::swap(b,c);
            s.park.quad(a,b,c,c,vermilion);
        }
    }
}

void spectators(Site& s,int rows,int seats,float rise,float spacing)
{
    constexpr Paint coats[]={0x2366a6,0xece4cd,0xc0262c,0x275260,snow,snow,0xd5a245,
                              0xb93436,0xc3bec1,0x6690b2,0x3d3d46,0x334f80,0x5d8471,0xd89e7c};
    constexpr Paint hats[]={0x3d3332,snow,0xede6d9,0x98302d,0x282728,0x353431,0x365383};
    auto& g=s.park;
    for (int i=0;i<rows;++i) {
        float y=2.5f-i*spacing,z=.72f+i*rise,w=seats*.72f;
        s.box(0,y,-1.5f,w,spacing+.02f,z+1.5f,0x929398);
        s.box(0,y+.09f,z-.04f,w,.42f,.19f,i%2?0x5b7c94:0x7991a4);
        for (int j=0;j<seats;++j) {
            if (j%17==0 || g.rand()<.085f) continue;
            const float x=(j-(seats-1)*.5f)*.72f+.04f*(g.rand()-.5f);
            const auto coat=coats[g.rng()%std::size(coats)];
            const float t=z+.71f+g.rand()*.18f;
            auto panel=[&](float a,float b,float h,float high,float depth,Paint colour){
                g.quad(s.p(x+a,depth,high),s.p(x+b,depth,high),s.p(x+b,depth+.03f,h),s.p(x+a,depth+.03f,h),colour);
            };
            panel(-.22f,.22f,z+.16f,t,y+.12f,coat);
            panel(-.12f,.12f,t,t+.235f,y+.15f,0xd0a381);
            panel(-.148f,.148f,t+.17f,t+.285f,y+.192f,hats[g.rng()%std::size(hats)]);
            panel(-.2f,.2f,z-.13f,z+.27f,y+.28f,0x43414a);
            g.quad(s.p(x-.21f,y-.17f,t),s.p(x+.21f,y-.17f,t),s.p(x+.21f,y+.13f,t),s.p(x-.21f,y+.13f,t),coat);
        }
    }
}

void grandstand(Site& s,bool roof)
{
    constexpr float width=12.24f;
    spectators(s,15,17,.54f,.93f);
    for (float x:{-6.f,0.f,6.f}) {
        s.box(x,3.f,-.65f,.07f,.07f,2.4f,steel);
        s.box(x,-10.5f,-1,.12f,.13f,11,slate);
    }
    s.box(0,3,1.73f,width,.08f,.08f,snow);
    if (!roof) return;
    s.box(0,-6,10.95f,width+.06f,10.7f,.22f,0xd7dfe0);
    s.box(0,-.65f,10.52f,width,.17f,.52f,snow);
    s.box(0,-.55f,10.52f,width,.04f,.11f,blue);
    for (float x:{-5.8f,0.f}) {
        s.box(x,-7.6f,-1,.14f,.18f,12,steel);
        s.box(x,-6,10.6f,.14f,10.4f,.35f,slate);
    }
}

void garages(Park& park,Pt at,Pt axis)
{
    // Thirteen adjoining 14 m team bays. Keep the apron clear for the
    // walking crews, jacks and carriers used in the five-lap demonstration.
    constexpr Paint trim[]={0xbd2c27,blue,0x225f58,0xc69721,0x52637c,0x183962};
    Pt side=axis.right();
    for (int i=0;i<13;++i) {
        float s=-178.f+14.f*i;
        const auto mark=at+axis*s+side*suzuka::pit::garage(s);
        Site bay(park,mark+side*4.5,side*-1);
        park.reserved.push_back({bay.xy(0,-5),12.});
        const auto band=trim[i%std::size(trim)];
        // Two open shutters per team, aligned with the crew deployment
        // paths. Follow the apron grade so the mechanics can walk inside.
        bay.box(0,-10.95f,-1,14.05f,1.15f,5.18f,0x606968);
        for (float x:{-6.84f,0.f,6.84f}) {
            bay.box(x,-5.5f,-1.1f,.25f,10.55f,5.1f,0x727977);
            bay.box(x,-.44f,-.87f,.22f,1.27f,4.87f,concrete);
            bay.box(x,.21f,.03f,.24f,.065f,.63f,band);
        }
        for (float x:{-3.45f,3.45f}) {
            bay.box(x,-.68f,2.98f,6.62f,.16f,.72f,slate);
            for (int j=0;j<4;++j) bay.box(x,-.56f,3+j*.17f,6.62f,.05f,.04f,steel);
            for (float y:{-.04f,-3.4f,-7.f}) bay.box(x,y,3.51f,4.2f,.26f,.07f,cream);
            bay.box(x,-9.9f,-.95f,6.57f,.97f,2.19f,band);
            bay.box(x,-9.84f,1.24f,6.66f,1.37f,.13f,slate);
            for (int j=-2;j<=2;++j) {
                bay.box(x+1.25f*j,-9.35f,.14f,1.16f,.12f,1.04f,charcoal);
                for (int k=0;k<4;++k)
                    bay.box(x+1.25f*j,-9.26f,.32f+.23f*k,.90f,.08f,.04f,steel);
            }
            bay.box(x,-10.32f,2.32f,6.55f,.2f,.62f,blue);
            auto sign=bay;
            sign.at=bay.xy(x);
            sign.letter("SUZUKA",-10.19f,2.62f,.085f,0,-.063f,snow);
            // Break the slab into strips along the fall of the straight.
            for (int j=0;j<3;++j) {
                const float a=x-3.35f+2.24f*j,b=a+2.24f;
                park.ground(bay.xy(a,.02f),bay.xy(b,.02f),bay.xy(b,-10.25f),bay.xy(a,-10.25f),0x676a68,.044f);
            }
        }
        bay.box(0,-5.1f,3.77f,14.04f,11.8f,.49f,snow);
        bay.box(0,.83f,3.83f,14.f,.09f,.24f,band);
        bay.box(0,-6.6f,4.17f,14,8.8f,2.86f,glass,.47f);
        for (int j=-5;j<=5;++j)
            bay.box(j*1.38f,-2.14f,4.18f,.105f,.21f,2.76f,snow);
        bay.box(0,-6.26f,6.89f,14,10.8f,.37f,snow);
        bay.box(0,-.82f,6.92f,14,.05f,.18f,blue);
        for (float z:{4.67f,5.12f}) bay.box(0,.58f,z,14,.07f,.07f,steel);
        for (int j=-4;j<=4;++j) bay.box(j*1.7f,.58f,4.18f,.05f,.06f,1,slate);
        for (int j=0;j<8;++j) {
            auto x=park.rand()*12-6;
            bay.box(x,-.4f,4.2f,.42f,.32f,1.2f,j%2?snow:band);
            bay.box(x,-.3f,5.4f,.24f,.25f,.26f,0xd8aa86);
            bay.box(x,-.29f,5.59f,.27f,.27f,.11f,charcoal);
        }
        if (i%2==0) {
            Site flag(park,bay.xy(0,-5),axis.right()*-1);
            japaneseFlag(flag,10.7f);
        }
        // The garage number faces pit lane. A separate chalk box marks the car.
        bay.box(0,.9f,3.42f,2.8f,.11f,1,blue);
        bay.letter(std::to_string(i+1),.98f,3.94f,.115f,0,-.099f,snow);
        const auto point=[&](float x,float y){return mark+axis*x+side*y;};
        for (float y:{-1.3f,1.3f}) park.ground(point(-2.6f,y),point(2.6f,y),point(2.6f,y+.095f),point(-2.6f,y+.095f),ochre,.03f);
        park.ground(point(2.5f,-1.3f),point(2.6f,-1.3f),point(2.6f,1.3f),point(2.5f,1.3f),snow,.03f);
    }
    for (int x=-25;x<26;++x) {
        const double a=x*8.,b=a+8;
        const auto p=[&](double s,double y){return at+axis*s+side*(suzuka::pit::centre(s)+y);};
        for (double y:{-3.2,.15}) park.ground(p(a,y),p(b,y),p(b,y+.14),p(a,y+.14),snow,.028f);
    }
}

void controlTower(Site& s)
{
    s.box(0,-4,-1.5f,12,10,6.3f,concrete);
    for (int i=0;i<3;++i) {
        float z=4.8f+i*3.27f;
        s.box(0,-3.8f,z,13.9f,11.2f,.45f,snow);
        s.box(0,-3.8f,z+.45f,12.8f,10.5f,2.82f,glass,.58f);
        s.box(0,1.76f,z+.1f,13.9f,.13f,.24f,vermilion);
        for (int j=-4;j<=4;++j) s.box(j*1.56f,1.5f,z+.39f,.13f,.18f,2.89f,steel);
        for (int j=-3;j<=3;++j) for (float x:{-6.41f,6.41f})
            s.box(x,-3.8f+j*1.7f,z+.39f,.13f,.16f,2.89f,steel);
    }
    s.box(0,-3.8f,14.58f,14.7f,12.3f,.61f,snow);
    s.box(0,-3.5f,15.11f,9.6f,8,1.66f,slate);
    s.box(0,.55f,15.18f,9.54f,.11f,1.55f,blue);
    s.letter("SUZUKA",.68f,15.96f,.205f,0,-.145f,snow);
    s.box(0,-3.3f,16.7f,.22f,.22f,8.35f,snow);
    for (int j=0;j<3;++j) s.box(0,-3.3f,21.5f+j,2.4f-j*.45f,.08f,.08f,steel);
    s.box(0,-3.3f,25,.25f,.25f,.4f,vermilion);
}

void gantry(Site& s,std::string_view title,Paint paint,bool lights=false)
{
    for (float x:{-8.1f,8.1f}) {
        s.box(x,0,-1.2f,.81f,1.8f,2.55f,concrete);
        for (float y:{-.57f,.57f}) s.box(x,y,1.1f,.28f,.32f,6.14f,slate,.23f);
        for (float h=2;h<6;h+=1.f) s.box(x,0,h,.26f,1.13f,.16f,steel);
    }
    s.box(0,0,5.65f,17.3f,1.7f,1.98f,snow);
    s.box(0,.88f,5.81f,17.1f,.13f,1.65f,paint);
    s.letter(title,.96f,6.64f,std::min(.285f,14.f/(6*title.size())),0,-.177f,
             paint==ochre?charcoal:snow);
    s.box(0,-.86f,6.5f,17.25f,.11f,.37f,paint);
    if (lights) {
        s.box(0,.39f,4.78f,4.54f,.65f,.91f,charcoal);
        for (float x:{-1.72f,-.86f,0.f,.86f,1.72f}) {
            s.box(x,.76f,4.93f,.58f,.22f,.58f,0x1b2028);
            s.box(x,.88f,5.04f,.37f,.05f,.37f,0x671f22,.6f);
        }
    }
}

void scoringPylon(Site& s)
{
    s.box(0,0,-1.4f,4.5f,2.6f,2.1f,concrete);
    s.box(0,0,.7f,1.67f,1.2f,3.72f,steel);
    s.box(0,0,4,4.33f,1.12f,13.2f,slate);
    s.box(0,.59f,4.16f,4.1f,.14f,12.88f,0x1d2a2b);
    s.box(0,.58f,15.8f,4.36f,.2f,1.5f,vermilion);
    s.letter("GP",.71f,16.56f,.17f,0,-.147f,snow);
    s.letter("89",.71f,14.78f,.23f,0,-.24f,ochre);
    for (int i=0;i<6;++i) {
        float z=12.79f-i*1.46f;
        s.box(0,.68f,z+.76f,4,.075f,.08f,steel);
        s.letter(std::to_string(i+1)+"  --",.735f,z,.113f,0,-.125f,ochre);
    }
    s.box(0,0,17.22f,4.6f,1.37f,.19f,snow);
}

void pitWall(Park& g,Pt at,Pt axis)
{
    const auto point=[&](double x,double y){return at+axis*x+axis.right()*y;};
    const auto rail=[&](float a,float b,float r,float z,float h,Paint paint) {
        auto p=point(a,r),q=point(b,r);
        g.quad(g.road(q,z+h),g.road(p,z+h),g.road(p,z),g.road(q,z),paint);
    };
    for (int j=-57;j<46;++j) {
        float a=j*5.f;
        rail(a,a+5,8.61f,0,1.11f,0xe3e0d4);
        rail(a,a+5,8.57f,.16f,.23f,j%4<2?blue:0x195f50);
        g.ground(point(a,8.59),point(a+5,8.59),point(a+5,9.46),point(a,9.46),concrete,1.11f);
        Site post(g,point(a,8.95),axis);
        post.box(0,0,1.05f,.068f,.068f,1.9f,slate);
        for (float z:{1.57f,2.31f,2.9f}) rail(a,a+5,8.97f,z,.038f,slate);
    }
    if (g.c.originalSuzuka() && (g.carCount==6 || g.carCount==26)) return;
    for (int j=0;j<13;++j) {
        float center=-178.f+14.f*j;
        Site box(g,point(center,11.1),axis.right()*-1);
        box.box(0,0,-.35f,5.65f,1.79f,1.54f,slate);
        for (float x:{-2.7f,-.88f,.88f,2.7f}) box.box(x,0,1.12f,.092f,.11f,1.77f,snow);
        box.box(0,0,2.8f,6.1f,2.35f,.16f,j%2?blue:vermilion);
        box.box(0,1.15f,2.67f,6.12f,.14f,.2f,cream);
        for (float x:{-1.8f,0.f,1.8f}) {
            box.box(x,.49f,1.21f,.92f,.6f,.55f,charcoal);
            box.box(x,-.41f,.95f,.48f,.38f,.89f,j%2?snow:vermilion);
            box.box(x,-.41f,1.8f,.29f,.28f,.29f,0xdfa87d);
            box.box(x,-.4f,2.f,.34f,.35f,.13f,slate);
        }
    }
}

void straight(Park& park,Pt at,Pt axis)
{
    const auto point=[&](double x,double y){return at+axis*x+axis.right()*y;};
    garages(park,at,axis);
    pitWall(park,at,axis);
    Site tower(park,point(10,30),axis.right()*-1);
    controlTower(tower);
    park.reserved.push_back({tower.at,15});
    Site start(park,point(6,0),axis*-1);
    gantry(start,"SUZUKA CIRCUIT",blue,true);
    Site mast(park,point(130,-19),axis*(-.86)+axis.right()*.5);
    scoringPylon(mast);
    park.reserved.push_back({mast.at,6.});
    for (int i=-14;i<9;++i) {
        const auto p=point(12.24*i,-23);
        Site stand(park,p,axis.right());
        grandstand(stand,i>=-8 && i<4);
        park.reserved.push_back({stand.xy(0,-4),11.});
        if (i%3==0) {
            Site flag(park,stand.xy(3,-10.3f),axis.right());
            japaneseFlag(flag,15.5f);
        }
    }
    // Catch fencing and a painted strip along the foot of the grandstand.
    for (int i=-39;i<=36;++i) {
        float a=i*5.f;
        Site post(park,point(a,-16),axis.right());
        post.box(0,0,-1,.10f,.13f,4.85f,slate);
        for (float z:{.9f,1.9f,2.9f,3.8f}) {
            auto p=point(a,-16),q=point(a+5,-16);
            park.quad(park.road(p,z),park.road(q,z),park.road(q,z+.036f),park.road(p,z+.036f),slate);
        }
        if (i%2==0) {
            auto s=Site(park,point(a,-15.7f),axis.right());
            s.sign(i%4==0?"SUZUKA":"JAPAN",i%4==0?blue:vermilion,9.95f,.64f,1.48f);
        }
    }
    for (int i=0;i<5;++i) {
        Site flag(park,point(22+4*i,27),axis*-1);
        japaneseFlag(flag,8.1f);
    }
    for (int i=0;i<8;++i) {
        Site shed(park,point(-167+24*i,55),axis.right());
        shed.box(0,0,-2,22.3f,8.1f,6.8f,concrete);
        shed.box(0,0,4.69f,22.9f,8.6f,.33f,i%3?steel:0x579193);
        park.reserved.push_back({shed.at,12.});
    }
}

} // namespace

inline void Park::suzuka()
{
    const auto base=c.baseRoute();
    const auto at=[&](int i){return base[(i+int(base.size()))%base.size()];};
    const auto axis=[&](int i){return normalise(at(i+2)-at(i-2));};
    const auto point=[&](int s,double r){return at(s)+axis(s).right()*r;};
    straight(*this,at(0),axis(0));
    // Reserve space for the carrier, its deployed jacks and the car
    // landing area before placing any trees along the verge.
    for (const auto& rig:rescue::sites(c).lifts) {
        reserved.push_back({rescue::verge(c,rig.side,rig.station,rig.setback),7.5});
        reserved.push_back({rescue::verge(c,rig.side,rig.station,6.),7.});
    }
    for (size_t i=0;i<adelaide::japanPosts.size();++i) {
        const auto [s,side]=adelaide::japanPosts[i];
        Site deck(*this,point(s,side*adelaide::japanPostsOffset[i]),axis(s).right()*-side);
        deck.box(0,0,-.88f,2.88f,1.28f,1.56f,slate);
        deck.box(0,0,.65f,2.94f,1.33f,.06f,cream);
        for (float x:{-1.38f,1.38f}) deck.box(x,-.58f,.68f,.05f,.05f,1.1f,steel);
        deck.box(0,-.58f,1.7f,2.8f,.055f,.055f,steel);
        reserved.push_back({deck.at,2.});
    }
    // Sponsor bridges pick out the climb past the Esses and the braking
    // point before the earlier, tighter Casio Triangle.
    for (int s:{343,1640,4110,5103}) {
        Site arch(*this,at(s),axis(s)*-1);
        if (s==1640) gantry(arch,"DUNLOP",ochre);
        else if (s==5103) gantry(arch,"CASIO",blue);
        else gantry(arch,s==343?"JAPAN":"SUZUKA",s==343?vermilion:blue);
        reserved.push_back({arch.at,12.});
    }
    // Temporary bleachers, with a clear opening in the infield at the
    // original chicane and no modern exhibition buildings on the west loop.
    struct Tribune {int s,side,blocks;};
    for (auto [s,side,blocks]:std::array<Tribune,11>{{{392,-32,5},{572,-44,5},{773,-37,5},
            {958,35,4},{1250,37,5},{1542,41,4},{2254,-39,3},{2740,45,4},
            {3640,43,3},{5150,-35,5},{5380,-37,4}}}) {
        const auto f=axis(s),r=f.right();
        for (int i=0;i<blocks;++i) {
            auto p=point(s,side)+f*((i-(blocks-1)*.5)*12.24);
            Site bench(*this,p,r*(side<0?1:-1));
            bool clear=true;
            for (int a=-8;a<=8;a+=2) for (int b=-9;b<=7;b+=2)
                if (cell(bench.xy(float(a),float(b)))!=0) clear=false;
            if (!clear) continue;
            spectators(bench,9,17,.46f,.85f);
            if (i%3==0) japaneseFlag(bench,7.5f);
            reserved.push_back({p,8.});
        }
    }
    for (int turn:{526,925,1360,2120,2280,2730,3650,4875,5250}) {
        int side=turn==526 || turn==1360 || turn==2120 || turn==2280 || turn==5250?-1:1;
        for (int d:{150,100,50}) {
            if (d==150 && turn==2280) continue;
            int i=turn-d;
            Site b(*this,point(i,side*8.85),axis(i)*-1);
            if (cell(b.at)!=0) continue;
            b.sign(std::to_string(d),cream,2.77f,.42f,1.4f);
            reserved.push_back({b.at,2.});
        }
    }
    for (auto [s,side]:std::array<std::pair<int,int>,7>{{{574,-30},{1382,-18},{2125,-26},{2740,26},
                                                          {3800,28},{4925,25},{5240,-21}}}) {
        for (int i=-2;i<=2;++i) {
            auto station=s+i*10;
            // Leave the marshal access at each lifting point clear.
            if (std::ranges::any_of(rescue::sites(c).lifts,[&](const auto& rig) {
                return side*rig.side>0 && std::abs(station-rig.station)<15;
            })) continue;
            Site sign(*this,point(station,side),axis(station).right()*(side>0?-1:1));
            if (cell(sign.at)==1) continue;
            sign.sign(s==5240?"CASIO":s==1382?"DUNLOP":"SUZUKA",s==1382?ochre:i%2?blue:vermilion,9.6f,.29f,1.38f);
            reserved.push_back({sign.at,5});
        }
    }
    const auto& deck=c.decks.front();
    const auto approach=axis(2369);
    const auto forward=deck.forward;
    for (int side:{-1,1}) {
        auto face=forward.right()*side;
        Site beam(*this,deck.center+face*(deck.halfWidth+.13),face);
        beam.base=float(deck.height);
        const float w=float(deck.halfDeck*2);
        beam.box(0,0,-.53f,w,.19f,1.42f,blue);
        beam.box(0,.12f,-.51f,w,.11f,.09f,snow);
        beam.letter(face.dot(approach)<0?"SUZUKA":"JAPAN",.16f,.18f,.205f,0,-.138f,snow);
    }
}
} // namespace df::graphics::grounds
