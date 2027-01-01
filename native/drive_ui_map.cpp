#include "gl.hpp"
#include "drive_ui_internal.hpp"
#include "random_stream.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui::driving {
namespace {
constexpr Colour mapField=0x26392c;
constexpr char vertex[]=R"glsl(#version 330 core
uniform vec2 worldMid;
uniform vec2 across;
uniform vec2 down;
out vec2 world;
void main() {
    vec2 p=vec2((gl_VertexID & 1)*2-1,1-(gl_VertexID/2)*2);
    world=worldMid+p.x*across-p.y*down;
    gl_Position=vec4(p,0,1);
})glsl";
constexpr char fragment[]=R"glsl(#version 330 core
in vec2 world;
uniform vec2 extent;
uniform sampler2D cells;
uniform sampler2D adelaide;
uniform bool street;
out vec4 colour;
float noise(vec2 p) {
    return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);
}
int surface(vec2 p) {
    if (any(lessThan(p,vec2(0))) || any(greaterThanEqual(p,extent))) return 0;
    return int(texture(cells,p/extent).r*255.0+.5);
}
void main() {
    int kind=surface(world);
    float grain=noise(floor(world*8.0));
    float stripe=mod(floor((world.y*2.+floor(world.x*2./3.))/24.),2.);
    vec3 turf=vec3(.424,.525,.286)+vec3(.020)*stripe;
    vec3 c=turf*(.93+.14*grain);
    if (kind==1) {
        bool edge=surface(world+vec2(.48,0))!=1 || surface(world-vec2(.48,0))!=1 ||
                  surface(world+vec2(0,.48))!=1 || surface(world-vec2(0,.48))!=1;
        c=edge?vec3(.88,.85,.73):vec3(.39,.385,.36)*(.95+.12*grain);
    } else if (kind==2) {
        c=surface(world-vec2(0,.50))==2?vec3(.35,.34,.30):vec3(.70,.68,.61);
    }
    if (street && kind!=2) c=texture(adelaide,world/extent).rgb;
    colour=vec4(c,1);
})glsl";

struct MapView {
    Box area;
    CircuitPoint centre,side,down;
    double scale;
    Point point(CircuitPoint p) const {
        const auto d=p-centre;
        return {area.cx()+float(scale*d.dot(side)),area.cy()+float(scale*d.dot(down))};
    }
};

struct Stand {
    CircuitPoint at,along,behind;
    struct Spectator {double x,y;Colour coat,hat;};
    std::vector<Spectator> crowd;
};

struct Tree {
    CircuitPoint at;
    float radius;
    int tint;
    std::array<float,11> lobes;
    std::array<CircuitPoint,13> brush;
};

struct AdelaideDetails {
    enum Style { pit,corporate,gold,silver,bronze,chicane,upgrade };
    struct Shape {std::array<CircuitPoint,4> points;Colour colour;};
    struct Spectator {CircuitPoint position;Colour shirt,hat;};
    struct Section {
        CircuitPoint position;
        std::vector<Shape> paint;
        std::vector<Spectator> crowd;
        std::vector<Shape> roof;
    };
    std::vector<Section> sections;
    Section paddock;

