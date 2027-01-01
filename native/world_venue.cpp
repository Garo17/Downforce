#include "world_detail.hpp"
#include "world_suzuka.hpp"
#include "circuit_period.hpp"

namespace df::graphics::grounds {
namespace {
std::array<int,7> rows(char key) {
    switch (key) {
        case '-':return {0, 0, 0, 31, 0, 0, 0};
        case '0':return {14, 17, 17, 17, 17, 17, 14};
        case '1':return {4, 12, 4, 4, 4, 4, 14};
        case '2':return {14, 17, 1, 2, 4, 8, 31};
        case '3':return {30, 1, 1, 14, 1, 1, 30};
        case '4':return {2, 6, 10, 18, 31, 2, 2};
        case '5':return {31, 16, 16, 30, 1, 17, 14};
        case '6':return {14, 16, 16, 30, 17, 17, 14};
        case '7':return {31, 1, 2, 4, 8, 8, 8};
        case '8':return {14, 17, 17, 14, 17, 17, 14};
        case '9':return {14, 17, 17, 15, 1, 1, 14};
        case 'A':return {14, 17, 17, 31, 17, 17, 17};
        case 'B':return {30, 17, 17, 30, 17, 17, 30};
        case 'C':return {15, 16, 16, 16, 16, 16, 15};
        case 'D':return {30, 17, 17, 17, 17, 17, 30};
        case 'E':return {31, 16, 16, 30, 16, 16, 31};
        case 'F':return {31, 16, 16, 30, 16, 16, 16};
        case 'G':return {15, 16, 16, 23, 17, 17, 15};
        case 'H':return {17, 17, 17, 31, 17, 17, 17};
        case 'I':return {14, 4, 4, 4, 4, 4, 14};
        case 'J':return {7, 2, 2, 2, 2, 18, 12};
        case 'K':return {17, 18, 20, 24, 20, 18, 17};
        case 'M':return {17, 27, 21, 21, 17, 17, 17};
        case 'L':return {16, 16, 16, 16, 16, 16, 31};
        case 'N':return {17, 25, 25, 21, 19, 19, 17};
        case 'O':return {14, 17, 17, 17, 17, 17, 14};
        case 'P':return {30, 17, 17, 30, 16, 16, 16};
        case 'Q':return {14, 17, 17, 17, 21, 18, 13};
        case 'R':return {30, 17, 17, 30, 20, 18, 17};
        case 'S':return {15, 16, 16, 14, 1, 1, 30};
        case 'T':return {31, 4, 4, 4, 4, 4, 4};
        case 'U':return {17, 17, 17, 17, 17, 17, 14};
        case 'V':return {17, 17, 17, 17, 17, 10, 4};
        case 'Z':return {31, 1, 2, 4, 8, 16, 31};
        case 'W':return {17, 17, 17, 21, 21, 21, 10};
        case 'X':return {17, 17, 10, 4, 10, 17, 17};
        case 'Y':return {17, 17, 10, 4, 4, 4, 4};
        default:return {};
    }
}
Venue style(const std::string& key) {
    static const std::map<std::string,Venue> venues={
        {"Jacarepagua_1989",{"JACAREPAGUA",0x147545,0,false,true}},
        {"Imola_1989",{"IMOLA",0xab2926,.2f,true}},
        {"Monaco_1989",{"MONTE CARLO",0xbe2537,0,true,true}},
        {"Mexico_City_1989",{"MEXICO",0x177258,.24f,true}},
        {"Phoenix_1989",{"PHOENIX",0xbc5634,0,true,true}},
        {"Montreal_1989",{"MONTREAL",0xb02f32,.18f}},
        {"Paul_Ricard_1989",{"PAUL RICARD",0x305990,.68f}},
        {"Silverstone_1989",{"SILVERSTONE",0x234f47,.11f}},
        {"Hockenheim_1989",{"HOCKENHEIM",0x284c77,.92f}},
        {"Hungaroring_1989",{"HUNGARORING",0x267455,.17f}},
        {"Spa_Francorchamps_1989",{"SPA",0x2a5b42,.96f}},
        {"Monza_1989",{"MONZA",0xaf252a,.28f}},
        {"Estoril_1989",{"ESTORIL",0x204e89,.27f,false,true}},
        {"Jerez_1989",{"JEREZ",0xbb4830,.16f}},
        {"Suzuka_1989",{"SUZUKA",0x1a5598,.71f,false,false,true}},
        {"High_Tor",{"HIGH TOR",0xa6322b,.94f,true}},{"Goldstone",{"GOLDSTONE",red,.32f}},
        {"Aleph_Park",{"ALEPH PARK",0x28644a,.08f}},{"Farang",{"FARANG",0xcd602b,0,false,true}},
        {"Villa",{"VILLA",0x963738,.52f,true}},{"Clementine",{"CLEMENTINE",0xbe602d,.15f,true}},
        {"Sandwort",{"SANDWORT",0x214f77,.88f}},{"Mozarelli",{"MOZARELLI",0xac2323,.8f,true}},
        {"Marin_Beach",{"MARIN BEACH",0x11778a,.09f,false,true}},{"Azelia",{"AZELIA",0x9a365a,.25f,false,false,true}},
        {"Del_Lago",{"DEL LAGO",0x295684,.38f,true}},{"Mizuki",{"MIZUKI",0xa23227,.65f,false,false,true}},
        {"Jasmine",{"JASMINE",0x486e70,0,true,true}}};
    auto it=venues.find(key);
    return it!=venues.end()?it->second:Venue{};
}

// Portier to the harbour. Use the authored route so moving the timing line
// or reversing the lap leaves the tunnel portals in the same places.
void monacoTunnel(Park& park) {
    const auto line=park.c.baseRoute();
    if (line.size()!=3328 || !park.c.wallGap) return;
    constexpr int from=1600,to=1900,step=5;
    constexpr float edge=7.5f,roof=6.6f;
    const auto section=[&](int i) {
        return Site(park,line[i],line[i-2]-line[i+2]);
    };
    for (int i=from;i<to;i+=step) {
        auto a=section(i),b=section(i+step);
        park.reserved.emplace_back(a.at,9.);
        auto strip=[&](float x,float h,float u,float z,Paint colour) {
            park.quad(a.p(x,0,h),b.p(x,0,h),b.p(u,0,z),a.p(u,0,z),colour);
        };
        strip(edge,roof,-edge,roof,0x62635f);
        strip(-edge,roof+1,edge,roof+1,0xbdb3a2);
        strip(edge,-1,edge,roof,0xb2a895);
        strip(edge-.03f,1.6f,edge-.03f,1.94f,0xba3632);
        for (int side:{-1,1}) {
            const float x=edge*side;
            strip(x,roof-1,x,roof+1,0xd4c8af);
            if ((i-from)%(step*2)==0) {
                a.box(x,0,-.5f,.65f,1.3f,roof+.6f,0xd6ccbc);
                a.box(3.9f*side,-2.5f,roof-.14f,.46f,3.1f,.14f,0xffefb9);
            }
        }
    }
    for (int i:{from,to}) {
        auto gate=section(i);
        if (i==to) gate.face=gate.face*-1;
        for (int side:{-1,1}) gate.box(edge*side,0,-.5f,1.25f,1.65f,roof+1.7f,0xe6dcc4);
        gate.box(0,0,roof-.5f,2*edge,1.62f,1.74f,cream);
        gate.box(0,.83f,roof-.37f,2*edge-.4f,.06f,1.45f,park.venue.colour);
        gate.letter("MONACO",.89f,roof+.36f,.19f,0,-.15f,cream);
    }
}
}
void Site::letter(std::string_view title,float y,float z,float dx,float dy,float dz,Paint colour) {
    float length=float(title.size())*6-1;
    for (int i=0;i<int(title.size());i++) {
        auto glyph=rows(title[i]);
        auto v=[&](int a,int b){return p((6*i+a-length*.5f)*dx,y+(b-3.5f)*dy,z+(b-3.5f)*dz);};
        for (int j=0;j<7;j++) for (int a=0;a<5;) {
            if (!(glyph[j]&(16>>a))) {++a;continue;}
            int b=a+1;while (b<5 && (glyph[j]&(16>>b))) b++;
            park.quad(v(a,j),v(b,j),v(b,j+1),v(a,j+1),colour);
            a=b;
        }
    }
}
void Site::sign(std::string_view title,Paint paint,float w,float start,float panel) {
    float h=start+panel,b=w*.5f;
    for (float x:{-b+.36f,b-.36f}) box(x,-.2f,-.1f,.11f,.11f,h-.02f,0x5c5442);
    park.quad(p(-b,-.36f,h),p(b,-.36f,h),p(b,.36f,start),p(-b,.36f,start),paint);
    letter(title,.023f,(start+h)*.5f,std::min((w-1)/(6*float(title.size())-1),panel*.151f),
           .079f,-panel*.11f,paint==cream?ink:cream);
}
void Site::flag(float x,float y,float h,Paint colour) {
    box(x,y,0,.085f,.085f,h+.12f,steel,.25f);
    const int round=park.c.period?park.c.period->round:park.c.suzuka()?15:0;
    // Keep the existing wind-driven cloth. Tricolours need only three
    // rows. Roundels and the British cross get smaller pieces of fabric.
    const int strips=round==1 || round==4 || round==5 || round==6 || round==8 || round==15?12:3;
    auto pigment=[&](int i,int j)->Paint {
        constexpr Paint crimson=0xb92531,white=0xf6f2e6,blue=0x173d78,green=0x176643;
        float u=(i+.5f)/16,v=(j+.5f)/strips;
        float a=2*std::abs(u-.5f),b=std::abs(v-.5f);
        switch(round) {
        case 1: return a*a+b*b<.05f?blue:a*.66f+b<.47f?0xffcf23:green;
        case 2: return v<.5f?white:0x63a7dc;
        case 3: return v<.5f?crimson:white;
        case 4: return u<.33f?green:u>.67f?crimson:a*a+b*b<.019f?0x866444:white;
        case 5:
            if(u<.43f && v<.55f)return (i%2 && j%2)?white:blue;
            return j%2?white:crimson;
        case 6: return a>.5f || a+1.05f*b<.285f || (b<.18f && a<.33f && v<.5f)?crimson:white;
        case 7: return u<.33f?0x123e83:u>.67f?crimson:white;
        case 8:
            if(a<.143f || b<.091f)return crimson;
            if(a<.193f || b<.151f)return white;
            if(std::abs(a*.5f-b)<.051f)return crimson;
            return std::abs(a*.5f-b)<.117f?white:blue;
        case 9: return j==0?0x191c1c:j==1?crimson:0xffc432;
        case 10:return j==0?crimson:j==1?white:green;
        case 11:return u<.33f?0x1d1b1a:u>.67f?crimson:0xfdd026;
        case 12:return u<.33f?green:u>.67f?crimson:white;
        case 13:return u<.4f?green:crimson;
        case 14:return j==1?0xffbd1c:crimson;
        case 15:return a*a+b*b<.09f?crimson:white;
        default:return j==1?cream:colour;
        }
    };
    auto node=[&](int i,int j,Paint c) {
        float u=i/16.f,v=float(j)/strips,length=std::sqrt(1-.36f*v*v);
        park.mesh.push_back({components(p(x+2.16f*u,y,h-1.11f*v)),
            {float(face.y)*length,-float(face.x)*length,.6f*v},rgb(c),(3+u)/1024});
    };
    for (int i=0;i<16;i++) for (int j=0;j<strips;j++) {
        Paint c=pigment(i,j);
        node(i,j,c);node(i+1,j,c);node(i+1,j+1,c);node(i,j,c);node(i+1,j+1,c);node(i,j+1,c);
    }
}
bool Site::place(float w,float d,float h) {
    double r=std::hypot(w,d)*.5;
    for (auto& [point,radius]:park.reserved) if ((point-at).length()<r+radius) return false;
    double dx=(std::abs(face.y)*w+std::abs(face.x)*d)/2,dy=(std::abs(face.x)*w+std::abs(face.y)*d)/2;
    if (at.x<dx || at.y<dy || at.x+dx>=park.c.width || at.y+dy>=park.c.height) return false;
    double reach=h*std::tan(.94)+.45;
    int l=std::max(0,int(2*(at.x-dx-reach))),t=std::max(0,int(2*(at.y-dy-reach)));
    int u=std::min(park.c.columns,int(std::ceil(2*(at.x+dx+reach)))),v=std::min(park.c.rows,int(std::ceil(2*(at.y+dy+reach))));
    for (int y=t;y<v;y++) for (int x=l;x<u;x++) {
        auto cell=park.c.cells[y*park.c.columns+x];if (cell==0) continue;
        Pt delta=Pt{x*.5+.25,y*.5+.25}-at;
        double a=std::max(0.,std::abs(delta.cross(face))-w*.5),b=std::max(0.,std::abs(delta.dot(face))-d*.5);
        if (a*a+b*b<(cell==1?reach*reach:.39*.39)) return false;
    }
    park.reserved.emplace_back(at,r);
    if (h>1) for (int a:{-1,1}) for (int b:{-1,1}) base=std::max(base,park.alt(xy(a*w*.5f,b*d*.5f)));
    return true;
}
void Site::stand(Paint colour) {
    constexpr Paint coat[]={red,ink,gold,cream,cream,0x5a84ae,0x69785a,0xbb7858,0x293747,0x7a7162};
    constexpr Paint hats[]={cream,0x2a2821,0xcfa178,0xaf876b,0x53372b,0xe8c396};
    constexpr Paint skin[]={0xd79d6c,0xa36a46,0xe6b484};
    auto& rng=park.rng;
    for (int i=0;i<7;i++) {
        float y=2.8f-i*.9f,z=.55f+i*.47f;
        box(0,y,-.3f,30,.9f,z+.3f,0x8b806c);box(0,y-.16f,z,29.8f,.38f,.35f,0xb89d73);
        for (int j=0;j<36;j++) {
            if (j==8 || j==18 || j==27 || park.rand()<.14f) continue;
            float x=(j-17.5f)*.81f+park.rand()*.12f-.06f;
            auto jacket=coat[rng()%10],tone=skin[rng()%3],hat=hats[rng()%6];
            float top=z+.89f+.16f*park.rand();
            box(x,y-.16f,z+.3f,.39f,.28f,top-z-.3f,jacket);
            box(x,y-.12f,top,.21f,.22f,.24f,tone);
            box(x,y-.11f,top+.18f,.25f,.26f,.1f,hat);
            for (int arm:{-1,1}) {
                float reach=.22f+park.rand()*.25f;
                box(x+arm*.223f,y-.07f,top-reach,.115f,.19f,reach*.95f,jacket);
                box(x+arm*.12f,y+.08f,z+.24f,.18f,.44f,.17f,0x423e3e);
                box(x+arm*.12f,y+.24f,z+.04f,.15f,.15f,.29f,0x343233);
            }
            if ((i==1 || i==3) && j%5==1 && park.rand()<.55f) {
                box(x+.33f,y,z+.25f,.036f,.036f,1.4f,steel);
                for (int k=0;k<10;k++) {
                    auto ring=[&](int index) {
                        float a=tau*index/10;return p(x+.33f+.71f*std::cos(a),y+.71f*std::sin(a),z+1.41f);
                    };
                    auto topPoint=p(x+.33f,y,z+1.7f);
                    park.quad(ring(k),ring(k+1),topPoint,topPoint,k%2?cream:jacket);
                }
            }
        }
    }
    for (float x:{-14.7f,-7.4f,0.f,7.4f,14.7f}) {
        box(x,-3.6f,0,.13f,.14f,6.2f,ink);box(x,-1.3f,0,.09f,.09f,6.2f,steel);
        box(x,3.4f,0,.1f,.1f,1.65f,steel);
    }
    box(0,3.4f,1.65f,29.55f,.08f,.08f,cream);
    for (int i=0;i<15;i++) {
        auto stripe=i%2?colour:cream;
        box((i-7)*2.f,-2.42f,6.17f,2,3.22f,.18f,stripe);
        box((i-7)*2.f,-.82f,5.89f,2,.095f,.28f,stripe);
    }
    for (float x:{-14.f,12.f}) flag(x,-3.65f,8.15f,colour);
}
void Site::press() {
    box(0,0,-.45f,10,5,3.85f,cream);box(0,0,3.4f,11.5f,5.75f,.23f,ink);
    box(0,0,3.63f,10,5,2.65f,0x476269,.45f);
    for (int x=-5;x<=5;x++) box(float(x),2.5f,3.63f,.09f,.08f,2.65f,cream);
    box(0,0,6.28f,11.4f,5.7f,.28f,red);box(0,0,6.56f,11,5.4f,.09f,cream);
    letter("GP1",0,6.68f,-.45f,-.51f,0,ink);
    flag(-5,2.6f,9.4f,red);
}
void Park::landmarks() {
    venue=style(c.path.stem().string());
    if (c.suzuka()) {suzuka();periodScenery();return;}
    if (c.path.filename()=="Monaco_1989.json") monacoTunnel(*this);
    if (c.period) {
        if (c.period->round==13)venue.palms=false;
        periodScenery();return;
    }
    int count=int(c.gates.size());if (!count) return;
    auto site=[&](int gate,int side,double distance,double offset=0,double angle=0) {
        auto& g=c.gates[gate%count];auto f=g.forward;
        return Site(*this,g.center+f.right()*(side*distance)+f*offset,f.right()*(-side*std::cos(angle))-f*std::sin(angle));
    };
    for (int side:{1,-1}) {
        auto b=site(0,side,31);if (b.place(12,6,9.6f)){b.press();break;}
    }
    for (int side:{1,-1}) {
        std::string title=side==1?"GP1":venue.banner;
        float w=side==1?9.f:16.f;auto colour=side==1?ink:venue.colour;
        constexpr int spots[][2]={{33,57},{34,57},{31,57},{33,48},{35,41},{31,32},{34,71}};
        for (auto& trial:spots) {
            auto s=site(0,side,trial[0],trial[1],.927);
            if (!s.place(w+3,1.1f,9.1f)) continue;
            for (int sign:{-1,1}) {
                float x=sign*(w*.5f-.7f);
                s.box(x,0,0,.34f,.34f,6.7f,0x525b59,.16f);
                s.box(x,0,-.21f,.76f,.76f,.73f,0xbdb5a5);s.flag(x,0,8.85f,colour);
            }
            s.box(0,0,2.85f,w,.52f,3.85f,cream);
            s.box(0,.25f,3,w-.3f,.10f,3.55f,colour);
            s.letter(title,.323f,4.73f,(w-1.75f)/(float(title.size())*6-1),0,-.364f,cream);
            s.box(0,-.28f,4.91f,w,.11f,.13f,0x5f7166);
            break;
        }
    }
    for (int x:{-17,17}) {
        auto b=site(0,-1,34,x);
        if (b.place(30.5f,8.3f,8.3f)) b.stand(x<0?venue.colour:ink);
    }
    for (int j=1,stands=0;j<count && stands<5;j++) {
        int gate=j<6?j*count/6:j-5;
        for (int side:{-1,1}) {
            auto b=site(gate,side,32);
            if (b.place(30.5f,8.3f,8.3f)) {b.stand(j%2?venue.colour:ink);stands++;break;}
        }
    }
    int n=int(c.route.size());
    if (n>32 && c.length>40) {
        auto point=[&](int i){return c.route[(i%n+n)%n];};
        auto tangent=[&](int i){return normalise(point(i+12)-point(i-12));};
        int last=-180;
        for (int i=0;i<n;i+=2) {
            double bend=tangent(i-14).cross(tangent(i+14));
            if (std::abs(bend)<.145 || i-last<180) continue;
            last=i;
            int side=bend>0?-1:1;
            for (int distance:{100,50}) {
                int j=i-int(std::round(distance*double(n)/c.length));auto f=tangent(j);
                Site b(*this,point(j)+f.right()*(side*13.8),f*(-.8)-f.right()*(side*.6));
                float base=c.wallGap?2.5f:.25f;
                if (b.place(3.45f,.8f,base+1.15f)) b.sign(std::to_string(distance),cream,3.45f,base,1.12f);
            }
        }
    }
    for (int g=0;g<count;g+=3) for (int side:{-1,1}) {
        int i=(g/3+side+1)%3;
        std::string title=i==0?venue.banner:i==1?"GP1":"DOWNFORCE";
        float w=title.size()>4?19.f:8.f;
        auto b=site(g,side,15.5,-side*9);if (!g && side==1) b.face=b.face*-1;
        if (!b.place(w,3.5f,.1f)) continue;
        ground(b.xy(-w*.5f,-1.75f),b.xy(w*.5f,-1.75f),b.xy(w*.5f,1.75f),b.xy(-w*.5f,1.75f),side<0?ink:venue.colour,.018f);
        b.letter(title,0,.034f,-(w-1.6f)/(float(title.size())*6-1),-.36f,0,cream);
    }
    if (venue.town) for (int g=0;g<count;g++) for (int side:{-1,1}) for (int offset:{-14,0,14}) {
        auto b=site(g,side,34,offset);if (!b.place(12.4f,8.6f,12.5f)) continue;
        int floors=2+int(rng()%2);float roof=floors*2.84f;
        Paint stone=rng()%2?0xe5c693:0xe7dabb;
        b.box(0,0,-.48f,11,7,roof+.48f,stone);
        for (float x:{-4.2f,-2.1f,0.f,2.1f,4.2f}) for (int j=0;j<floors;j++) {
            b.box(x,3.52f,j*2.84f+.82f,.96f,.09f,1.48f,0x354a53,.43f);
            b.box(x,3.56f,j*2.84f+.78f,1.21f,.16f,.11f,cream);
            b.box(x,3.56f,j*2.84f+.85f,.04f,.1f,1.45f,cream);
        }
        for (int direction:{-1,1}) {
            float d=float(direction);
            quad(b.p(-d*6,0,roof+2.4f),b.p(d*6,0,roof+2.4f),b.p(d*6,d*4,roof),b.p(-d*6,d*4,roof),0x9e4833);
        }
        b.box(3,-1,roof,1,1,3,0x864232);
    }
    for (int g=1;g<count;g+=2) for (int span:{17,19,21,23}) {
        auto s=site(g,g%4==1?1:-1,span,6);
        if (!s.place(3.7f,2.3f,2.5f)) continue;
        s.box(0,0,0,3.4f,1.9f,1.08f,venue.colour);
        for (float x:{-1.5f,1.5f}) s.box(x,-.6f,1,.1f,.1f,1.35f,steel);
        s.box(0,0,2.32f,3.52f,2.15f,.11f,ink);s.letter("GP1",.98f,.53f,.13f,0,-.10f,cream);
        break;
    }
}
} // namespace df::graphics::grounds
