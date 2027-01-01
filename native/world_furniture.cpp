#include "world_detail.hpp"
#include "gp_driver.hpp"

#include <cstring>
#include <tuple>

namespace df::graphics {
namespace grounds {
namespace {
// Use the same cast-surface material as the Adelaide concrete. Each
// corner carries a longitudinal half-metre station, face and edge bit.
// The scene and reflection shaders decode these before interpolation.
void slab(Park& park,Vec a,Vec b,Vec c,Vec d,Paint paint,int from,int to,int type) {
    auto normal=components(unit(cross(b-a,d-a)));
    auto col=rgb(paint);
    auto vertex=[&](Vec p,int u,int v) {
        float code=float(16+8*(512+u)+type*2+v);
        park.mesh.push_back({components(p),normal,col,code/(262144.f*1024.f)});
    };
    vertex(a,from,0);vertex(b,to,0);vertex(c,to,1);
    vertex(a,from,0);vertex(c,to,1);vertex(d,from,1);
}
}

void Park::grid(std::shared_ptr<const Circuit> course,int cars) {
    if (c.gates.empty()) return;
    const auto& gate=c.gates.front();
    Pt along=gate.forward,side=along.right(),at=gate.center;
    auto width=[&](int s) {
        double d=0;
        while (d<40 && c.surfaceAt((at+side*(s*d)).x,(at+side*(s*d)).y)==DrivingSurface::road) d+=.2;
        return d;
    };
    double left=width(-1),right=width(1);
    int count=std::max(2,int(std::round((left+right)/.66)));
    double step=(right+left)/count;
    for (int i=0;i<count;i++) for (int j=0;j<2;j++) {
        auto p=at+side*(step*i-left)+along*((j-1)*.65);
        auto d=side*step,f=along*.65;
        ground(p,p+d,p+d+f,p+f,(i+j)%2?0x212624:0xf9f3d4,.016f);
    }
    if ((cars>6 && !c.originalSuzuka()) || c.route.size()<18) return;
    TrackProbe probe;
    probe.circuit=course;
    for (auto p:c.route) probe.route.push_back({p.x,p.y});
    probe.contact=[&](double x,double y,double z) {return c.wheelRoad(x,y,z);};
    if (cars==1 && c.period) cars=6;
    std::vector<drivers::Slot> slots;
    try {slots=drivers::startingGrid(c.nodes(),&probe,cars,c.length,cars==2);}
    catch (const std::invalid_argument&) {return;} // No grid at the unedited start on a short solo loop.
    for (auto slot:slots) {
        Pt axis{std::cos(slot.heading),std::sin(slot.heading)},across=axis.right();
        auto patch=[&](double x,double y,double w,double h) {
            Pt a=Pt{slot.x,slot.y}+axis*x+across*y,b=a+axis*w;
            ground(a,b,b+across*h,a+across*h,0xdfd9c1);
        };
        patch(2.38,-1.17,.12,2.34);patch(.92,-1.17,1.46,.11);patch(.92,1.06,1.46,.11);
    }
}

void Park::banks() {
    std::map<size_t,const CircuitKerb*> parts;
    for (auto& k:c.kerbs) parts.emplace(k.index,&k);
    constexpr float x[]={0,.38f,.67f,1.05f},z[]={.012f,.032f,.032f,.012f};
    for (auto& k:c.kerbs) {
        auto end=[&](int side,int i) {
            auto p=k.point(.76*side,x[i]);
            auto neighbour=parts.find(k.index+side);
            if (neighbour!=parts.end() && neighbour->second->side==k.side) {
                auto e=neighbour->second->point(-.76*side,x[i]);
                if ((e-p).length()<.85) p=(p+e)*.5;
            }
            return road(p,z[i]);
        };
        for (int i=0;i<3;i++) {
            auto a=-k.side,b=k.side;
            if (c.period || c.suzuka()) {
                const int u=int(k.index)*2;
                slab(*this,end(a,i),end(b,i),end(b,i+1),end(a,i+1),k.index%2?red:cream,u+a,u+b,0);
            } else quad(end(a,i),end(b,i),end(b,i+1),end(a,i+1),k.index%2?red:cream);
        }
    }
}
void Park::decks() {
    for (auto& deck:c.decks) {
        auto pos=[&](double x,double y,double z) {return v3(deck.point(x,y),float(deck.elevation(x)+z));};
        double w=deck.halfWidth,d=deck.extent();
        int n=std::max(8,int(std::ceil(d*2)));
        for (int i=0;i<n;i++) {
            double a=d*(2.*i/n-1),b=d*(2.*(i+1)/n-1);
            auto strip=[&](double x,double y,double low,double high,Paint colour) {
                quad(pos(a,x,low),pos(b,x,low),pos(b,y,high),pos(a,y,high),colour,.08f);
            };
            strip(-w,w,0,0,0x595957);strip(w,-w,-deck.depth,-deck.depth,0x655f52);
            for (int side:{-1,1}) {
                double offset=w*side;
                strip(offset,offset,-deck.depth,.012,steel);
                strip(offset-.21*side,offset-.095*side,.012,.012,cream);
                if (i%3==0) {
                    Site post(*this,deck.point(a,offset),deck.forward);
                    post.base=float(deck.elevation(a));
                    post.box(0,0,0,.13f,.13f,1.04f,ink,.2f);
                }
                strip(offset,offset,.44,.63,steel);strip(offset,offset,.85,1.,cream);
            }
        }
        for (int side:{-1,1}) for (int lane:{-1,1}) {
            // Keep the supports behind the lower guardrail, with the
            // whole footing seated in the inclined verge.
            const auto x=side*(c.suzuka()?deck.halfDeck+5.:deck.halfDeck*.94);
            Site foot(*this,deck.point(x,lane*(w-.95)),deck.forward);
            if (double h=deck.elevation(x)-deck.depth-foot.base;h>0) {
                const float embed=c.suzuka()?1.1f:.1f;
                foot.box(0,0,-embed,1.2f,1.2f,float(h)+embed+.02f,0xb7af99);
            }
        }
    }
}

void Park::barriers() {
    struct Edge {Pt n,rail,lip;double reach=0;bool found=false,valid=false;};
    struct Fold {float dy,z;Paint colour;};
    constexpr Fold folds[]={{0,.12f,0x697270},{-.11f,.22f,0xf1ebda},{-.11f,.31f,0xbfc7c0},
        {0,.4f,0x616d68},{-.11f,.50f,0xf1ebda},{-.11f,.59f,0xadb8b2},{0,.68f,0x57645f},
        {-.09f,.78f,0xd5d7c8},{-.09f,.87f,0xe6e5d7},{.09f,.87f,0x66716c},{.09f,.12f,0x818a7d}};
    int n=int(c.route.size());
    const bool japan=c.suzuka() && c.routeElevations.size()==c.route.size();
    std::vector<unsigned char> traced(c.cells.size());
    if (n>10) for (int side:{-1,1}) {
        auto wrap=[&](int i){return (i%n+n)%n;};
        auto chord=[&](int i,int dist){return normalise(c.route[wrap(i+dist)]-c.route[wrap(i-dist)]);};
        std::vector<Edge> edge(n);
        for (int i=0;i<n;i++) {
            auto& s=edge[i];
            s.n=chord(i,6).right()*side;
            // Trace the rail below the crossing from its own layer.
            // Above that rail the bridge already provides both parapets.
            const bool crossing=japan && (c.route[i]-c.decks.front().center).length()<40;
            if (crossing && c.routeElevations[i]>=0 &&
                (c.route[i]-c.decks.front().center).length()<c.decks.front().extent()-3) continue;
            for (double r=0;r<36;r+=.125) {
                auto p=c.route[i]+s.n*r;
                int type=crossing?int(c.surfaceAt(p.x,p.y,c.routeElevations[i])):cell(p);
                // Never smooth a normal across a pit entrance to a far wall.
                // The separate raster pass below still draws the pit barriers.
                if (type==1 && !c.adelaide && c.wallGap && c.designHalfWidth && r>*c.designHalfWidth &&
                    !c.racingSurfaceAt(p.x,p.y)) break;
                if (type!=1 && !s.reach) s.reach=r;
                if (type==2) {
                    s.rail=p+s.n*.2925;s.found=true;break;
                }
            }
        }
        auto smoothed=edge;
        for (int i=0;i<n;i++) {
            auto& s=smoothed[i];
            s.rail={};s.valid=true;
            for (int j=-2;j<=2;j++) {
                auto& b=edge[wrap(i+j)];
                s.rail=s.rail+b.rail*.2;s.valid=s.valid && b.found;
                s.reach=std::max(s.reach,b.reach);
            }
            s.lip=c.route[i]+s.n*(s.reach+.38);
        }
        for (int i=0;i<n;i+=2) {
            auto& p=smoothed[i];auto& q=smoothed[i?i-2:n-1-(n-1)%2];
            auto& a=side>0?q:p;auto& b=side>0?p:q;
            auto between=[&](float x,float y,float z0,float z1,Paint colour,bool kerb=false,float shine=.23f) {
                auto v=[&](const Edge& e,float t0,float z){return road((kerb?e.lip:e.rail)+e.n*t0,z);};
                quad(v(a,x,z0),v(b,x,z0),v(b,y,z1),v(a,y,z1),colour,shine);
            };
            if (p.valid && q.valid && (p.rail-q.rail).length()<7) {
                for (double u=0;u<=1.;u+=.1) {
                    auto f=p.rail+(q.rail-p.rail)*u;
                    for (int y=std::max(0,int(f.y*2)-4);y<=std::min(c.rows-1,int(f.y*2)+4);y++)
                        for (int x=std::max(0,int(f.x*2)-4);x<=std::min(c.columns-1,int(f.x*2)+4);x++) traced[y*c.columns+x]=1;
                }
                Site s(*this,p.rail,p.n*-1);
                if (c.originalSuzuka() && side>0 && (i>=n-282 || i<=226)) continue;
                if (c.wallGap) {
                    if (c.period) {
                        auto v=[&](const Edge& e,float x,float y){return road(e.rail+e.n*x,y);};
                        const bool city=venue.banner=="PHOENIX" || venue.banner=="MONTE CARLO";
                        const bool coloured=city ? ((i%94)<20 || i<80 || i>n-110) && (i%8<4) :
                            (i%30<8 || (i>=2600 && i<2900 && i%12<6));
                        const auto tone=coloured?venue.colour:(city?0xc2beb5:0xe1dccf);
                        int u=i*2+8,w=u-4;
                        if(side>0) std::swap(u,w);
                        slab(*this,v(a,-.28f,0),v(b,-.28f,0),v(b,-.28f,1.12f),v(a,-.28f,1.12f),tone,u,w,1);
                        slab(*this,v(a,-.28f,1.12f),v(b,-.28f,1.12f),v(b,.13f,1.12f),v(a,.13f,1.12f),0xd0cabc,u,w,2);
                    } else {
                        between(-.28f,-.28f,0,1.12f,i%12<6?0xe4ded0:venue.colour);
                        between(-.28f,.13f,1.12f,1.12f,0xd0cabc);
                    }
                    between(.13f,.13f,1.12f,0,0x9c9c91);
                    if (i%4==0) s.box(0,0,1.10f,.055f,.08f,1.42f,steel);
                    for (float z:{1.57f,2.f,2.48f}) between(0,0,z,z+.025f,ink);
                } else {
                    if (i%4==0) {
                        s.box(0,-.19f,-.02f,.16f,.19f,.98f,0x6f7970,.18f);
                        s.box(0,-.19f,.96f,.18f,.2f,.03f,0xded9c8,.2f);
                    }
                    for (size_t k=1;k<std::size(folds);++k) {
                        auto f=folds[k-1],g=folds[k];between(f.dy,g.dy,f.z,g.z,f.colour);
                    }
                }
                // Paint directly onto the smoothed barrier. The four panels
                // in a word share one station axis through a tightening bend.
                if (c.period) {
                    const bool monte=venue.banner=="MONTE CARLO",phoenix=venue.banner=="PHOENIX";
                    const int section=(i+54*int(side>0))/104;
                    const bool plaza=monte || phoenix;
                    const bool main=i<178 || i>n-166;
                    const bool narrow=monte && (i>1488 && i<1884);
                    const bool display=main || (!narrow && (section%4==1 ||
                        (plaza && section%7==3)) && (i%104)>17);
                    if (display && (p.rail-q.rail).length()<3.2) {
                        struct Ad {std::string_view name;Paint colour;};
                        constexpr Ad ads[]={{"GOODYEAR",0x183d80},{"CANON",0xf6f3e8},
                            {"SHELL",0xffffff},{"AGIP",0xffc124},{"ELF",0x153670},
                            {"PIRELLI",0xf2c336},{"BOSCH",cream},{"MARTINI",0x152958}};
                        const int code=(main?(side>0?3:6):section*3)+n%13;
                        Ad ad=ads[code%int(std::size(ads))];
                        if (monte && main) ad=side>0?Ad{"LOEWS",0x114477}:Ad{"CASINO",cream};
                        if (phoenix && main && side>0) ad={"USA",0x193b75};
                        const int layer=artwork(ad.name,ad.colour,15);
                        const float low=c.wallGap?.058f:.12f,high=c.wallGap?1.053f:.87f;
                        const float x=c.wallGap?-.301f:-.209f;
                        const float start=-side*float(i%8)/8.f;
                        const float ua=start+(side>0?.25f:0.f),ub=ua-.25f;
                        auto vertex=[&](const Edge& e,float u,float z,float v) {
                            mesh.push_back({components(road(e.rail+e.n*x,z)),components(v3(e.n*-1)),
                                            {u,v,-1.f-float(layer)},.084f});
                        };
                        vertex(a,ua,low,1);vertex(b,ub,low,1);vertex(b,ub,high,0);
                        vertex(a,ua,low,1);vertex(b,ub,high,0);vertex(a,ua,high,0);
                    }
                }
                if (!c.period && i%74==(side<0?20:54) && (!c.suzuka() || (i>320 && i<n-360))) {
                    auto board=Site(*this,p.rail+p.n*2.2,p.n*-1);
                    if (board.place(15,1.1f,4.6f)) {
                        int j=(i/74+(side>0))%3;
                        board.sign(j==0?venue.banner:j==1?"GP1":"DOWNFORCE",j==1?venue.colour:ink,j==1?6.f:13.f,.82f);
                    }
                }
            }
            if (!c.kerbs.empty() || side*chord(i-14,12).cross(chord(i+14,12))<.145 ||
                (p.lip-q.lip).length()>4) continue;
            bool clear=true;
            for (int m=0;m<7 && clear;m++) for (int j=0;j<13;j++) {
                double u=j/12.;
                if (cell((p.lip+p.n*(.2*m))*(1-u)+(q.lip+q.n*(.2*m))*u)!=0) {clear=false;break;}
            }
            if (clear) {
                unsigned paint=i%4?red:cream;
                between(0,.3f,.018f,.105f,paint,true,0);
                between(.3f,1.05f,.105f,.12f,paint,true,0);
                between(1.05f,1.2f,.12f,.012f,paint,true,0);
            }
        }
    }
    // Painted works, tyre barriers and service roads off the route also
    // have collision cells. Compress uninterrupted horizontal runs.
    for (int y=0;y<c.rows;y++) for (int x=0;x<c.columns;) {
        auto wall=[&](int col){auto i=y*c.columns+col;return c.cells[i]==2 && !traced[i];};
        if (!wall(x)) {x++;continue;}
        int start=x++;
        while (x<c.columns && x-start<14 && wall(x)) x++;
        Site rail(*this,{(start+x)*.25,y*.5+.25},{0,1});
        rail.box(0,0,-.1f,(x-start)*.5f,.5f,1,0x868880,.15f);
        rail.box(0,0,.9f,(x-start)*.5f,.51f,.09f,0xe1dbc7,.18f);
    }
}
} // namespace grounds
void Land::furnish() {
    grounds::Park park{*course,terrain,{},std::mt19937{1968},{},{},0,{},{},{},{}};
    park.carCount=cars;
    const bool detailed=course->period || course->suzuka();
    park.mesh.reserve(detailed?2200000:550000);
    park.grid(course,cars);
    park.banks();park.decks();park.landmarks();
    park.barriers();park.forest();
    if (!detailed) {fixtures.upload(park.mesh);return;}
    if (!park.posters.empty()) park.print(lettering);
    // Split static scenery into spatial cells. Each camera culls against
    // actual 3D bounds (including roofs, distant ridges and flag movement).
    // Keep the full index buffer for the sun and coalesce adjacent ranges.
    struct Batch {
        Vec low{1e8f,1e8f,1e8f},high{-1e8f,-1e8f,-1e8f};
        std::vector<unsigned> indices;
    };
    // Index identical triangle corners before the GPU upload. A pair
    // with different normals or material coordinates remains separate.
    // Face size orders the batches so distant spectators keep their
    // silhouette without drawing individually subpixel shoes and caps.
    std::map<std::tuple<int,int,int>,Batch> tiles;
    std::size_t cursor=0;
    const auto total=park.mesh.size();
    for (std::size_t i=0;i+2<total;) {
        const auto* v=park.mesh.data()+i;
        const bool pair=i+5<total && !std::memcmp(v,v+3,sizeof(Vertex)) &&
                        !std::memcmp(v+2,v+4,sizeof(Vertex));
        auto low=asVec(v[0].position),high=low;
        auto append=[&](int j) {
            const auto [x,y,z]=v[j].position;
            low={std::min(low.x,x),std::min(low.y,y),std::min(low.z,z)};
            high={std::max(high.x,x),std::max(high.y,y),std::max(high.z,z)};
        };
        append(1);append(2);
        if (pair)append(5);
        const auto p=(low+high)*.5f,delta=high-low;
        const auto d=delta.dot(delta);
        const int horizon=d<.118f?140:d<.55f?286:d<3.5f?580:0;
        auto& tile=tiles[{horizon,int(std::floor(p.x/65)),int(std::floor(p.y/65))}];
        auto& a=tile.low; auto& b=tile.high;
        a={std::min(a.x,low.x),std::min(a.y,low.y),std::min(a.z,low.z)};
        b={std::max(b.x,high.x),std::max(b.y,high.y),std::max(b.z,high.z)};
        const unsigned first=unsigned(cursor);
        for(int j=0;j<3;++j) {
            tile.indices.push_back(unsigned(cursor));
            if(cursor!=i+j)park.mesh[cursor]=v[j];
            ++cursor;
        }
        if(pair) {
            tile.indices.push_back(first);
            tile.indices.push_back(first+2);
            tile.indices.push_back(first+3);
            park.mesh[cursor++]=v[5];
        }
        i+=pair?6:3;
    }
    park.mesh.resize(cursor);
    std::vector<unsigned> order;
    order.reserve(total);
    for (auto& [at,tile]:tiles) {
        const auto span=tile.high-tile.low;
        sectors.push_back({(tile.high+tile.low)*.5f,.5f*std::sqrt(span.dot(span))+2,
                           int(order.size()),int(tile.indices.size()),float(std::get<0>(at))});
        order.insert(order.end(),tile.indices.begin(),tile.indices.end());
    }
    fixtures.upload(park.mesh,false,order);
}
namespace {
void drawRegions(const Camera& cam,const Geometry& mesh,std::span<const Land::Sector> sectors){
    if (sectors.empty()) {mesh.draw();return;}
    BindVertexArray(mesh.vao);
    int start=0,count=0;
    auto draw=[&] {
        if (count) glDrawElements(GL_TRIANGLES,count,GL_UNSIGNED_INT,
            reinterpret_cast<const void*>(std::size_t(start)*sizeof(unsigned)));
        count=0;
    };
    for (const auto& tile:sectors) {
        if (!cam.sphere(tile.center,tile.radius) || (tile.range>0 && cam.distance(tile.center)>tile.range+tile.radius)) {
            draw();continue;
        }
        if (!count) start=tile.start;
        count+=tile.count;
    }
    draw();
}
}

void Land::drawFixtures(const Camera& cam) const {
    if (lettering.id) lettering.bind(7);
    drawRegions(cam,fixtures,sectors);
}
void Land::drawGround(const Camera& cam) const {
    drawRegions(cam,floor,groundTiles);
}
} // namespace df::graphics