    explicit AdelaideDetails(const Circuit& c) {
        if (!c.adelaide || c.baseRoute().size()<3600) return;
        const auto route=c.baseRoute();
        const int n=int(route.size());
        auto station=[&](int i){return (i+n)%n;};
        auto normal=[&](int i) {
            const auto v=route[station(i+1)]-route[station(i-1)];
            return v.right()*(1/std::max(.001,v.length()));
        };
        struct Survey {std::string_view name;int station;double offset;int width,rows;Style style;};
        constexpr Survey stands[]{
            {"Pit entry",-248,-25,46,12,gold},{"Pit AA-B",-198,-25,49,14,pit},{"Pit C-D",-148,-25,49,14,pit},
            {"Pit E-F",-98,-25,49,14,pit},{"Pit G-H",-48,-25,49,14,pit},{"Pit J-K",2,-25,49,14,pit},
            {"Pit L-M",52,-25,49,14,pit},{"Pit N-P",102,-25,49,14,pit},{"Pit Q",152,-25,42,12,gold},
            {"Pit exit",113,26,44,8,corporate},{"Chicane A-B",166,25,46,12,chicane},{"Chicane entry",222,-28,26,8,corporate},
            {"Chicane outside",257,-26,48,8,corporate},{"Chicane inside",263,25,48,10,corporate},{"Chicane exit",308,-26,44,8,corporate},
            {"Wakefield 2",328,28,32,10,gold},{"Wakefield east",368,-27,32,8,corporate},{"Wakefield south",416,-25,48,8,corporate},
            {"Wakefield 3",450,25,48,10,gold},{"Wakefield north",510,25,48,8,corporate},{"Wakefield west",560,25,48,8,corporate},
            {"East Terrace",710,29,46,8,corporate},{"Flinders",880,25,48,8,corporate},{"Pirie",1050,25,48,8,corporate},
            {"Bartels",1110,25,46,8,corporate},{"Banana Bend",1200,26,44,8,corporate},{"Grenfell",1260,26,36,8,corporate},
            {"East End",1318,28,38,8,corporate},{"Stag approach",1384,29,48,9,corporate},{"Stag exit",1490,-26,38,10,gold},
            {"Jones A-B",1540,-25,48,10,silver},{"Jones E-F",1630,-25,46,10,silver},{"Jones G-H",1680,-25,48,10,silver},
            {"Malthouse A1-A2",1730,-25,48,11,gold},{"Malthouse A",1775,-26,36,11,gold},{"Brewery Bend",1840,27,32,8,corporate},
            {"Brabham north",1930,-25,48,7,bronze},{"Brabham creek",2000,-25,48,7,bronze},{"Brabham college",2100,-25,48,7,bronze},
            {"Brabham bridge",2160,-25,48,7,bronze},{"Brabham south",2265,-25,48,7,bronze},{"Brabham upgrade",2316,-25,48,9,upgrade},
            {"Brabham silver A",2478,-25,48,10,silver},{"Brabham silver B",2529,-25,48,10,silver},{"Brabham silver C",2580,-25,48,10,silver},
            {"Brabham gold J-K",2630,-25,48,12,gold},{"Brabham gold L-M",2680,-28,34,12,gold},{"Britannia inside",2770,23,26,7,corporate},
            {"Britannia exit",2770,-26,42,8,corporate},{"Wakefield 1",2832,26,44,10,gold},{"Wakefield return",2839,-27,44,8,corporate},
            {"Victoria Park",3012,25,42,8,corporate},{"Paddock",3152,19.7,24,6,corporate},{"Hairpin north",3350,-25,48,11,gold},
            {"Hairpin 1",3400,-25,46,12,gold}
        };
        for (const auto& s:stands) {
            auto side=normal(s.station);
            bank(s.name,route[station(s.station)]+side*s.offset,side*(s.offset<0?1:-1),s.width,s.rows,s.style);
        }
        struct Corner {std::string_view name;double x,y,angle;int width,rows;};
        constexpr Corner corners[]{{"Stag",43,27,79,40,11},{"Britannia approach",1118,594,166,38,11},
            {"Roundabout",1121,650,202,44,12},{"Glen Dix",1105,1138,235,42,11},
            {"Hairpin 2",1060,1155,270,44,12},{"Hairpin exit",1010,1145,295,44,11}};
        for (const auto& s:corners) {
            const auto a=s.angle*std::numbers::pi/180;
            bank(s.name,{s.x,s.y},{std::cos(a),std::sin(a)},s.width,s.rows,gold);
        }
        const auto at=route.front(),side=normal(0);
        paddock.position=at;
        auto block=[&](double a,double b,double u,double v,Colour colour){panel(paddock.paint,at,side,a,b,u,v,colour);};
        constexpr Colour concrete=0x97907f,asphalt=0x676764,mark=0xd6ccad,blue=0x1f4187,roof=0xd7dad2,
            awning=0xf2f1e7,yellow=0xf6bb2e;
        block(-263,-203,24,44,concrete);block(-224,24,54,69,concrete);block(-197,-126,69,91,concrete);
        block(-100,-77,69,82,concrete);block(-244,-203,42,47,concrete);block(26,84,30,36,concrete);
        block(26,32,36,49,concrete);block(-244,31,47,55,asphalt);
        block(-203,26,17.9,47,0x908c81);
        for (int x=-242;x<29;x+=7) block(x,x+2.5,50.9,51.1,mark);
        for (int x=-184;x<18;x+=32) {
            block(x-15,x+15,55,68,0x868275);
            block(x-13,x+13,47.6,47.86,0xdfb75b);block(x-13,x+13,54.4,54.66,0xdfb75b);
            block(x-15,x+15,21.5,30,roof);block(x-15,x+15,21.5,22,blue);
            block(x-14.5,x+1.5,36,44,awning);block(x+6.4,x+9.6,34.5,46,roof);
        }
        block(-212,48,6.90,7.04,yellow);block(-201,30,12.81,13.02,yellow);
        block(-212,48,7.25,8.05,blue);block(-212,48,7.36,7.65,0xa6b6d0);
        block(-295,148,-6.1,-5.84,0xe6e0c7);
        for (int x=-195;x<22;x+=8) {
            block(x,x+.13,13.5,17.4,mark);block(x,x+5,13.5,13.63,mark);block(x+5,x+5.13,13.5,17.4,mark);
        }
    }
    static void panel(std::vector<Shape>& layers,CircuitPoint at,CircuitPoint front,double a,double b,double u,double v,Colour colour) {
        const auto side=front.right()*(-1);
        auto p=[&](double x,double y){return at+side*x+front*y;};
        layers.push_back({{p(a,u),p(b,u),p(b,v),p(a,v)},colour});
    }
    void bank(std::string_view name,CircuitPoint at,CircuitPoint front,double width,int rows,Style style) {
        Section result;result.position=at;
        constexpr double edge=4.8,tread=.96,stairs=2.70;
        const double half=width*.5,rear=edge-rows*tread;
        const double eave=rear+rows*tread*(style==pit?.36:style==corporate?.60:0.);
        const int blocks=int(std::lround(width/16));
        const double span=width/blocks;
        auto paint=[&](double a,double b,double u,double v,Colour colour) {panel(result.paint,at,front,a,b,u,v,colour);};
        auto roof=[&](double a,double b,double u,double v,Colour colour) {panel(result.roof,at,front,a,b,u,v,colour);};
        paint(-half+.6,half+.6,rear+.9,edge+.9,0x3e4437);paint(-half,half,rear,edge,0x333f4b);
        if (style==pit) {paint(-4,4,rear-3,rear,0x717a7c);paint(-3.15,3.15,rear-1.68,rear-1.45,0x434d50);}
        const bool greenFirst=name=="Pit AA-B" || name=="Pit E-F" || name=="Pit J-K" || name=="Pit N-P";
        auto gallery=[&](int i){return (i%2==0)==greenFirst?0x208750u:0xe5ae28u;};
        constexpr Colour colours[]{0,0x325e75,0xebb831,0x81949c,0xac7858,0x2673b2,0x50426d};
        constexpr Colour shirts[]{0xf7f3df,0xf7f3df,0xece7c9,0xf84028,0xffad18,0x2ca59b,0x2673c5,0x283d6e,0x82b6ea,0xff8175};
        constexpr Colour hats[]{0xf7f3df,0xf7f3df,0xf7f3df,0xf7f3df,0x22418d,0xd63323,0x332b26,0xd5af76};
        RandomStream rng(name);
        for (int row=0;row<rows;++row) {
            const double y=edge-tread*row;
            if (y<=eave) break;
            paint(-half,half,y-tread+.14,y,0x909797);
            for (int bay=0;bay<blocks;++bay) {
                const double mid=(bay+.5)*span-half,reach=(span-1.3)*.5;
                const auto seat=style==pit?gallery(bay):style==gold && row%4==0?0x256343u:colours[style];
                paint(mid-reach,mid+reach,y-.88,y-.24,seat);
                const int count=int((span-1.3)/.76);
                for (int j=0;j<count;++j) {
                    if (rng.unit()<.04) continue;
                    const auto x=mid+(j-(count-1)*.5)*.76+rng.uniform(-.07,.07),z=y-.61+rng.uniform(-.09,.09);
                    result.crowd.push_back({at-front.right()*x+front*z,shirts[rng.below(10)],hats[rng.below(8)]});
                }
            }
        }
        for (int i=0;i<=blocks;++i) {
            const double x=i*span-half;
            paint(x-.065,x+.065,rear,edge,0xf2f0e2);
            if (i && i<blocks) {
                paint(x-.6,x+.6,edge,edge+stairs,0xe4e2d0);
                for (int j=0;j<9;++j) paint(x-.5,x+.5,edge+j*stairs/9,edge+j*stairs/9+.14,0x4b5760);
            }
        }
        paint(-half,half,edge-.11,edge+.05,0xd0d2c7);
        if (style==pit) for (int i=0;i<blocks;++i) {
            const double a=i*span-half,b=a+span,ridge=(rear+eave)*.5;
            const auto trim=gallery(i);
            roof(a,b,rear,ridge,trim);roof(a,b,ridge,eave,mix(trim,0x3e4437,.15f));
            roof(a,b,ridge-.07,ridge+.07,mix(trim,0xf5f3e6,.18f));
            for (int j=1;j<8;++j) roof(a+j*span/8,a+j*span/8+.06,rear,eave,mix(trim,0x3e4437,.18f));
        }
        if (style==corporate) for (int i=0;i<2*blocks;++i) {
            const double a=i*span*.5-half,b=a+span*.5;
            roof(a,b,rear-.28,eave,0xfaf8eb);roof(a,b,(rear+eave)*.5,eave,0xd4d9d8);
            roof(a,a+.10,rear-.28,eave,0xa4b0b1);
        }
        sections.push_back(std::move(result));
    }
    void draw(Board& b,const MapView& view) const {
        auto blocks=[&](const std::vector<Shape>& paint) {
            for (const auto& s:paint) b.polygon({view.point(s.points[0]),view.point(s.points[1]),view.point(s.points[2]),view.point(s.points[3])},s.colour);
        };
        blocks(paddock.paint);
        const float reach=58*float(view.scale);
        const auto visible=Box{view.area.x-reach,view.area.y-reach,view.area.w+2*reach,view.area.h+2*reach};
        for (const auto& stand:sections) if (visible.contains(view.point(stand.position))) {
            blocks(stand.paint);
            const float radius=float(view.scale)*.29f;
            if (radius>.38f) for (const auto& seat:stand.crowd) {
                const auto at=view.point(seat.position);
                if (!view.area.contains(at)) continue;
                b.ellipse(at,radius,radius,seat.shirt,1,7);
                b.ellipse(at,radius*.52f,radius*.52f,seat.hat,1,6);
            }
            blocks(stand.roof);
        }
    }
};

