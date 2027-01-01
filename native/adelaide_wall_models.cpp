#include "adelaide_wall_internal.hpp"

#include <format>

namespace df::adelaide::wall {
namespace {

constexpr unsigned frame=0x667478,dark=0x121621,crt=0x0C2224,putty=0xD2CCB9;
constexpr unsigned wood=0xA3734B,paper=0xFFFBEC,amber=0xFFCA47,mint=0x7AFFA7,cyan=0x64E3FF;
constexpr unsigned cotton=0xE6E2DA,canvas=0x182740,cream=0xF2F4E9,glassLight=0x648698;
constexpr int sides[]{-1,1};

using Glyph=std::array<unsigned,7>;

const Glyph& glyph(char ch)
{
    constexpr static Glyph letters[]{
        {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{14,17,16,16,16,17,14},
        {30,17,17,17,17,17,30},{31,16,16,30,16,16,31},{31,16,16,30,16,16,16},
        {14,17,16,23,17,17,15},{17,17,17,31,17,17,17},{14,4,4,4,4,4,14},
        {7,2,2,2,2,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
        {17,27,21,21,17,17,17},{17,25,21,19,17,17,17},{14,17,17,17,17,17,14},
        {30,17,17,30,16,16,16},{14,17,17,17,21,18,13},{30,17,17,30,20,18,17},
        {15,16,16,14,1,1,30},{31,4,4,4,4,4,4},{17,17,17,17,17,17,14},
        {17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
        {17,17,10,4,4,4,4},{31,1,2,4,8,16,31}};
    constexpr static Glyph numbers[]{
        {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},{30,1,1,14,1,1,30},
        {2,6,10,18,31,2,2},{31,16,16,30,1,1,30},{14,16,16,30,17,17,14},{31,1,2,4,8,8,8},
        {14,17,17,14,17,17,14},{14,17,17,15,1,1,14}};
    constexpr static Glyph dash{0,0,0,31,0,0,0},dot{0,0,0,0,0,6,6},colon{0,6,6,0,6,6,0};
    constexpr static Glyph slash{1,1,2,4,8,16,16},empty{};
    if (ch>='A' && ch<='Z') return letters[ch-'A'];
    if (ch>='0' && ch<='9') return numbers[ch-'0'];
    if (ch=='-') return dash;
    if (ch=='.') return dot;
    if (ch==':') return colon;
    if (ch=='/') return slash;
    return empty;
}

void label(Builder& m,std::string_view text,Vec centre,Vec advance,Vec line,unsigned paint,bool phosphor=false)
{
    const size_t begin=m.data.size();
    const double count=double(text.size());
    for (size_t i=0;i<text.size();++i) {
        const auto& bits=glyph(text[i]);
        const double start=6*(double(i)-.5*count)+.5;
        for (size_t row=0;row<bits.size();++row) {
            int first=-1;
            for (int x=0;x<=5;++x) {
                if (bits[row] & (16>>x)) {
                    if (first<0) first=x;
                } else if (first>=0) {
                    const auto a=centre+advance*float(start+first),b=centre+advance*float(start+x-.055);
                    const auto top=line*float(3.5-double(row)),bottom=top-line*(phosphor?.90f:1.f);
                    m.face(paint,{a+bottom,b+bottom,b+top,a+top},.015f);
                    first=-1;
                }
            }
        }
    }
    if (phosphor) for (size_t j=begin;j<m.data.size();++j) for (float& c:m.data[j].colour) c*=1.47f;
}

void sign(Builder& m,std::string_view text,Vec centre,double width,double height,int side,unsigned paint)
{
    label(m,text,centre,xyz(side*width/(std::max(1.,6.*double(text.size())-1)),0),xyz(0,0,height/7),paint);
}

unsigned shade(unsigned rgb,double value)
{
    unsigned colour=0;
    for (int bit:{0,8,16}) colour|=unsigned(std::clamp(std::lround(((rgb>>bit)&255)*value),0l,255l))<<bit;
    return colour;
}

void wire(Builder& m,std::initializer_list<Vec> path,unsigned paint=dark,double radius=.006)
{
    for (auto a=path.begin(),b=a+1;b!=path.end();++a,++b) m.rod(*a,*b,radius,paint,6,.15f);
}

void deck(Builder& m,Colours team)
{
    for (double x:{-2.54,-1.25,0.,1.25,2.54}) {
        for (double y:{-.65,.72}) {
            m.box(xyz(x,y,-.29),xyz(.074,.074,.529),frame);
            m.box(xyz(x,y,-.524),xyz(.14,.155,.035),ink);
            m.rod(xyz(x,y-.051,-.529),xyz(x,y-.051,-.503),.012,metal,6);
        }
        m.box(xyz(x,.03,-.079),xyz(.081,1.561,.076),metal);
        m.rod(xyz(x,-.65,-.48),xyz(x,.72,-.068),.026,frame);
        m.box(xyz(x,.735,.477),xyz(.060,.072,.954),frame);
        m.box(xyz(x,.101,.477),xyz(.060,.048,.954),metal);
        m.rod(xyz(x,.108,.636),xyz(x,.42,.964),.022,frame);
    }
    for (int i=0;i<9;++i)
        m.box(xyz(0,-.67+.176*i,-.023),xyz(5.29,.173,.046),i%2?0x836247u:0x926D50u);
    m.box(xyz(0,-.733,-.08),xyz(5.30,.053,.17),team.base);
    m.box(xyz(0,-.739,-.018),xyz(5.30,.042,.04),team.trim);
    for (int s:sides) {
        const double x=s*2.59;
        for (double y:{-.696,.70}) m.rod(xyz(x,y),xyz(x,y,.913),.028,metal,10);
        for (double z:{.476,.906}) m.rod(xyz(x,-.726,z),xyz(x,.76,z),.030,team.base,10);
        m.box(xyz(s*1.25,-.30,-.266),xyz(.818,.817,.294),frame);
        m.box(xyz(s*1.25,-.30,-.452),xyz(.840,.855,.078),ink);
        // Perforated step boards at each end let the cast reach the deck.
        for (int i=0;i<2;++i) {
            auto step=xyz(s*(2.72+.17*i),-.405,-.149*(i+1)-.014);
            m.box(step,xyz(.18,.49,.03),frame);
            for (int j=0;j<5;++j) m.box(step+xyz(0,(j-2)*.078,.021),xyz(.167,.012,.018),metal);
        }
        m.box(xyz(s*1.883,.832,.852),xyz(1.28,.015,.167),white);
        sign(m,team.branding,xyz(s*1.883,.842,.852),.902,.103,1,ink);
    }
    m.box(xyz(0,.43,.96),xyz(5.27,.78,.074),frame);
    m.box(xyz(0,.43,.995),xyz(5.27,.78,.010),putty);
    m.box(xyz(0,.044,.973),xyz(5.27,.013,.043),team.base);
    m.box(xyz(0,.814,.816),xyz(5.27,.032,.37),team.base);
    m.box(xyz(0,.830,.963),xyz(5.27,.01,.036),team.trim);
}

void monitor(Builder& m,double x,Colours team,int bib)
{
    m.box(xyz(x,.550,1.019),xyz(.490,.355,.038),ink);
    m.box(xyz(x,.560,1.229),xyz(.609,.466,.357),frame);
    m.box(xyz(x,.513,1.244),xyz(.677,.348,.423),putty);
    m.box(xyz(x,.337,1.246),xyz(.690,.029,.423),ink);
    m.box(xyz(x,.320,1.250),xyz(.561,.012,.353),dark);
    m.box(xyz(x,.438,1.462),xyz(.689,.366,.016),frame);
    const std::array outline{xyz(-.25,0,-.16),xyz(.25,0,-.16),xyz(.266,0,-.14),xyz(.266,0,.14),
        xyz(.25,0,.16),xyz(-.25,0,.16),xyz(-.266,0,.14),xyz(-.266,0,-.14)};
    auto face=outline;
    for (auto& p:face) p=p+xyz(x,.312,1.25);
    m.face(crt,face,.045f);
    for (double z:{1.20,1.30}) m.box(xyz(x,.311,z),xyz(.486,.001,.003),0x2B735D);
    for (int sign:sides) {
        m.box(xyz(x+sign*.335,.300,1.298),xyz(.017,.091,.323),frame);
        for (int i=0;i<6;++i)
            m.box(xyz(x+sign*.339,.484+.029*i,1.310),xyz(.004,.011,.162),ink);
    }
    for (double z:{1.177,1.236}) m.rod(xyz(x-.304,.324,z),xyz(x-.304,.283,z),.018,metal,10);
    m.box(xyz(x-.304,.320,1.11),xyz(.023,.008,.013),mint);
    for (int i=0;i<9;++i) m.box(xyz(x,.793,1.113+.027*i),xyz(.538,.006,.01),dark);
    m.box(xyz(x,.802,1.248),xyz(.386,.022,.292),team.base);
    m.box(xyz(x,.815,1.249),xyz(.322,.011,.252),white);
    sign(m,std::format("{:02}",bib),xyz(x,.822,1.250),.245,.183,1,ink);
    const double button=x+.400;
    m.box(xyz(button,.215,1.014),xyz(.121,.137,.028),dark);
    m.rod(xyz(button,.215,1.027),xyz(button,.215,1.034),.042,metal,10);
    m.rod(xyz(button,.215,1.033),xyz(button,.215,1.044),.033,red,12);
    wire(m,{xyz(button,.28,1.014),xyz(button,.33,1.018),xyz(button+.06,.371,1.018),xyz(button+.08,.47,1.030)});
}

void radio(Builder& m,double x,double height)
{
    m.box(xyz(x,.525,1+height/2),xyz(.237,.256,height),frame);
    m.box(xyz(x,.392,1+height/2),xyz(.241,.027,height),dark);
    for (int i=0;i<4;++i) m.box(xyz(x+.024,.376,1.024+.013*i),xyz(.128,.006,.005),metal);
    for (int s:sides) m.rod(xyz(x+s*.078,.376,1.093),xyz(x+s*.078,.349,1.093),.022,ink,10);
    m.box(xyz(x,.375,1.093),xyz(.080,.012,.022),amber);
    const auto tip=xyz(x-.07,.593,1+height);
    m.rod(tip,xyz(x-.07,.593,1.46),.007,dark);
    m.rod(tip,xyz(x-.07,.593,1.18),.019,ink);
    wire(m,{xyz(x,.634,1.077),xyz(x,.765,1.018),xyz(x+.077,.784,1.012)});
    auto last=xyz(x+.11,.53,1.053);
    for (int i=0;i<=24;++i) {
        const double a=tau*i/4;
        const auto next=xyz(x+.156+.013*std::cos(a),.49-.01*i,1.021+.013*std::sin(a));
        m.rod(last,next,.005,dark,6);
        last=next;
    }
    wire(m,{last,xyz(x+.136,.177,1.019),xyz(x+.159,.137,1.004)});
    m.rod(xyz(x+.159,.137,1),xyz(x+.159,.137,1.008),.014,ink);
}

void chartLabel(Builder& m,std::string_view text,double x,double y,double width,double height,unsigned paint)
{
    label(m,text,xyz(x,y,1.012),xyz(-width/(6.*double(text.size())-1),0),xyz(0,height/7),paint);
}

void chart(Builder& m,double x,double y,Colours team,bool timing)
{
    if (!timing) m.box(xyz(x,y,1.003),xyz(.502,.49,.006),team.base);
    m.box(xyz(x,y,1.003),xyz(.343,.437,.006),wood);
    m.box(xyz(x+.007,y-.002,1.007),xyz(.313,.399,.002),0xCCD5DA);
    m.box(xyz(x,y,1.009),xyz(.308,.390,.002),paper);
    m.box(xyz(x,y+.185,1.019),xyz(.148,.030,.018),metal);
    m.box(xyz(x,y+.190,1.029),xyz(.098,.012,.007),ink);
    chartLabel(m,team.branding,x+.078,y+.145,.110,.019,ink);
    chartLabel(m,timing?"TIMING":"DRIVERS",x-.072,y+.145,.104,.017,ink);
    for (int i=0;i<10;++i) m.box(xyz(x,y+.118-.032*i,1.0104),xyz(.290,.0016,.0004),0x819ABC);
    for (double dx:{-.004,.042,.090})
        m.box(xyz(x+dx,y-.026,1.0104),xyz(.0014,.29,.0004),0xBD8170);
    chartLabel(m,"CAR",x+.117,y+.103,.033,.014,ink);
    chartLabel(m,"POS",x+.066,y+.103,.033,.014,ink);
    chartLabel(m,"LAP",x+.019,y+.103,.033,.014,ink);
    chartLabel(m,"TIME",x-.075,y+.103,.046,.014,ink);
}

void inkPath(Builder& m,double x,double y,double spacing,std::string_view text,unsigned paint)
{
    using P=CircuitPoint;
    static const std::array<std::vector<P>,10> digits{{
        {{2,5.6},{1,5.2},{0,3},{0,1},{1,0},{3,.4},{4,3},{3.5,5.5},{2,6},{1,5.6}},
        {{0,4},{2,6},{2,0}},{{0,4},{1,6},{3,6},{4,5},{3,3},{0,0},{4,.4}},
        {{0,5.5},{3,6},{4,5},{1,3},{3,3},{4,1.5},{3,0},{0,0}},{{2,6},{0,2},{4,2},{3,2},{3,4},{3,0}},
        {{4,6},{1,6},{0,3},{2,3.4},{4,2},{3,0},{0,0}},{{4,6},{2,5},{0,2},{1,0},{3,0},{4,2},{3,3},{0,2}},
        {{0,6},{4,6},{1,0}},{{2,3},{0,5},{1,6},{3,6},{4,5},{0,1},{1,0},{3,0},{4,1},{2,3}},
        {{4,4},{3,6},{1,6},{0,4},{1,3},{4,4},{3,1},{1,0}}}};
    constexpr P dash[]{{.5,3},{3.5,3}},dot[]{{2,0},{2.2,.7}};
    for (size_t i=0;i<text.size();++i) {
        const auto ch=text[i];
        const double u=x+(.5*(double(text.size())-1)-double(i))*spacing;
        const double v=y-.009+.0008*std::cos(u*250);
        if (ch==':') {
            for (double dz:{.004,.012}) m.box(xyz(u,v+dz,1.0118),xyz(.002,.0025,.0002),paint);
            continue;
        }
        const auto path=ch>='0' && ch<='9'?std::span<const P>(digits[ch-'0']):ch=='.'?std::span<const P>(dot):std::span<const P>(dash);
        const auto location=[&](P p) {return xyz(u-(p.x-2+p.y*.19)*spacing/6,v+p.y*.003,1.0119);};
        for (size_t k=1;k<path.size();++k) {
            const auto a=location(path[k-1]),b=location(path[k]);
            const auto side=unit(cross({0,0,1},b-a))*.00080f;
            m.face(paint,{a-side,b-side,b+side,a+side},.023f);
        }
    }
}

void chartRow(Builder& mesh,const WallReading& r,int row)
{
    const auto number=std::format("{:02}",r.number),position=r.position?std::format("{:02}",r.position):"--";
    const auto last=clockText(r.lapMs);
    const double y=.420-.064*row;
    inkPath(mesh,1.992,y,.015,number,red);
    inkPath(mesh,1.941,y,.015,position,ink);
    inkPath(mesh,1.894,y,.014,std::to_string(r.laps),ink);
    inkPath(mesh,1.800,y,.126/double(last.size()),last,0x254D87);
}

unsigned phosphor(WallStatus status)
{
    switch (status) {
    case WallStatus::grid: case WallStatus::finished: return cyan;
    case WallStatus::red: case WallStatus::retired: return 0xFF5241;
    case WallStatus::race: return mint;
    default: return amber;
    }
}

void portraitCap(Builder& m,Colours team,int role)
{
    const unsigned cap=role==1?team.base:cream,peak=role==1?team.trim:team.base;
    const int side=role==1?1:-1;
    std::vector<Builder::Ring> rings;
    constexpr Vec shape[]{{.161f,.100f,.110f},{.169f,.102f,.113f},
                          {.200f,.096f,.105f},{.232f,.074f,.081f},{.248f,.030f,.043f}};
    for (const auto row:shape) {
        auto& ring=rings.emplace_back(Builder::Ring{{},cap});
        for (int i=0;i<18;++i) ring.points.push_back(xyz(row.y*std::cos(tau*i/18),row.z*std::sin(tau*i/18),row.x));
    }
    m.loft(rings,.09f);
    m.ball(xyz(0,.125*side,.157),xyz(.083,.071,.012),peak,14,5);
    m.rod(xyz(0,0,.245),xyz(0,0,.253),.010,peak,10);
    const unsigned patch=side>0?cream:peak;
    m.box(xyz(0,.107*side,.203),xyz(.072,.008,.035),patch);
    sign(m,team.branding,xyz(0,.113*side,.203),.064,.019,side,ink);
}

void glasses(Builder& m,unsigned style)
{
    constexpr CircuitPoint aviator[]{{.011,.130},{.020,.142},{.053,.144},{.073,.136},{.073,.119},
        {.061,.098},{.043,.090},{.026,.096},{.015,.110}};
    constexpr CircuitPoint square[]{{.010,.132},{.020,.141},{.061,.142},{.076,.133},{.070,.109},
        {.059,.100},{.027,.101},{.014,.109}};
    const auto edge=style==1?std::span<const CircuitPoint>(aviator):std::span<const CircuitPoint>(square);
    const unsigned rim=style==1?0xD5B57B:style==2?0x2B2322:0x776046;
    for (int side:sides) {
        std::vector<Vec> lens;
        for (auto a:edge) lens.push_back(xyz(side*a.x,.130-.39*a.x,a.y));
        for (size_t i=0;i<lens.size();++i) m.rod(lens[i],lens[(i+1)%lens.size()],style==3?.0015:.003,rim,7,.46f);
        wire(m,{xyz(side*.073,.102,.132),xyz(side*.088,.072,.131),xyz(side*.105,.012,.122)},rim,.0032);
        if (style!=3) for (size_t i=0;i<lens.size();++i) {
            const auto a=lens[i],b=lens[(i+1)%lens.size()];
            const auto c=xyz(side*.041,.118,.118);
            m.face(a.z+b.z>.250f?glassLight:0x18222E,{a,b,c},.72f);
        }
    }
    m.rod(xyz(-.016,.126,.130),xyz(.016,.126,.130),.0028,rim,8,.55f);
}

Builder portrait(Colours team,Profile p,int role)
{
    Builder m;
    struct Section {double z,tip,width,cheek,back;};
    const Section rows[]{{0,82,36,68,12},{13,96,p.jaw-11,80,-13},{33,94,p.jaw,78,-37},
        {51,102,p.jaw+3,86,-57},{68,101,72,88,-78},{76,121,75,90,-91},{85,p.nose,78,93,-96},
        {103,116,81,92,-99},{121,107,80,86,-102},{140,105,81,94,-103},
        {167,98,83,88,-98},{203,75,72,67,-80},{225,43,46,28,-52},{233,0,22,10,-25}};
    std::vector<Builder::Ring> rings;
    const auto mm=[](double x,double y,double z){return xyz(x*.001,y*.001,z*.001);};
    for (const auto a:rows) {
        auto& r=rings.emplace_back(Builder::Ring{{},p.skin});
        const std::array loop{mm(0,a.tip,a.z),mm(-9,a.tip*.96,a.z),mm(-22,a.cheek*1.07,a.z),
            mm(-.59*a.width,a.cheek,a.z),mm(-.87*a.width,.68*a.cheek,a.z),mm(-a.width,8,a.z),
            mm(-.88*a.width,.61*a.back,a.z),mm(-.58*a.width,.9*a.back,a.z),mm(0,a.back,a.z)};
        r.points.insert(r.points.end(),loop.begin(),loop.end());
        for (int i=int(loop.size())-2;i>0;--i) r.points.push_back(xyz(-loop[i].x,loop[i].y,loop[i].z));
    }
    m.loft(rings,.095f);
    const auto hair=[&](double x,double y,double z,double rx,double ry,double rz) {
        m.ball(mm(x,y,z),mm(rx,ry,rz),p.hair,10,6,.13f);
    };
    hair(0,-48,149,88,63,82);
    for (int s:sides) {
        m.ball(mm(s*77,-13,106),mm(18,32,37),p.skin,9,6);
        m.ball(mm(s*33,93,118),mm(18,6,8),0xC08367,10,6);
        m.ball(mm(s*33,96,119),mm(15,5,5.6),0xF3E8CF,10,5);
        m.ball(mm(s*32,100,120),mm(5.4,3,5.1),p.iris,9,6);
        m.ball(mm(s*32,102,120),mm(2.9,1.7,3),0x231B1C,8,4);
        m.ball(mm(s*31,103,122),mm(1.2,1.1,1.1),cream,6,4);
        m.rod(mm(s*11,105,130),mm(s*52,91,p.brow),.0044,p.hair,6,.08f);
        if (p.moustache) wire(m,{mm(0,109,60),mm(s*16,103,61),mm(s*31,93,53)},p.hair,.007);
        hair(s*70,-54,111,25,49,61);
        hair(s*74,16,150,18,37,p.cut==4?50:35);
        if (p.cut==4) hair(s*43,-81,81,34,29,46);
        if (role==0) wire(m,{mm(s*22,105,70),mm(s*29,99,63),mm(s*36,94,49)},shade(p.skin,.68),.0018);
    }
    m.rod(mm(-22,98,48),mm(20,99,48),.0027,0x714532,7,.08f);
    m.ball(mm(0,98,43),mm(17,5,2.6),shade(p.skin,.89),10,5);
    if (role==1 || role==3) portraitCap(m,team,role);
    else {
        hair(0,-18,204,88,85,33);
        const double part=p.cut%2?-1.:1.;
        for (int i=-3;i<=3;++i) {
            if (p.cut==0 && i==0) continue;
            const double curl=p.cut==2?std::sin(i*2.8)*10:part*i*4;
            hair(i*22,55-i*i*2.5,209+curl,25,p.cut==3?19:35,p.cut==0?20:27);
        }
        if (p.cut==3) hair(48*part,63,211,31,30,20);
    }
    for (int side:sides) {
        wire(m,{mm(0,-22,266),mm(side*54,-22,258),mm(side*88,-21,229),
                mm(side*110,-21,185),mm(side*116,-18,146)},0x262930,.011);
        m.box(mm(side*114,-12,147),mm(7,14,32),metal,.44f);
        m.rod(mm(side*80,-12,111),mm(side*100,-12,111),.051,0x1B1D20,16);
        m.rod(mm(side*99,-12,111),mm(side*128,-12,111),.049,0x343A42,16);
        m.rod(mm(side*128,-12,111),mm(side*139,-12,111),.041,role==0?0x242933:team.base,16,.28f);
        m.rod(mm(side*139,-12,111),mm(side*143,-12,111),.026,0x26282D,14,.24f);
        m.box(mm(side*143,-11,111),mm(3,26,7),team.trim);
    }
    if (role!=3) {
        wire(m,{mm(-126,5,106),mm(-110,66,68),mm(-73,109,51),mm(-43,124,47)},dark,.0045);
        m.ball(mm(-40,125,47),mm(16,9,9),0x181B21,10,6);
    }
    if (p.glasses) glasses(m,p.glasses);
    return m;
}

Builder shirt(Colours team,Profile p,int role)
{
    Builder m;
    const bool principal=role==0;
    const unsigned main=principal?p.jacket?team.base:cotton:team.base;
    const unsigned trim=principal && !p.jacket?shade(team.base,.94):team.trim;
    m.ball({},xyz(.196,.144,.137),canvas);
    constexpr CircuitPoint outline[]{{1,-.44},{1,.44},{.86,.79},{.62,1},{-.62,1},{-.86,.79},
        {-1,.44},{-1,-.44},{-.86,-.79},{-.62,-1},{.62,-1},{.86,-.79}};
    struct Row {double z,w,d;unsigned paint;};
    const Row form[]{{-.042,.177,.124,canvas},{.066,.185,.139,canvas},{.070,.187,.142,ink},
        {.11,.185,.140,canvas},{.125,.178,.134,main},{.17,.192,.144,main},{.23,.180,.139,shade(main,.93)},
        {.298,.194,.144,main},{.345,.209,.146,main},{.370,.222,.144,trim},{.391,.223,.143,main},
        {.465,.225,.143,main},{.510,.214,.129,main},{.558,.111,.099,main}};
    std::vector<Builder::Ring> rings;
    for (const auto row:form) {
        auto& ring=rings.emplace_back(Builder::Ring{{},row.paint});
        for (const auto a:outline) ring.points.push_back(xyz(a.x*row.w,a.y*row.d,row.z));
    }
    m.loft(rings,.09f);
    m.limb(xyz(0,0,.533),xyz(0,.018,.662),{{0,.073,p.skin},{1,.058,p.skin}},12);
    m.rod(xyz(0,0,.551),xyz(0,0,.582),.086,main,12);
    m.box(xyz(0,.145,.091),xyz(.067,.020,.040),metal,.63f);
    m.box(xyz(0,.158,.091),xyz(.046,.005,.024),ink);
    m.box(xyz(0,.146,.289),xyz(.010,.004,.350),shade(main,.74));
    for (int s:sides) {
        const auto root=xyz(s*.076,.080,.582),edge=xyz(s*.125,.129,.531),tip=xyz(s*.068,.150,.446);
        m.face(principal?cotton:trim,{root,edge,tip,xyz(s*.01,.149,.522)},.06f);
        m.rod(edge,tip,.003,shade(main,.80),6);
        m.box(xyz(s*.103,.145,.244),xyz(.105,.008,.085),shade(main,.93));
        m.box(xyz(s*.102,.150,.280),xyz(.103,.005,.012),trim);
        m.box(xyz(s*.092,.143,.091),xyz(.017,.011,.049),canvas);
    }
    for (int i=0;i<4;++i) m.rod(xyz(0,.149,.319+i*.043),xyz(0,.156,.319+i*.043),.006,cotton,8);
    m.box(xyz(-.097,.146,.395),xyz(.138,.009,.051),cream);
    sign(m,team.branding,xyz(-.097,.152,.395),.123,.023,1,navy);
    sign(m,team.branding,xyz(0,-.147,.423),.256,.063,-1,principal&&p.jacket?cream:trim==cream?navy:trim);
    m.box(xyz(.147,-.126,.107),xyz(.077,.054,.132),dark,.19f);
    m.box(xyz(.147,-.156,.151),xyz(.056,.007,.021),0x849864);
    m.rod(xyz(.17,-.127,.165),xyz(.178,-.135,.284),.0038,ink,7);
    if (role==3) {
        m.rod(xyz(.116,.154,.284),xyz(.116,.154,.339),.004,0x2D5586,7);
        m.rod(xyz(.116,.155,.326),xyz(.116,.155,.349),.0044,metal,7);
    }
    return m;
}

Builder sleeve(Colours team,Profile p,int role)
{
    Builder m;
    const auto paint=role==0?cotton:team.base;
    m.ball({},xyz(.092,.090,.088),paint);
    m.limb({},xyz(0,upperArm),{{-.18,.062,paint},{.018,.089,paint},{.23,.092,paint},
        {.47,.083,paint},{.59,.084,team.trim},{.65,.083,paint},{.71,.079,shade(paint,.78)}},13);
    m.limb({},xyz(0,upperArm),{{.56,.063,p.skin},{.77,.063,p.skin},{1,.051,p.skin}},12);
    m.ball(xyz(0,upperArm),xyz(.052,.052,.051),p.skin,10,6);
    return m;
}

Builder fore(unsigned skin)
{
    Builder m;
    m.limb({},xyz(0,forearm),{{-.045,.041,skin},{.04,.052,skin},{.20,.059,skin},{.32,.057,skin},
        {.57,.046,skin},{.76,.035,skin},{.86,.033,skin},{.96,.026,skin},{1,.023,skin}},12);
    return m;
}

void marks(Builder& m,Vec face,double radius,unsigned paint,int steps,int major)
{
    for (int i=0;i<steps;++i) {
        const double a=tau*i/steps;
        const auto tip=xyz(std::sin(a)*radius,std::cos(a)*radius);
        m.rod(face+tip*float(i%major?.88:.73),face+tip,.0008,paint,5,.09f);
    }
}

Builder hand(unsigned skin,int role,int s)
{
    Builder m;
    m.ball(xyz(0,.015,.0),xyz(.036,.040,.024),skin,11,6);
    m.limb(xyz(0,-.028),xyz(0,.046),{{0,.021,skin},{.28,.026,skin},{.63,.032,skin},{1,.026,skin}},10);
    const bool grip=role==3;
    for (int i=0;i<4;++i) {
        const double x=s*(-.027+i*.018),rise=.085+.009*(i==1)-.008*(i==3);
        const bool point=s>0 && i==0 && !grip;
        const double curl=grip?(s>0?-.032:.029):s>0 && !point?-.028:-.011;
        const auto base=xyz(x,.033,0),knuckle=xyz(x*1.11,.055,.003),joint=xyz(x*1.18,point?.080:.067,curl*.71);
        const auto end=xyz(x*1.18,point?.102:grip?.051:rise,curl);
        wire(m,{base,knuckle,joint,end},skin,.0095-.0005*i);
        m.ball(end,xyz(.008,.010,.0075),skin,8,5);
        m.ball(end+xyz(0,-.001,.006),xyz(.005,.008,.0015),shade(skin,1.077),7,4);
    }
    wire(m,{xyz(-s*.019,.001,-.004),xyz(-s*.041,.016,.003),xyz(-s*.052,.030,grip?.016:-.010),
            xyz(-s*.050,.045,grip?.027:-.012)},skin,.012);
    if (role==3 && s<0) {
        m.rod(xyz(0,.017,.012),xyz(0,.017,.035),.041,metal,20,.38f);
        m.rod(xyz(0,.017,.035),xyz(0,.017,.041),.038,ink,24);
        m.rod(xyz(0,.017,.041),xyz(0,.017,.042),.034,cream,24);
        marks(m,xyz(0,.017,.043),.032,ink,30,5);
        m.rod(xyz(0,.054,.024),xyz(0,.071,.024),.006,metal,10);
        m.rod(xyz(0,.069,.024),xyz(0,.075,.024),.013,red,12);
    }
    if (role==3 && s>0) {
        m.rod(xyz(-.039,.070,-.073),xyz(-.035,.063,-.039),.003,ink,9);
        m.rod(xyz(-.035,.063,-.039),xyz(-.015,-.022,.105),.007,0x1541BC,11);
        m.rod(xyz(-.015,-.022,.105),xyz(-.014,-.026,.112),.007,metal,10);
    }
    if (role==0 && s<0) {
        m.rod(xyz(0,-.022),xyz(0,-.002),.028,ink,12);
        m.rod(xyz(0,-.012,.024),xyz(0,-.012,.034),.019,metal,16);
        m.rod(xyz(0,-.012,.034),xyz(0,-.012,.035),.016,dark,16);
        marks(m,xyz(0,-.012,.036),.014,cream,12,3);
        wire(m,{xyz(-.009,-.014,.036),xyz(0,-.012,.036),xyz(.006,-.003,.036)},cream,.0008);
    }
    return m;
}

} // namespace

Colours colours(int team)
{
    constexpr Colours liveries[]{{0x122851,0xFFBE19,"WREN"},{0xD61414,cream,"VELA"},{0x008247,0xFFDD28,"TORO"},
        {0xFFD12A,0x192453,"SOTTO"},{cream,0x122A63,"CRUDE"},{0x243989,0xFF70AF,"PMS"},
        {cream,0x861935,"TORO"},{0x38BFD0,cream,"RIVIERA"},{0x171820,0xFFB41F,"CASH"},
        {0x215BA9,cream,"SOTTO"},{0xB41021,0x142752,"CURVA"},{0xFFCC25,0x00643E,"CURVA"},
        {cream,0xFF3824,"FOSSIL"}};
    return liveries[team];
}

Profile profile(int team,int role)
{
    constexpr unsigned skins[]{0xDA9566,0x8A4628,0xEEB78B,0xCA8050,0xB86940,0xE5A478};
    constexpr unsigned hair[]{0x624430,0x302226,0x9A5B35,0x241E22,0x543024};
    constexpr unsigned pupils[]{0x65462D,0x455B66,0x48604A};
    const auto skin=skins[(team*5+role*2+role/3)%6],iris=pupils[(team+role)%3];
    if (role) return {skin,hair[(team+role)%5],iris,double(56+(7*team+role*5)%17),
        double(120+(team*7+role*4)%14),double(139+(team+role)%7),unsigned((team+role)%5),
        (team+role)%3==0,false,0};
    constexpr Profile chiefs[]{
        {0,0x383335,0,72,132,139,0,true,true,1},{0,0x302327,0,62,126,146,1,false,false,2},
        {0,0xA07343,0,66,122,140,2,false,true,0},{0,0x63412D,0,60,135,141,0,true,false,3},
        {0,0xB4ADA0,0,59,128,145,3,false,false,3},{0,0x623725,0,69,120,144,1,true,true,0},
        {0,0x453A38,0,64,134,139,3,true,true,2},{0,0x342625,0,56,129,142,0,false,true,3},
        {0,0x25232B,0,70,130,146,2,true,false,0},{0,0xADA594,0,73,125,141,0,false,true,1},
        {0,0x483332,0,59,134,138,3,true,false,1},{0,0x8C7C6D,0,64,122,145,3,false,true,0},
        {0,0x685247,0,70,131,140,0,false,false,2}};
    auto p=chiefs[team];
    p.skin=skin;
    p.iris=iris;
    return p;
}

std::string clockText(std::optional<long long> ms)
{
    if (!ms) return "-:--.---";
    return std::format("{}:{:02}.{:03}",*ms/60000,(*ms/1000)%60,*ms%1000);
}

Builder desk(Colours team,int first)
{
    Builder m;
    deck(m,team);
    for (int i=0;i<2;++i) {
        const auto x=seats[i+1];
        monitor(m,x,team,first+i);
        radio(m,x+.479,.133);
    }
    radio(m,-2.291,.153);
    radio(m,2.314,.137);
    chart(m,-1.875,.39,team,false);
    chart(m,1.875,.35,team,true);
    return m;
}

Builder display(const std::array<WallReading,2>& pair)
{
    Builder m;
    for (int i=0;i<2;++i) {
        const auto& r=pair[i];
        const auto x=seats[i+1];
        const auto screen=[&](std::string_view text,double ox,double z,double pitch,unsigned colour) {
            label(m,text,xyz(x+ox,.3095,z),xyz(-pitch,0),xyz(0,0,.0104),colour,true);
        };
        screen(std::format("{:02}",r.number),.182,1.35,.011,amber);
        screen(wallStatus(r.status),-.120,1.35,.0103,phosphor(r.status));
        screen(r.position?std::format("P{:02}",r.position):"P--",.145,1.25,.011,mint);
        screen(std::format("L{:02}",r.laps),-.145,1.25,r.laps>99?.009:.011,cyan);
        const auto clock=clockText(r.lapMs);
        screen(clock,0,1.15,.495/(6.*double(clock.size())-1),cream);
        chartRow(m,r,i);
        inkPath(m,-1.758,.460-.064*i,.015,std::format("{:02}",r.number),red);
    }
    return m;
}

StaffMeshes staff(Colours team,int index,int role)
{
    const auto p=profile(index,role);
    StaffMeshes meshes;
    meshes.torso.upload(shirt(team,p,role).data);
    meshes.head.upload(portrait(team,p,role).data);
    meshes.sleeve.upload(sleeve(team,p,role).data);
    meshes.forearm.upload(fore(p.skin).data);
    meshes.leftHand.upload(hand(p.skin,role,-1).data);
    meshes.rightHand.upload(hand(p.skin,role,1).data);
    return meshes;
}

Builder cord()
{
    Builder m;
    m.rod({},xyz(0,1),.0048,dark,6,.15f);
    return m;
}

Builder watchHand()
{
    Builder m;
    m.box(xyz(0,.010,.0012),xyz(.0031,.040,.0016),red);
    return m;
}

Builder reel()
{
    Builder m;
    m.box(xyz(0,0,.038),xyz(.490,.440,.076),frame);
    m.rod(xyz(-.147,0,.286),xyz(.147,0,.286),.164,rubber,22);
    for (int s:sides) {
        m.rod(xyz(s*.144,0,.286),xyz(s*.166,0,.286),.200,0xC83323,26);
        m.box(xyz(s*.181,0,.179),xyz(.030,.077,.315),frame);
        m.rod(xyz(s*.166,0,.286),xyz(s*.205,0,.286),.042,rubber,14);
    }
    for (int i=0;i<9;++i) {
        const double x=-.126+i*.0315;
        m.rod(xyz(x,0,.286),xyz(x+.009,0,.286),.168,0x33363B,20,.24f,false);
    }
    m.rod(xyz(0,.148,.286),xyz(0,.204,.286),.027,0xD3A457,12);
    return m;
}

Builder hose()
{
    Builder m;
    m.rod(xyz(0,-.025),xyz(0,1.025),.013,0x202B41,9,.18f);
    return m;
}

} // namespace df::adelaide::wall
