#pragma once

#include "coachwork_internal.hpp"

namespace df::adelaide::helmet {
using coachwork::detail::Builder;
using coachwork::detail::circle;
using coachwork::detail::Colour;
using coachwork::detail::pi;
using coachwork::detail::Surface;
using coachwork::detail::Vec;
using coachwork::detail::vec;
using coachwork::Part;
using coachwork::Vertex;

constexpr Colour shell=0x313148, trim=0x171729, band=0xefe9d5, ribbon=0x43cbd9;
constexpr Colour accent=0x8c72d3, washer=0xffc637, rubber=0x0d1117, alloy=0xabb8bd;
struct PrintVertex {
    Vertex vertex;
    double u=0,v=0;
};
using Polygon=std::vector<PrintVertex>;

inline PrintVertex between(const PrintVertex& a,const PrintVertex& b,double t)
{
    PrintVertex result{a.vertex,std::lerp(a.u,b.u,t),std::lerp(a.v,b.v,t)};
    for (std::size_t i=0;i<3;++i) {
        result.vertex.position[i]=std::lerp(a.vertex.position[i],b.vertex.position[i],float(t));
        result.vertex.normal[i]=std::lerp(a.vertex.normal[i],b.vertex.normal[i],float(t));
    }
    return result;
}

template<class Distance> Polygon clip(const Polygon& polygon,Distance distance)
{
    Polygon result;
    if (polygon.empty()) return result;
    auto* previous=&polygon.back();
    double old=distance(*previous);
    for (const auto& point:polygon) {
        const double next=distance(point);
        if ((old<0)!=(next<0)) result.push_back(between(*previous,point,old/(old-next)));
        if (next>=0) result.push_back(point);
        previous=&point;
        old=next;
    }
    return result;
}

inline void finish(std::vector<Vertex>& output,const Polygon& polygon,std::optional<Colour> paint={})
{
    auto add=[&](const PrintVertex& point) {
        auto vertex=point.vertex;
        vertex.normal=vec(vertex.normal).unit().point();
        if (paint) vertex.colour={float(*paint>>16)/255.f,float(*paint>>8&255)/255.f,float(*paint&255)/255.f};
        output.push_back(vertex);
    };
    for (std::size_t i=2;i<polygon.size();++i) {
        const Vec a=vec(polygon[0].vertex.position),b=vec(polygon[i-1].vertex.position),c=vec(polygon[i].vertex.position);
        if ((b-a).cross(c-a).length()<=1e-11) continue;
        add(polygon[0]); add(polygon[i-1]); add(polygon[i]);
    }
}

template<class Measure>
std::vector<Vertex> stripe(std::span<const Vertex> input,Measure measure,
                          std::span<const double> boundaries,std::span<const std::optional<Colour>> colours)
{
    std::vector<Vertex> result;
    const std::size_t bands=colours.size();
    for (std::size_t index=0;index<input.size();index+=3) {
        Polygon triangle;
        for (std::size_t i=index;i<index+3;++i) triangle.push_back({input[i],measure(vec(input[i].position))});
        auto lo=std::min({triangle[0].u,triangle[1].u,triangle[2].u});
        auto hi=std::max({triangle[0].u,triangle[1].u,triangle[2].u});
        for (std::size_t j=0;j<bands;++j) {
            if ((j && hi<=boundaries[j-1]) || (j+1<bands && lo>boundaries[j])) continue;
            auto part=j ? clip(triangle,[&](const auto& p) { return p.u-boundaries[j-1]; }):triangle;
            if (j+1<bands) part=clip(part,[&](const auto& p) { return boundaries[j]-p.u; });
            finish(result,part,colours[j]);
        }
    }
    return result;
}

struct Stroke {
    double left,lean,right,rake,bottom,top;
    Colour colour;
};
using Outline=std::vector<std::array<double,2>>;

inline std::vector<Stroke> word(std::string_view name,double width,double height,Colour colour)
{
    // Cut-corner letter outlines shared by the original Wren suit and helmet.
    const auto paths=[](char glyph) -> std::vector<Outline> {
        switch (glyph) {
        case 'W': return {{{0,0},{3,0},{4,7},{6,2},{8,2},{10,7},{11,0},{14,0},{12,10},{9,10},{7,6},{5,10},{2,10}}};
        case 'R': return {{{0,0},{8,0},{10,2},{10,5},{8,7},{11,10},{7,10},{4,7},{3,7},{3,10},{0,10}},
                          {{3,2},{7,2},{7,5},{3,5}}};
        case 'E': return {{{0,0},{9,0},{9,2},{3,2},{3,4},{8,4},{8,6},{3,6},{3,8},{9,8},{9,10},{0,10}}};
        case 'N': return {{{0,0},{3,0},{7,6},{7,0},{10,0},{10,10},{7,10},{3,4},{3,10},{0,10}}};
        case 'S': return {{{2,0},{10,0},{10,2},{3,2},{3,4},{8,4},{10,6},{10,8},{8,10},{0,10},{0,8},
                           {7,8},{7,6},{2,6},{0,4},{0,2}}};
        case 'I': return {{{0,0},{3,0},{3,10},{0,10}}};
        case 'G': return {{{2,0},{10,0},{10,2},{3,2},{3,8},{7,8},{7,6},{5,6},{5,4},{10,4},{10,10},{2,10},{0,8},{0,2}}};
        case 'M': return {{{0,0},{3,0},{6,5},{9,0},{12,0},{12,10},{9,10},{9,5},{6,9},{3,5},{3,10},{0,10}}};
        case 'A': return {{{4,0},{8,0},{12,10},{9,10},{8,8},{4,8},{3,10},{0,10}},{{6,2},{7.4,6},{4.6,6}}};
        case '0': return {{{2,0},{8,0},{10,2},{10,8},{8,10},{2,10},{0,8},{0,2}},{{3,2},{7,2},{7,8},{3,8}}};
        case '7': return {{{0,0},{10,0},{10,2},{5,10},{1.5,10},{6.5,2},{0,2}}};
        case '%': return {{{0,0},{10,0},{10,2},{4,2},{7.5,5},{4,8},{10,8},{10,10},{0,10},{0,8.6},{4.2,5},{0,1.4}}};
        default: throw std::logic_error("Missing Wren helmet letter outline.");
        }
    };
    std::vector<Stroke> strokes;
    double cursor=0,lo=1e9,hi=-1e9;
    for (const char letter:name) {
        auto outlines=paths(letter);
        std::vector<double> levels;
        double advance=0;
        for (auto& path:outlines) for (auto& [x,y]:path) {
            advance=std::max(x,advance);
            y=10-y;
            x+=cursor+.15*y;
            levels.push_back(y);
        }
        std::ranges::sort(levels);
        levels.erase(std::unique(levels.begin(),levels.end()),levels.end());
        for (std::size_t i=1;i<levels.size();++i) {
            const double bottom=levels[i-1],top=levels[i];
            std::vector<std::array<double,2>> edges;
            for (const auto& path:outlines) for (std::size_t j=0;j<path.size();++j) {
                const auto [x,y]=path[j];
                const auto [u,v]=path[(j+1)%path.size()];
                if (std::min(y,v)>bottom || std::max(y,v)<top) continue;
                const double slope=(u-x)/(v-y);
                edges.push_back({x+slope*(bottom-y),x+slope*(top-y)});
            }
            std::ranges::sort(edges,{},[](const auto& edge) { return edge[0]+edge[1]; });
            for (std::size_t j=1;j<edges.size();j+=2) {
                const auto [a,b]=edges[j-1];
                const auto [c,d]=edges[j];
                lo=std::min({lo,a,b,c,d});
                hi=std::max({hi,a,b,c,d});
                strokes.push_back({a,b,c,d,bottom,top,colour});
            }
        }
        cursor+=advance+1.4;
    }
    for (auto& stroke:strokes) {
        for (auto* x:{&stroke.left,&stroke.lean,&stroke.right,&stroke.rake})
            *x=((*x-lo)/(hi-lo)-.5)*width;
        stroke.bottom=(stroke.bottom/10-.5)*height;
        stroke.top=(stroke.top/10-.5)*height;
    }
    return strokes;
}

template<class Project>
void print(std::vector<Vertex>& output,std::span<const Vertex> input,Project project,std::span<const Stroke> strokes)
{
    for (std::size_t index=0;index<input.size();index+=3) {
        Polygon triangle;
        for (std::size_t j=index;j<index+3;++j) {
            const auto [u,v]=project(vec(input[j].position));
            triangle.push_back({input[j],u,v});
        }
        const auto lo=std::min({triangle[0].u,triangle[1].u,triangle[2].u});
        const auto hi=std::max({triangle[0].u,triangle[1].u,triangle[2].u});
        const auto base=std::min({triangle[0].v,triangle[1].v,triangle[2].v});
        const auto peak=std::max({triangle[0].v,triangle[1].v,triangle[2].v});
        std::vector<Polygon> pieces;
        pieces.push_back(std::move(triangle));
        for (const auto& stroke:strokes) {
            if (hi<=std::min(stroke.left,stroke.lean) || lo>=std::max(stroke.right,stroke.rake) ||
                peak<=stroke.bottom || base>=stroke.top) continue;
            std::vector<Polygon> outside;
            for (auto& piece:pieces) {
                auto cut=[&](auto signedDistance) {
                    auto remainder=clip(piece,[&](const auto& p) { return -signedDistance(p); });
                    if (remainder.size()>=3) outside.push_back(std::move(remainder));
                    piece=clip(piece,signedDistance);
                };
                cut([&](const auto& p) { return p.v-stroke.bottom; });
                cut([&](const auto& p) { return stroke.top-p.v; });
                const double rise=stroke.top-stroke.bottom;
                cut([&](const auto& p) { return p.u-std::lerp(stroke.left,stroke.lean,(p.v-stroke.bottom)/rise); });
                cut([&](const auto& p) { return std::lerp(stroke.right,stroke.rake,(p.v-stroke.bottom)/rise)-p.u; });
                finish(output,piece,stroke.colour);
            }
            pieces=std::move(outside);
        }
        for (const auto& piece:pieces) finish(output,piece);
    }
}

inline void paintCrown(std::vector<Vertex>& out,std::span<const Vertex> crown)
{
    constexpr double boundaries[]={0,3,11,14,20,24,31};
    constexpr std::optional<Colour> colours[]={band,trim,accent,trim,ribbon,trim,band,shell};
    const auto stripes=stripe(crown,[](Vec p) {
        const double t=std::clamp((std::abs((p.x-.027)*1000)-12)/92,0.,1.);
        return std::abs(p.y*1000)-55*t*t*(3-2*t);
    },boundaries,colours);
    std::vector<Vertex> front,rear,temples;
    for (std::size_t i=0;i<stripes.size();i+=3) {
        const double x=(stripes[i].position[0]+stripes[i+1].position[0]+stripes[i+2].position[0])/3-.027;
        auto& group=x>.067 ? front:x<-.067 ? rear:temples;
        group.insert(group.end(),stripes.begin()+i,stripes.begin()+i+3);
    }
    auto wren=word("WREN",88,21,trim);
    wren.push_back({-41,-38,38,41,-19,-14,washer});
    print(out,front,[](Vec p) {return std::array{-p.y*1000,(p.z-.776)*1000-34};},wren);
    auto number=word("07",59,38,trim);
    number.push_back({-29,-26,26,29,-26,-22,washer});
    print(out,rear,[](Vec p) {return std::array{p.y*1000,(p.z-.776)*1000-35};},number);
    constexpr double rings[]={32,34,36,39,42};
    constexpr std::optional<Colour> inks[]={trim,washer,trim,band,trim,std::nullopt};
    const auto badges=stripe(temples,[](Vec p) {
        return std::hypot((p.x-.032)*1000,(p.z-.821)*1000);
    },rings,inks);
    auto sigma=word("%",42,42,ribbon);
    print(out,badges,[](Vec p) {return std::array{std::copysign(1.,p.y)*(p.x-.032)*1000,(p.z-.821)*1000};},sigma);
}

inline void paintChin(std::vector<Vertex>& out,std::span<const Vertex> chin)
{
    std::vector<Vertex> sides,rear;
    for (std::size_t i=0;i<chin.size();i+=3) {
        const auto p=(vec(chin[i].position)+vec(chin[i+1].position)+vec(chin[i+2].position))/3;
        auto& group=p.x<-.078 ? rear:std::abs(p.y)>.060 && std::abs(p.x-.044)<.085 ? sides:out;
        group.insert(group.end(),chin.begin()+i,chin.begin()+i+3);
    }
    auto name=word("SIGMA",73,15,band);
    int i=0;
    for (const auto colour:{accent,ribbon,band}) {
        const double a=42+7*i++;
        name.push_back({a,a+4,a+4.5,a+8.5,-6,6,colour});
    }
    print(out,sides,[](Vec p) {
        const double u=(p.x-.044)*1000;
        return std::array{std::copysign(1.,p.y)*u+9,(p.z-.687)*1000+.115*u};
    },name);
    std::vector<Stroke> squares;
    for (int x=-4;x<4;++x) for (int z=-1;z<=0;++z)
        if ((x+z)%2) squares.push_back({8.*x,8.*x,8.*(x+1),8.*(x+1),8.*z,8.*(z+1),band});
    print(out,rear,[](Vec p) {return std::array{p.y*1000,(p.z-.706)*1000};},squares);
}

inline std::vector<std::array<double,2>> frontRing()
{
    constexpr double degrees[]={-90,-77,-64,-51,-38,-26,-15,-12,-5,0,5,12,15,26,38,51,64,77,90};
    std::vector<std::array<double,2>> ring;
    for (double a:degrees) ring.push_back({std::cos(a*pi/180),std::sin(a*pi/180)});
    return ring;
}

inline Vec glassPoint(double c,double s,double t,double lift)
{
    const double z=.737-.043*c+t*(.026+.066*c)-.010*c*(1-t);
    return {.028+(.152-.2*(z-.743)+lift)*c,(.134+lift-.003*t)*s,z};
}

inline void fit(std::vector<Vertex>& vertices)
{
    for (auto& v:vertices) v.position=(vec(v.position)*.92+Vec{.017,0,.097}).point();
}

inline std::vector<Vertex> visor()
{
    const auto front=frontRing();
    Builder shield(Part::helmet);
    std::vector<Surface> previous;
    constexpr std::array<double,2> rows[]={{.06,.002},{.25,.0035},{.44,.004},{.60,.004},{.75,.003}};
    for (const auto [t,lift]:rows) {
        std::vector<Surface> next;
        for (const auto [c,s]:front)
            next.push_back({glassPoint(c,s,t,lift),Vec{.90*c,s,.48*t-.06}.unit()});
        if (!previous.empty()) for (std::size_t i=1;i<next.size();++i)
            shield.surface(0x5984a3,{previous[i-1],previous[i],next[i],next[i-1]},.105);
        previous=std::move(next);
    }
    auto result=shield.finish().vertices;
    fit(result);
    return result;
}

inline std::vector<Vertex> opaque()
{
    // The seated game's open eye port and chin bar, in DF-89 chassis metres.
    const auto front=frontRing();
    auto ring=front;
    for (std::size_t i=front.size()-2;i>0;--i) ring.push_back({-front[i][0],front[i][1]});
    constexpr struct { double z,x,a,b,drop,slope; Colour colour; } rows[]={
        {.621,.050,.104,.088,.021,-1.80,rubber},{.628,.052,.133,.108,.023,-.86,rubber},
        {.636,.050,.143,.115,.024,-.49,accent},{.641,.049,.150,.119,.025,-.38,trim},
        {.651,.048,.155,.123,.025,-.24,ribbon},{.662,.046,.157,.126,.024,-.15,band},
        {.666,.045,.157,.127,.023,-.05,trim},{.709,.033,.150,.132,.014,.02,shell},
        {.722,.031,.148,.133,.012,.04,trim},{.737,.029,.148,.133,.009,.05,ribbon},
        {.755,.027,.147,.132,.006,.09,band},{.759,.027,.147,.132,.006,.10,trim},
        {.776,.027,.144,.129,.004,.13,shell},
    };
    constexpr std::size_t chinRow=7, openingStart=2, openingStop=17;
    Builder mesh(Part::helmet),chin(Part::helmet),crown(Part::helmet);
    std::vector<Surface> previous;
    for (std::size_t row=0;row<std::size(rows);++row) {
        const auto [z,x,a,b,drop,slope,colour]=rows[row];
        std::vector<Surface> next;
        for (std::size_t i=0;i<ring.size();++i) {
            const auto [c,s]=ring[i];
            const bool port=row==chinRow && i>=openingStart && i<openingStop;
            next.push_back({port ? glassPoint(c,s,0,-.007):Vec{x+a*c,b*s,z-drop*c},
                            Vec{c*b/a,s,slope+(z>=.666 ? .3*std::max(0.,c):0)}.unit()});
        }
        if (previous.empty()) {
            std::vector<Vec> skirt;
            for (auto p=next.rbegin();p!=next.rend();++p) skirt.push_back(p->point);
            mesh.face(rubber,skirt);
        } else for (std::size_t i=0;i<next.size();++i) {
            if (row>chinRow && openingStart<i && i<openingStop) continue;
            const auto j=(i+ring.size()-1)%ring.size();
            auto& outside=row==chinRow ? chin:mesh;
            outside.surface(colour,{previous[j],previous[i],next[i],next[j]},colour==rubber ? .12:.65);
            if (row<chinRow || i==0 || i>=front.size()) continue;
            const auto inside=[&](const auto& r,std::size_t k) {
                return r[k].point-Vec{.004*ring[k][0],.004*ring[k][1],0};
            };
            const Vec a0=inside(previous,j),a1=inside(previous,i),b0=inside(next,j),b1=inside(next,i);
            mesh.face(0x141521,{b0,b1,a1,a0},.05);
            if (row>chinRow && i==openingStart)
                mesh.face(rubber,{previous[i].point,a1,b1,next[i].point},.1);
            if (row>chinRow && i==openingStop)
                mesh.face(rubber,{previous[j].point,next[j].point,b0,a0},.1);
        }
        previous=std::move(next);
    }
    std::vector<std::array<double,2>> seams;
    for (std::size_t i=1;i<front.size();++i) {
        const auto [a,b]=front[i-1];
        const auto [c,d]=front[i];
        seams.push_back({a,b});
        if ((c-a)*(c-a)+(d-b)*(d-b)>.02) seams.push_back({(a+c)/2,(b+d)/2});
    }
    seams.push_back(front.back());
    previous.clear();
    const auto arch=circle(64);
    for (std::size_t i=0;i<=32;++i) {
        const auto [c,s]=arch[i];
        std::vector<Surface> next;
        for (auto [r,y]:seams) {
            if (i>0 && i<32) { const auto len=std::hypot(r,y); r/=len; y/=len; }
            next.push_back({{.027+.144*r*c,.129*y,.776+r*(.114*s-.004*c)},Vec{r*c/.144,y/.129,r*s/.114}.unit()});
        }
        if (!previous.empty()) for (std::size_t j=1;j<next.size();++j) {
            if (j==1) crown.surface(shell,{previous[j-1],previous[j],next[j]},.68);
            else if (j==next.size()-1) crown.surface(shell,{previous[j-1],previous[j],next[j-1]},.68);
            else crown.surface(shell,{previous[j-1],previous[j],next[j],next[j-1]},.68);
        }
        previous=std::move(next);
    }
    constexpr struct { double t,lift; Colour colour; double shine; } seals[]={
        {0,-.009,rubber,.13},{0,0,rubber,.15},{.06,.002,rubber,.16},
        {.75,.003,0x5984a3,.98},{.78,.003,rubber,.25},{.97,.002,trim,.44},
        {1,0,rubber,.17},{1,-.009,rubber,.12},
    };
    for (std::size_t i=1;i<std::size(seals);++i) {
        if (i==3) continue;
        const auto [t,lift,colour,shine]=seals[i];
        const auto at=[](const auto& seam,double fraction,double depth) {
            const auto [c,s]=seam;
            return Surface{glassPoint(c,s,fraction,depth),Vec{.90*c,s,.48*fraction-.06}.unit()};
        };
        const auto old=seals[i-1];
        for (std::size_t j=1;j<front.size();++j)
            mesh.surface(colour,{at(front[j-1],old.t,old.lift),at(front[j],old.t,old.lift),
                                 at(front[j],t,lift),at(front[j-1],t,lift)},shine);
    }
    for (double side:{-1.,1.}) {
        constexpr struct { double r,from,to; Colour colour; int sides; } hinge[]={
            {.020,.128,.139,rubber,12},{.014,.139,.141,washer,10},
            {.009,.141,.143,alloy,10},{.004,.143,.144,rubber,6},
        };
        for (const auto [r,from,to,colour,sides]:hinge)
            mesh.rod({.028,side*from,.750},{.028,side*to,.750},r,colour,sides,.65,true);
        const double c=std::cos(.93),s=side*std::sin(.93);
        const Vec axis{c,s,0},pivot=glassPoint(c,s,.62,.004);
        constexpr struct { double r,from,to; Colour colour; } tearoffPost[]={
            {.0057,-.002,.001,rubber},{.0044,.001,.004,alloy},{.0021,.004,.0045,0x394456},
        };
        for (const auto [r,from,to,colour]:tearoffPost)
            mesh.rod(pivot+axis*from,pivot+axis*to,r,colour,12,.65,true);
        for (const double z:{.648,.661,.674}) {
            const double x=.204-(z-.643)*.365;
            const auto slot=[&](double y,double dz) {return Vec{x-4.6*y*y-.365*dz,side*y,z+dz};};
            for (const auto span:{std::array{.004,.019},std::array{.019,.034}}) {
                const auto [a,b]=span;
                std::array points{slot(a,0),slot(b,0),slot(b,.006),slot(a,.006)};
                if (side<0) std::ranges::reverse(points);
                mesh.face(rubber,points,.08);
            }
        }
    }
    std::vector<Vec> last;
    const auto opening=circle(64);
    constexpr struct { double width,height,depth; Colour colour; } padding[]={
        {.071,.039,-.021,rubber},{.067,.038,.001,rubber},{.068,.039,.009,0x262534},
        {.072,.042,.014,0x363648},{.078,.046,.015,0x292837},{.080,.048,.014,0x10101b},
        {.089,.057,.011,0x232432},{.112,.074,.004,0x181a25},{.111,.079,-.050,rubber},
    };
    for (const auto [width,height,depth,colour]:padding) {
        std::vector<Vec> next;
        for (const auto [c,s]:opening) {
            const double y=s/std::pow(std::max(.001,std::abs(s)),.33);
            const double z=c/std::pow(std::max(.001,std::abs(c)),.33);
            next.push_back({.117-.033*y*y+.016*std::pow(std::max(-z,0.),3)+depth,width*y,.720+height*z});
        }
        if (!last.empty()) for (std::size_t i=0;i<next.size();++i) {
            const auto j=(i+next.size()-1)%next.size();
            mesh.face(colour,{last[j],last[i],next[i],next[j]},.065);
        }
        last=std::move(next);
    }
    auto result=mesh.finish().vertices;
    paintChin(result,chin.finish().vertices);
    paintCrown(result,crown.finish().vertices);
    fit(result);
    return result;
}

} // namespace df::adelaide::helmet