struct Scenery {
    std::vector<Stand> stands;
    std::vector<Tree> trees;
    std::vector<SkidMark> rubber;
    explicit Scenery(const Circuit& c) {
        addRubber(c);
        if (c.adelaide) return;
        RandomStream rng(1967);
        const auto surface=[&](CircuitPoint p) {return c.surfaceAt(p.x,p.y);};
        auto sample=[&]{return std::pair{int(rng.below(unsigned(c.columns))),int(rng.below(unsigned(c.rows)))};};
        // Match the historical decoration stream. Grass strokes consume a
        // palette pick before the same generator is used for woodland.
        for (size_t i=0;i<std::min<std::size_t>(25'000,c.cells.size()/30);++i) {
            const auto [x,y]=sample();
            if (c.cells[size_t(y)*c.columns+x]==0 && !c.wallGap) rng.below(3);
        }
        for (size_t i=0;i<std::min<std::size_t>(1800,c.cells.size()/650);++i) {
            const auto [x,y]=sample();
            const int r=5+int(rng.below(10)),d=r+10;
            bool clear=true;
            for (int yy=std::max(0,y-d);clear && yy<std::min(c.rows,y+d);++yy) {
                const auto row=c.cells.begin()+size_t(yy)*c.columns;
                clear=std::all_of(row+std::max(0,x-d),row+std::min(c.columns,x+d),[](auto cell){return cell==0;});
            }
            if (!clear) continue;
            Tree tree{{x*.5,y*.5},r*.5f,int(rng.below(3)),{}, {}};
            for (auto& lobe:tree.lobes) lobe=float(rng.uniform(.30,.49));
            for (auto& dot:tree.brush) dot={rng.uniform(-.68,.27),rng.uniform(-.62,.27)};
            trees.push_back(tree);
        }
        for (const auto& gate:c.gates) {
            const auto p=gate.center,axis=gate.forward;
            if (surface(p-axis*22)!=DrivingSurface::road || surface(p+axis*22)!=DrivingSurface::road) continue;
            for (const int sign:{-1,1}) {
                if (&gate!=&c.gates.front() && rng.unit()>.29) continue;
                const auto side=axis.right()*sign;
                int d=3;
                while (d<39 && surface(p+side*d)!=DrivingSurface::barrier) ++d;
                if (d==39) continue;
                const auto position=p+side*(d+4);
                bool clear=true;
                for (int x=-24;x<=24;x+=2) for (int y=0;y<=10;y+=2) {
                    const auto site=position+axis*x+side*y;
                    clear&=site.x>0 && site.y>0 && site.x<c.width && site.y<c.height && surface(site)==DrivingSurface::runoff;
                }
                if (!clear) continue;
                Stand stand{position,axis*sign,side,{}};
                constexpr Colour coats[]{0x9b3826,0x263e4b,0xe8d4a3,0xeeecd8,0xb18741,0x5e6d71,0x3c4e33,0x2f3130};
                for (int y=0;y<8;++y) for (int x=0;x<51;++x) {
                    if (x%13==0 || rng.unit()<.19) continue;
                    const double sx=-23.4+x*.91+rng.unit()*.13,sy=y+.65+rng.unit()*.2;
                    stand.crowd.push_back({sx,sy,coats[rng.below(8)],coats[2+rng.below(6)]});
                }
                stands.push_back(std::move(stand));
            }
        }
    }
    void addRubber(const Circuit& c) {
        const int count=int(c.route.size());
        auto wrap=[count](int i){return (i+count)%count;};
        std::vector<CircuitPoint> road(count),heading(count),racingLine(count);
        std::vector<double> load(count);
        for (int i=0;i<count;++i) for (int j=-6;j<=6;++j) {
            const double weight=.5+.5*std::cos(std::numbers::pi*j/6.);
            road[i]=road[i]+c.route[wrap(i+j)]*(weight/6);
        }
        for (int i=0;i<count;++i) {
            auto v=road[wrap(i+1)]-road[wrap(i-1)];
            heading[i]=v*(1/std::max(.001,v.length()));
        }
        for (int i=0;i<count;++i) {
            const auto normal=heading[i].right();
            const auto bend=normal.dot(heading[wrap(i+9)]-heading[wrap(i-9)]);
            load[i]=std::min(1.,std::abs(bend)*1.7);
            racingLine[i]=road[i]+normal*(1.8*std::clamp(bend,-.85,.85));
        }
        for (double side:{-.78,.78}) for (int i=0;i<count;++i) {
            const auto k=wrap(i+1);
            if (std::ranges::any_of(c.decks,[&](const auto& deck) {
                const auto [along,across]=deck.local(road[i].x,road[i].y);
                return std::abs(along)<=deck.extent()+1 && std::abs(across)<=deck.halfWidth+1 &&
                       c.routeElevations[i]>=deck.elevation(along)/2;
            })) continue;
            const auto a=racingLine[i]+heading[i].right()*side,z=racingLine[k]+heading[k].right()*side;
            if (c.surfaceAt(a.x,a.y)==DrivingSurface::road && c.surfaceAt(z.x,z.y)==DrivingSurface::road)
                rubber.push_back({a,z,.34f,float((34+42*load[i])/255.)});
        }
    }
    void draw(Board& b,const MapView& v) const {
        const auto bounds=Box{v.area.x-80,v.area.y-80,v.area.w+160,v.area.h+160};
        constexpr Colour leaves[][3]{{0x27412c,0x3a5a2f,0x5a7838},{0x24402e,0x34563b,0x4c7046},{0x3a4b28,0x566b30,0x7c8943}};
        for (const auto& t:trees) {
            const float r=t.radius*float(v.scale);
            const auto p=v.point(t.at);
            if (!bounds.contains(p)) continue;
            int edges=r<15?10:22;
            auto at=[&](double x,double y){return v.point(t.at+CircuitPoint{x,y}*t.radius);};
            b.ellipse(at(.48,.65),r*1.03f,r*1.03f,0x455835,1,edges);
            auto& palette=leaves[t.tint];
            b.ellipse(p,r*.82f,r*.82f,palette[0],1,edges);
            for (int i=0;i<int(t.lobes.size());++i) {
                const double dx=.62*std::cos(i*2.4),dy=.62*std::sin(i*2.4);
                const float size=r*t.lobes[i];
                b.ellipse(at(dx,dy),size,size,palette[0],1,edges);
                b.ellipse(at(dx-.07,dy-.10),size*.85f,size*.85f,palette[1],1,edges);
                if (dx+dy<.3) b.ellipse(at(dx-.14,dy-.14),size*.56f,size*.56f,palette[2],1,edges);
            }
            b.ellipse(at(-.06,-.08),r*.42f,r*.42f,palette[1],1,edges);
            if (r>5) for (size_t i=0;i<t.brush.size();++i) {
                const auto dot=t.brush[i];
                b.ellipse(at(dot.x,dot.y),r*.095f,r*.095f,palette[i%4?2:0],1,6);
            }
        }
        for (const auto& s:stands) {
            if (!bounds.contains(v.point(s.at))) continue;
            auto at=[&](double x,double y){return v.point(s.at+s.along*x+s.behind*y);};
            auto rect=[&](double x,double y,double w,double h,Colour colour) {
                b.polygon({at(x,y),at(x+w,y),at(x+w,y+h),at(x,y+h)},colour);
            };
            rect(-23,1,48,10,0x455335);rect(-24,0,48,10,0xa19777);rect(-23.8,.1,47.6,8.8,0x544d3f);
            for (int y=0;y<8;++y) rect(-23.7,y+.5,47.4,.34,0xa29374);
            for (const auto& person:s.crowd) {
                const auto x=person.x,y=person.y;
                const float scale=float(v.scale);
                b.ellipse(at(x+.14,y+.16),.44f*scale,.44f*scale,0x303229,1,8);
                b.ellipse(at(x,y),.40f*scale,.40f*scale,person.coat,1,8);
                b.ellipse(at(x,y-.07),.23f*scale,.23f*scale,person.hat,1,7);
            }
            for (int j=0;j<4;++j) {
                const auto colour=j%2?0x1c484a:0xa63720;
                const auto x=-23.8+12*j;
                rect(x,-1.4,11.55,1.65,colour);
                rect(x,8,11.55,1.55,colour);
                rect(x,-1.4,.32,1.65,card);
                for (int k=0;k<5;++k) rect(x+1.2+k*.65,8,.25,1.55,card);
                if (v.scale>6) {
                    constexpr std::pair<char,std::array<unsigned,5>> glyphs[]{
                        {'G',{15,16,19,17,15}},{'P',{30,17,30,16,16}},{'1',{4,12,4,4,14}},
                        {'D',{30,17,17,17,30}},{'O',{14,17,17,17,14}},{'W',{17,17,21,21,10}},
                        {'N',{17,25,21,19,17}},{'F',{31,16,30,16,16}},{'R',{30,17,30,18,17}},
                        {'C',{15,16,16,16,15}},{'E',{31,16,30,16,31}}
                    };
                    const std::string_view sponsor=j%2?"DOWNFORCE":"GP1";
                    constexpr double pitch=.18;
                    const auto left=x+5.7-(double(sponsor.size())*6-1)*pitch*.5;
                    for (size_t l=0;l<sponsor.size();++l) {
                        const auto g=std::ranges::find_if(glyphs,[&](const auto& glyph){return glyph.first==sponsor[l];});
                        for (int yy=0;yy<5;++yy) for (int xx=0;xx<5;++xx) if (g->second[yy]&(16u>>xx))
                            rect(left+(6*double(l)+xx)*pitch,-1.+yy*pitch,pitch,pitch,card);
                    }
                }
            }
        }
    }
};

void rubber(Board& b,const MapView& v,const auto& marks) {
    for (const auto& mark:marks) {
        const auto a=v.point(mark.a),z=v.point(mark.b);
        if (v.area.contains(a) || v.area.contains(z)) b.rule(a,z,0x1c211f,float(v.scale)*mark.width,mark.opacity);
    }
}

MapView follow(const Race& r,Box area,std::size_t focus,bool carUp,float zoom) {
    const auto& c=r.cars.at(focus);
    const auto heading=CircuitPoint{std::cos(c.heading),std::sin(c.heading)};
    const auto axis=carUp?heading:CircuitPoint{0,-1};
    const auto side=axis.right(),down=axis*(-1);
    const double opening=r.cars.size()==2?std::max(0.,1-r.elapsed/2.):0.;
    double scale=std::max(2.,std::min(20*zoom*(1+.9*opening),44.)/(1+std::min(.9,std::max(0.,c.speed-10.)*.018)));
    scale*=area.w/1280;
    auto centre=CircuitPoint{c.x,c.y}+heading*(std::min(130.,66+std::abs(c.speed)*1.7)/scale);
    if (opening>0) {
        const auto& other=r.cars[1-focus];
        auto gap=CircuitPoint{other.x-c.x,other.y-c.y};
        auto wider=std::min({scale,(area.w-60)/(std::abs(gap.dot(side))+6),(area.h-165)/(std::abs(gap.dot(down))+6)});
        const double blend=opening*opening*(3-2*opening);
        scale=std::lerp(scale,wider,blend);
        const auto grid=CircuitPoint{(c.x+other.x)*.5,(c.y+other.y)*.5}-down*(22/scale);
        centre=centre*(1-blend)+grid*blend;
    }
    return {area,centre,side,down,scale};
}

MapView frame(const Session& s) {
    if (!s.overview) return follow(*s.race,{0,0,1280,768},s.focus,s.carUp,s.zoom);
    auto& c=course(s);
    double scale=std::min(1230./c.width,613./c.height);
    float w=float(c.width*scale),h=float(c.height*scale);
    return {{640-w*.5f,392.5f-h*.5f,w,h},{c.width*.5,c.height*.5},{1,0},{0,1},scale};
}

void markers(Board& b,const Race& race,const Circuit& layout,const MapView& map,std::size_t focus,bool overview,bool showGate) {
    const auto* timer=race.lapTimer(focus);
    const auto gate=timer?timer->nextGate:0;
    if (overview) for (const auto& g:layout.gates) b.rule(map.point(g.a),map.point(g.b),card,1.3f);
    if (overview || (gate && showGate)) {
        const auto& g=layout.gates[gate];
        b.rule(map.point(g.a),map.point(g.b),gold,overview?4.f:2.5f);
    }
    {
        const auto& g=layout.gates.front();
        const bool paintedAdelaide=layout.adelaide && !layout.reverse && layout.route.front()==layout.baseRoute().front();
        auto width=g.b-g.a;
        int cells=std::max(2,int(std::round(width.length()/.65)));
        for (int j=0;j<cells && !paintedAdelaide;++j) {
            auto a=g.a+width*(double(j)/cells),z=g.a+width*(double(j+1)/cells);
            for (int row=0;row<2;++row) {
                auto off=g.forward*(.65*(row-1));
                b.polygon({map.point(a+off),map.point(z+off),map.point(z+off+g.forward*.65),map.point(a+off+g.forward*.65)},
                          (j+row)%2?card:dark);
            }
        }
        if (paintedAdelaide) b.rule(map.point(g.a),map.point(g.b),card,std::max(1.f,float(map.scale*.26)));
        const auto stripes=std::min(3.6,.2*(g.a-g.b).length());
        for (int i=1;i<10;++i) {
            const auto origin=g.center-g.forward*(6.7*i)+g.forward.right()*((i%2?-1:1)*stripes);
            auto point=[&](double x,double y){return origin+g.forward*x+g.forward.right()*y;};
            const std::array corners{point(-1.5,-1.34),point(.65,-1.34),point(.65,1.34),point(-1.5,1.34)};
            if (!std::ranges::all_of(corners,[&](auto p){return layout.surfaceAt(p.x,p.y)==DrivingSurface::road;})) continue;
            for (int j=0;j<3;++j) b.rule(map.point(corners[j]),map.point(corners[j+1]),0xc4c0a7,std::max(.6f,float(map.scale*.10)),.72f);
        }
        for (const auto& curb:layout.kerbs) {
            const auto p=map.point(curb.center);
            if (!map.area.contains(p)) continue;
            b.polygon({map.point(curb.point(-.62,.10)),map.point(curb.point(.62,.10)),
                       map.point(curb.point(.62,.92)),map.point(curb.point(-.62,.92))},curb.index%2?card:red);
        }
    }
    for (std::size_t index=race.cars.size();index--;) {
        const auto i=index==0?focus:index==focus?0:index;
        const auto& c=race.cars[i];
        if (race.waiting(i)) continue;
        if (!overview && race.live()) if (const auto& wheel=race.live()->entries[i].health.lost;wheel && wheel->active(race.elapsed)) {
            auto p=map.point(wheel->position(wheel->age(race.elapsed)));
            const float radius=float(wheel->radius()*map.scale);
            if (map.area.contains(p)) {b.ellipse(p,radius,radius,dark);b.ellipse(p,radius*.40f,radius*.40f,silver);}
        }
        if (i!=focus && (c.finished || c.retired)) continue;
        const auto p=map.point({c.x,c.y});
        if (!map.area.contains(p)) continue;
        const auto second=map.point({c.x+std::cos(c.heading),c.y+std::sin(c.heading)});
        const auto direction=(second-p)*float(1/map.scale);
        if (overview) {
            const Point n{-direction.y,direction.x};
            if (race.cars.size()>2) {
                const float radius=i==focus?12.f:8.f;
                b.ellipse(p,radius+1,radius+1,card);
                b.ellipse(p,radius,radius,i==focus?red:ink);
                b.label(p.x,p.y-5,digits(c.number),10,white,Face::mono,radius*2,Align::centre);
            } else {
                b.ellipse(p,13,13,card);
                b.triangle(p+direction*10,p-direction*8+n*8,p-direction*8-n*8,i==focus?red:orange);
            }
        } else {
            unsigned n=0;
            if (race.live()) if (const auto& wheel=race.live()->entries[i].health.lost) n=1u<<wheel->corner;
            carPlan(b,p,float(map.scale),{c.number,i==focus?teal:red,false,false,false,
                std::atan2(direction.y,direction.x),float(c.steer)*.43f,float(c.rotation[0]),n});
        }
    }
}
}

