#include "grid_walk_internal.hpp"
#include "personnel_internal.hpp"

namespace df::adelaide::grid {
namespace {

using personnel::detail::Builder;
using personnel::detail::xyz;
using personnel::detail::tau;
using personnel::detail::pi;

constexpr unsigned ink=0x141C2B,navy=0x122851,canvas=0x29354D,ivory=0xFFF6DE;
constexpr unsigned leather=0x2D3038,seam=0x49546B,metal=0xB2BBC5,sole=0xBAAC92;
constexpr unsigned boardInk=0x10171E,boardWhite=0xFFF9E8,yellow=0xFFCE21,red=0xD92A1F,rim=0xA0A8AC;
constexpr unsigned cloth=0x2263A1,stitch=0x184373,edge=0x10233C,tape=0xFFB52C;
constexpr int sides[]{-1,1};

struct Stroke { double x,y,r,t,shift=0; };

const std::vector<Stroke>& stencil(char letter)
{
    static const std::map<char,std::vector<Stroke>> alphabet{
        {'A',{{0,0,1.4,6,.8},{3.6,0,5,6,-.8},{1.5,4.7,3.5,6},{1.5,1.9,3.5,3.2}}},
        {'C',{{0,0,5,1.3},{0,1.3,1.4,4.7},{0,4.7,5,6}}},
        {'D',{{0,0,1.4,6},{1.4,0,4.3,1.3},{1.4,4.7,4.3,6},{3.6,1.3,5,4.7}}},
        {'E',{{0,0,1.4,6},{1.4,0,5,1.3},{1.4,2.4,4.4,3.6},{1.4,4.7,5,6}}},
        {'F',{{0,0,1.4,6},{1.4,2.4,4.4,3.6},{1.4,4.7,5,6}}},
        {'G',{{0,0,5,1.3},{0,1.3,1.4,4.7},{0,4.7,5,6},{3.6,1.3,5,3.3},{2.4,2.4,3.6,3.3}}},
        {'H',{{0,0,1.4,6},{3.6,0,5,6},{1.4,2.4,3.6,3.6}}},
        {'I',{{1.55,0,3.45,6}}}, {'L',{{0,0,5,1.3},{0,1.3,1.5,6}}},
        {'M',{{0,0,1.3,6},{3.7,0,5,6},{2,1.8,3,6,-1},{2,1.8,3,6,1}}},
        {'N',{{0,0,1.4,6},{3.6,0,5,6},{3.6,0,4.8,6,-3.4}}},
        {'O',{{0,0,5,1.3},{0,1.3,1.4,4.7},{0,4.7,5,6},{3.6,1.3,5,4.7}}},
        {'P',{{0,0,1.4,6},{1.4,4.7,5,6},{3.6,3.3,5,4.7},{1.4,2,5,3.3}}},
        {'R',{{0,0,1.4,6},{1.4,4.7,5,6},{3.6,3.5,5,4.7},{1.4,2.2,5,3.5},{3.6,0,5.1,2.2,-1.7}}},
        {'S',{{0,0,5,1.3},{3.6,1.3,5,2.4},{0,2.4,5,3.6},{0,3.6,1.4,4.7},{0,4.7,5,6}}},
        {'T',{{0,4.7,5,6},{1.75,0,3.25,4.7}}},
        {'U',{{0,0,5,1.3},{0,1.3,1.4,6},{3.6,1.3,5,6}}},
        {'V',{{1.7,0,3.2,6,-1.8},{1.8,0,3.3,6,1.8}}},
        {'W',{{0,0,1.3,6},{3.7,0,5,6},{1,0,2,4,1},{3,0,4,4,-1}}},
    };
    return alphabet.at(letter);
}

void facing(Builder& mesh,unsigned paint,int side,std::array<Vec,4> points,float shine=.08f)
{
    if (graphics::cross(points[1]-points[0],points[2]-points[0]).y*side<0)
        std::ranges::reverse(points);
    mesh.face(paint,points,shine);
}

void label(Builder& mesh,std::string_view text,Vec centre,Vec width,Vec height,int side,unsigned paint,double slant=0)
{
    int full=-1;
    for (const char c:text) full+=c=='I'?3:6;
    int pos=0;
    for (const char c:text) {
        const int advance=c=='I'?3:6;
        const auto map=[&](double x,double y) {
            return centre+width*float((x+pos+(advance-6)*.5+slant*(y-3))/full-.5)+height*float(y/6-.5);
        };
        for (const auto& s:stencil(c))
            facing(mesh,paint,side,{map(s.x,s.y),map(s.r,s.y),map(s.r+s.shift,s.t),map(s.x+s.shift,s.t)},.15f);
        pos+=advance;
    }
}

Builder boardMesh(bool stalled)
{
    Builder mesh;
    mesh.box({},xyz(.842,.026,.51),boardInk);
    for (int s:sides) {
        mesh.box(xyz(0,0,s*.25),xyz(.843,.039,.012),rim);
        mesh.box(xyz(s*.416,0),xyz(.012,.039,.489),rim);
        for (double z:{-.219,.219})
            mesh.rod(xyz(.389*s,-.021,z),xyz(.389*s,.021,z),.008,rim);
        const int sx=stalled?s:1,sz=stalled?1:s;
        const auto print=[&](unsigned paint,std::array<std::array<double,2>,4> corners,double y=.018) {
            std::array<Vec,4> points;
            for (std::size_t i=0;i<points.size();++i) points[i]=xyz(sx*corners[i][0],s*y,sz*corners[i][1]);
            facing(mesh,paint,s,points);
        };
        const auto bar=[&](double x,double z,double w,double h,unsigned colour,double y=.018) {
            const double a=w/2,b=h/2;
            print(colour,{{{x-a,z-b},{x+a,z-b},{x+a,z+b},{x-a,z+b}}},y);
        };
        const auto write=[&](std::string_view word,double x,double z,double w,double h,unsigned colour) {
            label(mesh,word,xyz(sx*x,s*.020,sz*z),xyz(sx*w,0),xyz(0,0,sz*h),s,colour);
        };
        if (stalled) {
            bar(0,.115,.818,.256,red,.016);
            bar(0,-.128,.818,.230,yellow,.016);
            write("START",0,.116,.566,.17,boardWhite);
            write("DELA",-.155,-.125,.394,.154,boardInk);
            write("ED",.258,-.125,.188,.154,boardInk);
            for (int dir:sides)
                print(boardInk,{{{.103,-.106},{.103+dir*.021,-.048},{.103+dir*.045,-.048},{.103+dir*.011,-.141}}});
            bar(.103,-.156,.024,.092,boardInk);
            continue;
        }
        const unsigned colour=s>0?boardWhite:boardInk;
        bar(0,0,.818,.486,s>0?boardInk:yellow,.016);
        bar(.267,-.125,.229,.144,s>0?yellow:boardInk);
        write("SEC",.267,-.125,.195,.094,s>0?boardInk:boardWhite);
        const double places[]{-.258,-.001};
        const std::string_view digits=s>0?"30":"15";
        for (int i=0;i<2;++i) {
            const double x=places[i];
            const char digit=digits[i];
            if (digit=='1') {
                bar(x,0,.067,.384,colour);
                bar(x,-.161,.189,.062,colour);
                print(colour,{{{x-.0335,.111},{x-.094,.063},{x-.094,.138},{x-.0335,.192}}});
                continue;
            }
            for (double z:{-.161,.161}) bar(x,z,.209,.062,colour);
            if (digit!='0') bar(x,0,.209,.062,colour);
            for (int k:sides) {
                if (digit=='0') bar(x+.0735*k,0,.062,.26,colour);
                else bar(x+(digit=='5' && k>0?-.0735:.0735),.0805*k,.062,.099,colour);
            }
        }
    }
    return mesh;
}

Builder handles()
{
    Builder m;
    for (int s:sides) {
        const double x=.497*s;
        m.rod(xyz(x,0),xyz(.41*s,0),.013,rim,10);
        m.rod(xyz(.422*s,0),xyz(.446*s,0),.028,boardInk,10);
        m.rod(xyz(x,0,-.108),xyz(x,0,.108),.021,rim,10);
        m.rod(xyz(x,0,-.088),xyz(x,0,.088),.024,boardInk,10,.12f);
    }
    return m;
}

Builder motor()
{
    Builder m;
    constexpr unsigned scarlet=0xD72D1B,chrome=0xD0D4CC,steel=0x566472,black=0x1B1F26;
    struct Section { double y,r; unsigned paint; };
    constexpr Section sections[]{
        {-.760,.052,black},{-.735,.078,steel},{-.710,.078,chrome},{-.702,.081,black},
        {-.686,.081,scarlet},{-.502,.081,black},{-.492,.081,chrome},{-.464,.082,steel},
        {-.427,.059,chrome},{-.406,.059,black},{-.400,.032,steel},{-.355,.032,chrome},
        {-.350,.016,chrome},{-.071,.016,steel},{-.061,.022,black},{-.045,.022,chrome},
        {-.038,.017,steel},{0,.017,steel},
    };
    std::vector<Builder::Ring> rings;
    for (const auto s:sections) {
        auto& ring=rings.emplace_back(Builder::Ring{{},s.paint});
        for (int i=0;i<20;++i) ring.points.push_back(xyz(s.r*std::cos(tau*i/20),s.y,-s.r*std::sin(tau*i/20)));
    }
    m.loft(rings,.28f);
    for (int j=0;j<12;++j) {
        const double c=std::cos(j*tau/12),s=std::sin(j*tau/12);
        m.rod(xyz(.081*c,-.672,.081*s),xyz(.081*c,-.605,.081*s),.005,black);
        m.rod(xyz(.068*c,-.497,.068*s),xyz(.068*c,-.451,.068*s),.006,chrome);
    }
    m.box(xyz(0,-.604,-.104),xyz(.22,.223,.090),black);
    m.box(xyz(0,-.604,-.131),xyz(.223,.227,.012),steel);
    m.box(xyz(0,-.718,-.099),xyz(.139,.008,.038),0xFFBD22);
    for (int side:sides) {
        const double x=side*.174,y=-.61;
        m.rod(xyz(0,y),xyz(x,y),.025,steel);
        m.rod(xyz(x,y,-.014),xyz(x,y,.204),.021,chrome);
        m.rod(xyz(x,y,.048),xyz(x,y,.179),.027,black);
        m.rod(xyz(x,y,.177),xyz(x,y,.193),.031,steel);
        m.rod(xyz(x,y,.201),xyz(x,y,.213),.015,scarlet);
        m.rod(xyz(x*.62,-.50,-.061),xyz(x*.62,-.55),.009,black);
        m.rod(xyz(x*.62,-.55),xyz(x*.82,y),.009,black);
    }
    return m;
}

Builder warmer(bool front,int phase)
{
    const double r=front?.306:.344, half=coachwork::tyreHalfWidth(front,true)+.012, radius=r+.022;
    const double arc=2.23-1.99*phase/56,coil=std::sqrt(.021*.021+.038*(2.23-arc)*r/pi);
    struct Band { double y,h; unsigned paint; };
    const Band weave[]{
        {-half,-.016,edge},{-half,0,tape},{-half+.012,.001,stitch},{-half+.041,.005,tape},
        {-half+.066,.005,cloth},{half-.066,.005,tape},{half-.041,.005,stitch},{half-.012,.001,tape},
        {half,0,edge},{half,-.016,edge},
    };
    Builder mesh;
    const auto section=[&](double angle,double ridge) {
        std::array<Vec,std::size(weave)> out;
        const double c=std::cos(angle),s=std::sin(angle);
        for (std::size_t i=0;i<out.size();++i) {
            const auto band=weave[i];
            out[i]=xyz((radius+band.h+ridge)*s,band.y,(radius+band.h+ridge)*c);
        }
        return out;
    };
    auto previous=section(-arc,0);
    const auto append=[&](double angle,double ridge) {
        const auto current=section(angle,ridge);
        for (std::size_t j=0;j+1<current.size();++j)
            mesh.face(weave[j].paint,{previous[j],current[j],current[j+1],previous[j+1]},.11f);
        previous=current;
    };
    for (int i=-26;i<=26;++i) if (std::abs(i*.092)<arc-.002) append(i*.092,i%2?.008:-.003);
    append(arc,0);

    for (int sign:sides) {
        const double x=sign*(radius+coil)*std::sin(arc),z=(radius+coil)*std::cos(arc);
        mesh.rod(xyz(x,-half,z),xyz(x,half,z),coil,cloth,16,.12f,false);
        for (int s:sides) {
            double y=half*s;
            mesh.rod(xyz(x,y-s*.066,z),xyz(x,y-s*.041,z),coil+.003,tape,16,.12f,false);
            const unsigned layers[]{edge,tape,stitch,edge};
            for (std::size_t i=0;i<std::size(layers);++i) {
                std::array<Vec,16> round;
                const double size=coil*(1-.23*double(i));
                for (int j=0;j<16;++j) round[j]=xyz(x+size*std::cos(tau*j/16),y,z-s*size*std::sin(tau*j/16));
                mesh.face(layers[i],round,.12f);
                y+=.002*s;
            }
        }
    }
    return mesh;
}

struct Profile { unsigned skin,hair; double jaw,nose; bool moustache; int cap,brow=142,part=1; };

Profile face(const Outfit& outfit)
{
    if (outfit.role==Role::chief) return {0xD9986D,0x473026,64,131,true,1};
    if (outfit.role==Role::gun) {
        if (outfit.face==Face::alternate) return {0xA36A49,0x302322,66,125,true,-1};
        return {0xEDB082,0x342223,55,125,false,0};
    }
    if (outfit.face==Face::alternate) return {0xD9A077,0x63412D,65,130,false,0,142,-1};
    if (outfit.face==Face::fresh) return {0xEDAF84,0x80472D,58,125,false,1,144};
    return {0xC98761,0x251A1B,72,125,false,-1,146};
}

void join(Builder& mesh,std::span<const Vec> a,std::span<const Vec> b,unsigned paint,float shine=.08f)
{
    for (std::size_t i=0;i<a.size();++i) {
        const std::size_t j=(i+1)%a.size();
        mesh.face(paint,{a[i],a[j],b[j],b[i]},shine);
    }
}

Builder headMesh(const Outfit& outfit, const Profile& profile)
{
    Builder m;
    const auto [base,accent,brand]=outfit.colours;
    const auto [skin,hair,jaw,nose,beard,cap,brow,part]=profile;
    if (!outfit.detailed) {
        m.ball(xyz(0,.02,.081),xyz(.111,.12,.166),skin,7,5);
        m.ball(xyz(0,0,.179),xyz(.123,.148,.08),ivory,7,4);
        m.box(xyz(0,.125,.146),xyz(.189,.128,.024),base);
        for (int s:sides) m.box(xyz(s*.117,0,.092),xyz(.06,.10,.124),ink);
        return m;
    }
    struct Row { double z,tip,bridge,muzzle,cheek,width,back; };
    const Row rows[]{
        {0,82,81,79,68,36,12},{13,96,95,93,80,jaw-11,-13},{33,92,92,91,78,jaw,-37},
        {51,102,102,98,86,jaw+3,-57},{68,100,100,97,88,72,-78},{76,121,112,102,90,75,-91},
        {85,nose,118,100,93,78,-96},{103,116,104,96,92,81,-99},{121,107,97,91,86,80,-102},
        {140,105,103,101,94,81,-103},{167,98,97,96,88,83,-98},{203,75,74,73,67,72,-80},{225,41,40,38,27,46,-52},
    };
    std::vector<Builder::Ring> rings;
    for (const auto& row:rows) {
        auto& r=rings.emplace_back(Builder::Ring{{},skin});
        const auto p=[&](double x,double y){return xyz(x*.001,y*.001,row.z*.001);};
        const std::array side{p(8,row.bridge),p(18,row.muzzle),p(row.width*.57,row.cheek),
            p(row.width*.87,row.cheek*.68),p(row.width,8),p(row.width*.87,row.back*.61),p(row.width*.55,row.back*.9)};
        r.points.push_back(p(0,row.tip));
        for (auto v:side) r.points.push_back(xyz(-v.x,v.y,v.z));
        r.points.push_back(p(0,row.back));
        r.points.insert(r.points.end(),side.rbegin(),side.rend());
    }
    const auto mm=[](double x,double y,double z) {return xyz(x*.001,y*.001,z*.001);};
    const auto normal=[&](std::size_t row,std::size_t i) {
        const auto& ring=rings[row].points;
        const auto previous=(i+ring.size()-1)%ring.size(),next=(i+1)%ring.size();
        const auto above=std::min(row+1,rings.size()-1),below=row?row-1:0;
        return graphics::unit(graphics::cross(ring[next]-ring[previous],rings[above].points[i]-rings[below].points[i]));
    };
    const auto vertex=[&](std::size_t row,std::size_t i) {
        return graphics::Vertex{graphics::components(rings[row].points[i]),graphics::components(normal(row,i)),
            {float((skin>>16)&255)/255,float((skin>>8)&255)/255,float(skin&255)/255},.08f};
    };
    for (std::size_t row=1;row<rings.size();++row) {
        const auto n=rings[row].points.size();
        for (std::size_t i=0;i<n;++i) {
            const auto j=(i+1)%n;
            const auto a=vertex(row-1,i),b=vertex(row-1,j),c=vertex(row,j),d=vertex(row,i);
            m.data.insert(m.data.end(),{a,b,c,a,c,d});
        }
    }
    std::ranges::reverse(rings.front().points);
    m.face(skin,rings.front().points,.06f);
    m.face(hair,rings.back().points,.06f);
    const auto patch=[&](unsigned colour,std::initializer_list<Vec> pts,double depth=0) {
        for (int s:sides) {
            std::vector<Vec> outside,inside;
            for (auto p:pts) outside.push_back(mm(s*p.x,p.y,p.z));
            if (s<0) std::reverse(outside.begin()+1,outside.end());
            if (depth) {
                for (auto p:outside) inside.push_back(p-mm(0,depth,0));
                join(m,inside,outside,colour,.03f);
            }
            m.face(colour,outside,.03f);
        }
    };
    patch(hair,{{13,96,116},{18,95,123},{36,93,127},{51,86,122},{34,94,112}},7);
    patch(0xF4DCC0,{{16,97,116},{33,95,123},{47,91,121},{32,96,114}},4);
    patch(0x25191A,{{25,98,115},{25,98,122},{36,96,124},{36,96,116}},3);
    patch(hair,{{39,101,float(brow-9)},{10,105,128},{9,107,137},{39,102,float(brow)},{58,88,137}},9);
    patch(0x6A3527,{{6,117,76},{14,112,81},{18,106,77}});
    patch(0x915443,{{0,98,41},{0,104,52},{27,96,45},{13,99,42}},6);
    patch(0x522C24,{{0,105,47},{0,105,52},{21,101,50},{30,96,43}},7);
    if (beard) patch(hair,{{19,104,51},{0,109,52},{0,108,67},{10,107,71},{27,100,63},{38,92,38}},12);

    const auto lock=[&](double x,double y,double z,double w,double d,double h) {
        m.ball(mm(x,y,z),mm(w,d,h),hair,7,4,.08f);
    };
    lock(0,-43,133,94,77,92);
    for (int s:sides) {
        lock(s*43,-77,97,44,45,57);
        lock(s*72,-42,118,27,45,56);
        lock(s*69,43,151,21,29,47);
        lock(s*46,19,182,43,56,38);
        if (!cap) {
            lock(s*70,-37,167,28,60,42);
            lock(s*58,-92,99,25,34,31);
            lock(s*23,-102,89,30,24,25);
        }
    }
    if (!cap) {
        lock(0,10,205,91,94,47);
        for (int i=-2;i<=2;++i) {
            const int level=(i%2!=0?14:0)+i*part*6;
            lock(i*33,78-i*i*5,202+level,36,36,37);
            lock(i*35,-62+i*i*5,198+level,36,48,38);
        }
        lock(55*part,80,181,22,27,34);
    } else {
        lock(0,40,190,80,62,24);
        const bool dark=outfit.face==Face::fresh || (outfit.role==Role::gun && outfit.face==Face::alternate);
        const unsigned crown=dark?base:0xF4ECD5,peak=dark?accent:base;
        rings.clear();
        constexpr Vec crownRows[]{{162,98,113},{169,99,114},{207,94,110},{236,69,78},{247,33,43}};
        for (const auto row:crownRows) {
            auto& ring=rings.emplace_back(Builder::Ring{{},crown});
            for (int i=0;i<16;++i) ring.points.push_back(mm(row.y*std::cos(tau*i/16),row.z*std::sin(tau*i/16),row.x));
        }
        m.loft(rings,.08f);
        m.rod(mm(0,0,247),mm(0,0,253),.009,peak,8);
        constexpr CircuitPoint outline[]{{86,45},{86,113},{72,167},{48,186},{0,193},
                                           {-48,186},{-72,167},{-86,113},{-86,45}};
        std::array<std::array<Vec,std::size(outline)>,3> visor;
        const double offsets[]{-4,0,3};
        for (int i=0;i<3;++i) for (std::size_t j=0;j<std::size(outline);++j) {
            const auto [x,y]=outline[j];
            visor[i][j]=mm(x*cap,y*cap,173-y*.068-std::abs(x)*.11+offsets[i]);
        }
        join(m,visor[0],visor[1],accent);
        join(m,visor[1],visor[2],peak);
        m.face(peak,visor[2],.08f);
        std::ranges::reverse(visor[0]);
        m.face(peak,visor[0],.08f);
        m.ball(mm(0,-cap*108,183),mm(38,8,20),ink,8,4,.05f);
        m.box(mm(0,-cap*115,169),mm(69,6,11),crown);
    }

    constexpr unsigned shell=0x22262D;
    struct Pad {double x,z,dx,dz;};
    constexpr Pad band[]{{116,140,9,0},{105,201,9,2},{85,230,6,6},{55,244,3,9},{0,247,0,9}};
    for (int s:sides) {
        std::array<Vec,4> previous{};
        for (std::size_t i=0;i<std::size(band);++i) {
            const auto [x,z,dx,dz]=band[i];
            std::array next{mm(s*x,9,z),mm(s*x,-21,z),mm(s*(x+dx),-21,z+dz),mm(s*(x+dx),9,z+dz)};
            if (s<0) std::ranges::reverse(next);
            if (i>0) join(m,previous,next,0x26272E,.27f);
            previous=next;
        }
        constexpr CircuitPoint pads[]{{76,42},{91,55},{105,56},{108,50},{128,48},{135,41},{138,25}};
        constexpr unsigned tints[]{ink,0x27272A,0x5F6267,ink,0x30333B,shell};
        std::array<Vec,12> cushion{};
        for (std::size_t i=0;i<std::size(pads);++i) {
            const auto [x,r]=pads[i];
            std::array<Vec,12> loop;
            for (int j=0;j<12;++j) loop[j]=mm(s*x,r*std::cos(s*tau*j/12)-2,1.19*r*std::sin(s*tau*j/12)+111);
            if (i>0) join(m,cushion,loop,tints[i-1],.29f);
            cushion=loop;
        }
        m.face(shell,cushion,.29f);
        m.box(mm(s*139,0,110),mm(3,37,8),accent);
    }
    if (outfit.role==Role::chief) {
        const std::array boom{mm(122,21,87),mm(113,77,55),mm(82,131,41),mm(42,143,40)};
        for (std::size_t i=1;i<boom.size();++i) m.rod(boom[i-1],boom[i],.004,ink);
        m.ball(boom.back(),mm(18,12,13),ink,8,5,.06f);
    }
    return m;
}

Builder shirt(const Outfit& outfit,unsigned skin)
{
    Builder m;
    const auto [base,accent,brand]=outfit.colours;
    if (!outfit.detailed) {
        m.ball(xyz(0,0,.26),xyz(.246,.173,.36),base,7,5);
        m.box(xyz(0,0,.395),xyz(.393,.292,.084),accent);
        m.ball({},xyz(.206,.15,.159),canvas,6,4);
        return m;
    }
    m.ball({},xyz(.196,.144,.137),canvas,12,6);
    constexpr std::array<CircuitPoint,12> outlines{{{1,-.44},{1,.44},{.86,.79},{.62,1},{-.62,1},{-.86,.79},
        {-1,.44},{-1,-.44},{-.86,-.79},{-.62,-1},{.62,-1},{.86,-.79}}};
    struct Row {double z,w,d;unsigned paint;};
    const Row rows[]{{-.042,.177,.124,canvas},{.066,.185,.139,canvas},{.07,.187,.142,ink},
        {.11,.185,.141,leather},{.123,.18,.13,base},{.143,.194,.15,base},{.188,.184,.14,base},
        {.21,.189,.14,base},{.315,.20,.141,base},{.337,.214,.142,base},{.354,.216,.143,accent},
        {.452,.225,.143,ivory},{.471,.223,.141,accent},{.523,.214,.12,base},{.56,.111,.099,base}};
    std::vector<Builder::Ring> rings;
    for (const auto row:rows) {
        auto& ring=rings.emplace_back(Builder::Ring{{},row.paint});
        for (const auto p:outlines) ring.points.push_back(xyz(p.x*row.w,p.y*row.d,row.z));
    }
    m.loft(rings);
    m.rod(xyz(0,0,.54),xyz(0,0,.585),.086,base,10);
    m.limb(xyz(0,0,.51),xyz(0,.018,.669),{{0,.073,skin},{1,.058,skin}},10);
    m.box(xyz(0,.145,.09),xyz(.062,.014,.043),metal,.64f);
    m.box(xyz(0,.153,.09),xyz(.041,.006,.025),ink);
    m.box(xyz(0,.144,.416),xyz(.006,.004,.129),canvas);
    for (int i=0;i<3;++i) m.rod(xyz(0,.143,.45-i*.04),xyz(0,.149,.45-i*.04),.005,ivory);
    for (int s:sides) {
        m.box(xyz(s*.095,.143,.09),xyz(.021,.012,.06),canvas);
        m.face(base,{xyz(s*.079,.06,.576),xyz(s*.119,.111,.535),xyz(s*.076,.15,.477),xyz(s*.019,.143,.526)});
        m.rod(xyz(s*.076,.15,.477),xyz(s*.019,.143,.526),.004,accent,4,.09f);
        label(m,brand,xyz(s>0?.076:0,s*.145,.403),xyz(s*(s>0?.114:.258),0),xyz(0,0,.063),s,navy,.12);
    }
    if (outfit.role==Role::chief) {
        m.box(xyz(-.16,-.059,.111),xyz(.077,.066,.139),ink,.19f);
        for (int i=0;i<4;++i) m.box(xyz(-.16,-.093,.133-i*.011),xyz(.055,.004,.005),0x525968);
        m.rod(xyz(-.185,-.065,.174),xyz(-.198,-.07,.33),.004,ink);
        for (int i=0;i<7;++i)
            m.rod(xyz(-.19+i*.008,-.09,.19+i*.043),xyz(-.182+i*.008,-.09,.233+i*.043),.003,ink,6);
    }
    return m;
}

Builder shoeMesh(const Outfit& outfit)
{
    Builder m;
    if (!outfit.detailed) {
        m.box(xyz(0,.064,.051),xyz(.129,.274,.10),ivory);
        return m;
    }
    const auto [base,accent,brand]=outfit.colours;
    const bool fresh=outfit.face==Face::fresh;
    constexpr std::array<CircuitPoint,10> outline{{{.055,-.047},{.063,.105},{.055,.188},{.036,.212},
        {-.036,.212},{-.060,.185},{-.064,.105},{-.054,-.047},{-.038,-.08},{.038,-.08}}};
    const Builder::Limb rows[]{{0,.96,ink},{.012,1,ink},{.031,1,sole},{.041,.99,ivory},
                               {.067,.95,fresh?accent:0xE2D6BB},{.125,.77,ivory}};
    std::vector<Builder::Ring> rings;
    for (const auto row:rows) {
        auto& ring=rings.emplace_back(Builder::Ring{{},row.paint});
        for (const auto p:outline) ring.points.push_back(xyz(p.x*row.radius,p.y,row.along-(row.along>.1?std::max(0.,p.y-.033)*.31:0)));
    }
    m.loft(rings);
    for (int s:sides) for (double y:{.004,.049}) {
        const auto a=xyz(s*.061,y,.040),b=xyz(s*.064,y+.025,.040);
        const auto c=xyz(s*.049,y+.073,.116),d=xyz(s*.048,y+.047,.120);
        if (s>0) m.face(fresh?base:canvas,{a,b,c,d}); else m.face(fresh?base:canvas,{d,c,b,a});
    }
    for (int i=0;i<4;++i) m.box(xyz(0,.056+.019*i,.12-.006*i),xyz(.071,.009,.01),sole);
    return m;
}

Builder glove(const Outfit& outfit,int sign)
{
    Builder m;
    if (!outfit.detailed) {
        m.box({},xyz(.095,.145,.108),ink);
        return m;
    }
    m.ball({},xyz(.041,.05,.057),leather,10,6,.16f);
    const bool wave=outfit.role==Role::chief && sign>0,open=wave || outfit.role==Role::carrier;
    const auto finger=[&](Vec root,Vec knuckle,Vec tip,double radius) {
        m.rod(root,knuckle,radius,leather,6,.13f);
        m.limb(knuckle,tip,{{-.18,radius,leather},{.8,radius*.9,leather},{1,radius*.51,leather}},6);
    };
    for (int j=0;j<4;++j) {
        const double z=(j-1.5)*.024,length=std::array{.059,.074,.080,.071}[j],curl=wave?.01:.043;
        finger(xyz(sign*.018,.009,z),open?xyz(sign*.006,.025+length*.5,1.1*z):xyz(sign*.015,length*.68,z),
               open?xyz(-sign*curl,.025+length-curl*.6,1.24*z):xyz(-sign*.031,length*.47,z),.013);
    }
    finger(xyz(-sign*.016,-.019,.018),xyz(-sign*.037,.01,.043),xyz(-sign*.047,.032,wave?.068:.022),.017);
    m.ball(xyz(sign*.032,.011),xyz(.012,.02,.047),ink,8,4);
    return m;
}

} // namespace

const Geometry& CrewMeshes::part(Bone bone) const
{
    return limbs[bone<rightShoe?bone:bone==rightHand?8:bone-6];
}

CrewMeshes uniform(const Outfit& outfit)
{
    CrewMeshes meshes;
    const auto profile=face(outfit);
    const auto [base,trim,brand]=outfit.colours;
    const unsigned skin=profile.skin;
    Builder shin,thigh,arm,fore;
    if (outfit.detailed) {
        shin.limb(xyz(0,.425),{},{{0,.045,ivory},{.42,.049,ivory}},8);
        shin.limb(xyz(0,.425),{},{{.18,.072,seam},{.23,.077,seam},{.26,.072,canvas},{.31,.081,canvas},
            {.37,.074,canvas},{.72,.093,canvas},{.88,.085,canvas},{.94,.098,canvas},{1.04,.092,canvas}});
        shin.ball({},xyz(.098,.104,.097),canvas,9,5);
        thigh.limb(xyz(0,.435),{},{{-.025,.097,canvas},{.11,.101,canvas},{.16,.094,canvas},
            {.21,.102,canvas},{.7,.119,canvas},{1.08,.106,canvas}},10);
        const bool sleeves=outfit.face==Face::fresh;
        const auto shoulder=xyz(0,0,sleeves?-.029:0),elbow=xyz(0,.32);
        arm.ball(shoulder,xyz(.092,.094,.093),base,9,5);
        arm.limb(shoulder,elbow,{{-.035,.083,base},{.18,.097,base},{.48,.09,base},{.60,.092,base},
            {.67,.091,trim},{.74,.09,base}});
        if (sleeves) {
            arm.limb(shoulder,elbow,{{.73,.09,base},{.84,.077,base},{1,.072,base}});
            fore.limb({},xyz(0,.337),{{0,.072,base},{.19,.078,base},{.43,.067,base},
                {.60,.059,base},{.65,.064,base},{.70,.052,trim},{.75,.049,ink}});
        } else {
            arm.limb(shoulder,elbow,{{.54,.071,skin},{1,.052,skin}});
            fore.limb({},xyz(0,.337),{{0,.053,skin},{.24,.062,skin},{.57,.046,skin},{.85,.036,skin}});
        }
        arm.ball(elbow,sleeves?xyz(.073,.075,.074):xyz(.053,.055,.054),sleeves?base:skin,8,5);
        fore.limb({},xyz(0,.337),{{.68,.049,ink},{.715,.051,seam},{.795,.045,ink},{.89,.05,leather},{1,.046,leather}});
    } else {
        shin.rod(xyz(0,-.026),xyz(0,.445),.073,canvas);
        thigh.rod(xyz(0,-.026),xyz(0,.455),.093,canvas);
        arm.rod(xyz(0,-.026),xyz(0,.34),.085,base);
        fore.rod(xyz(0,-.026),xyz(0,.38),.056,skin);
    }
    const std::array parts{shirt(outfit,skin),headMesh(outfit,profile),shoeMesh(outfit),std::move(shin),
                           std::move(thigh),std::move(arm),std::move(fore),glove(outfit,-1),glove(outfit,1)};
    for (std::size_t i=0;i<parts.size();++i) meshes.limbs[i].upload(parts[i].data);
    return meshes;
}

Geometry equipment(Gear kind,int variant)
{
    Builder mesh;
    switch (kind) {
    case Gear::handles: mesh=handles(); break;
    case Gear::sign: mesh=boardMesh(variant!=0); break;
    case Gear::starter: mesh=motor(); break;
    case Gear::blanketFront: case Gear::blanketRear: mesh=warmer(kind==Gear::blanketFront,variant); break;
    }
    Geometry result;
    result.upload(mesh.data);
    return result;
}

} // namespace df::adelaide::grid