struct ClassicMap {
    GLuint program=0,vao=0,texture=0;
    Scenery scenery;
    AdelaideDetails streetFurniture;
    std::vector<unsigned char> raster;
    ClassicMap(const Circuit& circuit,bool software):scenery(circuit),streetFurniture(circuit) {
        if (software) return;
        GLint maxSize=0;
        glGetIntegerv(GL_MAX_TEXTURE_SIZE,&maxSize);
        if (maxSize<=0 || circuit.cells.empty()) throw std::runtime_error("No circuit raster for the classic view.");
        const int stride=std::max({1,(circuit.columns+maxSize-1)/maxSize,(circuit.rows+maxSize-1)/maxSize});
        const int columns=(circuit.columns+stride-1)/stride,rows=(circuit.rows+stride-1)/stride;
        std::vector<std::uint8_t> sampled;
        auto cells=std::span(circuit.cells);
        if (stride>1) {
            sampled.resize(size_t(columns)*rows);
            for (int y=0;y<rows;++y) for (int x=0;x<columns;++x) {
                auto& sample=sampled[size_t(y)*columns+x];
                for (int yy=y*stride;yy<std::min((y+1)*stride,circuit.rows);++yy)
                    for (int xx=x*stride;xx<std::min((x+1)*stride,circuit.columns);++xx)
                        sample=std::max(sample,circuit.cells[size_t(yy)*circuit.columns+xx]);
            }
            cells=sampled;
        }
        program=gl::program(vertex,fragment);
        gl::GenVertexArrays(1,&vao);
        glGenTextures(1,&texture);
        glBindTexture(GL_TEXTURE_2D,texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,gl::clampEdge);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,gl::clampEdge);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        glTexImage2D(GL_TEXTURE_2D,0,0x8229,columns,rows,0,GL_RED,GL_UNSIGNED_BYTE,cells.data());
        glPixelStorei(GL_UNPACK_ALIGNMENT,4);
    }
    ~ClassicMap() {
        if (texture) glDeleteTextures(1,&texture);
        if (vao) gl::DeleteVertexArrays(1,&vao);
        if (program) gl::DeleteProgram(program);
    }
    void softwareGround(const Circuit& c,const MapView& map,Board& b) {
        const int w=std::max(1,int(map.area.w/2)),h=std::max(1,int(map.area.h/2));
        raster.resize(4*std::size_t(w)*h);
        constexpr Colour ground[]{0x6e884e,0x64615b,0xa39d8b};
        const auto dx=map.side*(map.area.w/(w*map.scale));
        const auto dy=map.down*(map.area.h/(h*map.scale));
        const auto origin=map.centre+dx*(.5-.5*w)+dy*(.5-.5*h);
        auto sample=[&](CircuitPoint p) {
            if (!(p.x>=0 && p.y>=0 && p.x<c.width && p.y<c.height) || c.cells.empty()) return 0;
            return int(c.cells[std::size_t(p.y*c.cellsPerMetre)*c.columns+std::size_t(p.x*c.cellsPerMetre)]);
        };
        auto pixel=raster.begin();
        for (int y=0;y<h;++y) {
            auto world=origin+dy*y;
            for (int x=0;x<w;++x,world=world+dx) {
                const int cell=sample(world);
                auto colour=ground[std::clamp(cell,0,2)];
                if (cell==1 && (sample(world+CircuitPoint{.44,0})!=1 || sample(world-CircuitPoint{.44,0})!=1 ||
                                sample(world+CircuitPoint{0,.44})!=1 || sample(world-CircuitPoint{0,.44})!=1))
                    colour=0xded8bd;
                if (cell==0 && int(std::floor(world.y/12.+world.x/72.))%2==0) colour=0x748e53;
                *pixel++=static_cast<unsigned char>(colour>>16);
                *pixel++=static_cast<unsigned char>(colour>>8);
                *pixel++=static_cast<unsigned char>(colour);
                *pixel++=255;
            }
        }
        b.picture(map.area,w,h,raster);
    }
    void draw(const Circuit& c,const MapView& map,int width,int height,unsigned street) const {
        const auto screen=Board::viewport(width,height);
        const float sx=screen.w/1280.f,sy=screen.h/768.f;
        glViewport(int(screen.x+map.area.x*sx),int(screen.y+(768-map.area.bottom())*sy),
                   int(map.area.w*sx),int(map.area.h*sy));
        glDisable(GL_DEPTH_TEST);glDisable(GL_BLEND);glDisable(GL_CULL_FACE);
        gl::UseProgram(program);gl::BindVertexArray(vao);
        auto coord=[&](const char* name,CircuitPoint p){gl::Uniform2f(gl::GetUniformLocation(program,name),float(p.x),float(p.y));};
        coord("extent",{c.width,c.height});coord("worldMid",map.centre);
        coord("across",map.side*(map.area.w*.5/map.scale));coord("down",map.down*(map.area.h*.5/map.scale));
        gl::ActiveTexture(gl::texture0);glBindTexture(GL_TEXTURE_2D,texture);
        gl::Uniform1i(gl::GetUniformLocation(program,"cells"),0);
        gl::ActiveTexture(gl::texture0+1);glBindTexture(GL_TEXTURE_2D,street);
        gl::Uniform1i(gl::GetUniformLocation(program,"adelaide"),1);
        gl::Uniform1i(gl::GetUniformLocation(program,"street"),street!=0);
        glDrawArrays(GL_TRIANGLE_STRIP,0,4);
    }
};

void drawClassic(Front& f,Session& s,int width,int height) {
    const auto& c=course(s);
    auto map=frame(s);
    if (!s.map) s.map=std::make_shared<ClassicMap>(c,f.b.software());
    f.b.rect({0,0,1280,768},mapField);
    if (f.b.software()) s.map->softwareGround(c,map,f.b);
    else {
        f.b.end();
        const auto* renderer=engine(f);
        s.map->draw(c,map,width,height,c.adelaide && renderer?renderer->adelaideGroundImage():0u);
        f.b.begin(width,height,false);
    }
    f.b.clip(map.area);
    s.map->scenery.draw(f.b,map);
    s.map->streetFurniture.draw(f.b,map);
    rubber(f.b,map,s.map->scenery.rubber);
    rubber(f.b,map,s.skids);
    markers(f.b,*s.race,c,map,s.focus,s.overview,!s.watchingV10());
    f.b.unclip();
}

void meetingView(Front& f,const Race& race,Box area,std::size_t focus) {
    struct Map {
        std::shared_ptr<const Circuit> circuit;
        std::shared_ptr<ClassicMap> drawing;
    };
    auto& cached=f.state<Map>("software race map");
    const auto& circuit=race.settings().track->circuit;
    if (cached.circuit!=circuit) {
        cached.circuit=circuit;
        cached.drawing=std::make_shared<ClassicMap>(*circuit,true);
    }
    const auto view=follow(race,area,focus,true,1.15f);
    auto& b=f.b;
    cached.drawing->softwareGround(*circuit,view,b);
    b.clip(area);
    cached.drawing->scenery.draw(b,view);
    cached.drawing->streetFurniture.draw(b,view);
    rubber(b,view,cached.drawing->scenery.rubber);
    markers(b,race,*circuit,view,focus,false,false);
    b.unclip();
}
}

namespace df::ui {
void drawSoftwareRace(Front& f,const Race& race,Box area,std::size_t focus) {
    driving::meetingView(f,race,area,focus);
}
}
