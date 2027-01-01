#include "personnel_internal.hpp"

namespace df::personnel::detail {
namespace {

constexpr unsigned amber=0xFF9C20,green=0x09545B,teal=0x0B7874,orange=0xFF7112;
constexpr unsigned slate=0x404C56,cream=0xFFF9E8,hardRed=0xC32119;

// Five by seven stencil glyphs for painted markings on small equipment.
std::array<unsigned,7> glyph(char c)
{
    switch(c) {
    case 'A': return {14,17,17,31,17,17,17};
    case 'B': return {30,17,17,30,17,17,30};
    case 'C': return {14,17,16,16,16,17,14};
    case 'D': return {30,17,17,17,17,17,30};
    case 'E': return {31,16,16,30,16,16,31};
    case 'I': return {31,4,4,4,4,4,31};
    case 'L': return {16,16,16,16,16,16,31};
    case 'M': return {17,27,21,21,17,17,17};
    case 'N': return {17,25,21,19,17,17,17};
    case 'O': return {14,17,17,17,17,17,14};
    case 'P': return {30,17,17,30,16,16,16};
    case 'R': return {30,17,17,30,20,18,17};
    case 'S': return {15,16,16,14,1,1,30};
    case 'T': return {31,4,4,4,4,4,4};
    case 'U': return {17,17,17,17,17,17,14};
    case 'V': return {17,17,17,17,17,10,4};
    case 'Y': return {17,17,10,4,4,4,4};
    case '0': return {14, 17, 17, 17, 17, 17, 14};
    case '1': return {4, 12, 4, 4, 4, 4, 14};
    case '2': return {14, 17, 1, 2, 4, 8, 31};
    case '3': return {30, 1, 1, 14, 1, 1, 30};
    case '4': return {2, 6, 10, 18, 31, 2, 2};
    case '5': return {31, 16, 16, 30, 1, 17, 14};
    case '6': return {14, 16, 16, 30, 17, 17, 14};
    case '7': return {31, 1, 2, 4, 8, 8, 8};
    case '8': return {14, 17, 17, 14, 17, 17, 14};
    case '9': return {14, 17, 17, 15, 1, 1, 14};
    case 'F': return {31, 16, 16, 30, 16, 16, 16};
    case 'G': return {15, 16, 16, 23, 17, 17, 15};
    case 'H': return {17, 17, 17, 31, 17, 17, 17};
    case 'J': return {7, 2, 2, 2, 2, 18, 12};
    case 'K': return {17, 18, 20, 24, 20, 18, 17};
    case 'Z': return {31, 1, 2, 4, 8, 16, 31};
    case 'W': return {17, 17, 17, 21, 21, 21, 10};
    case 'X': return {17, 17, 10, 4, 10, 17, 17};
    case ':': return {0,4,4,0,4,4,0};
    case '-': return {0,0,0,31,0,0,0};
    default: return {};
    }
}

void lettering(Builder& b,std::string_view text,Vec centre,Vec width,Vec height,unsigned paint)
{
    // Equipment is modelled facing out. In the circuit's screen convention
    // the viewer's right vector is up cross forward.
    width=width*-1.f;
    const auto x=width*(1.f/(6*float(text.size())-1.f)),y=height*(1.f/7);
    const auto corner=centre-width*.5f-height*.5f;
    for (std::size_t n=0;n<text.size();++n) {
        const auto rows=glyph(text[n]);
        for (int j=0;j<7;++j) for (int i=0;i<5;++i) if (rows[j]&(1u<<(4-i))) {
            const auto p=corner+x*float(6*n+i)+y*float(6-j);
            b.face(paint,{p,p+x,p+x+y,p+y},.04f);
        }
    }
}

Builder flagpole(unsigned kind)
{
    Builder m;
    const double butt=kind==2 ? -.33 : -.13,lower=kind==1 ? .62 : .14,tip=lower+6*.158;
    m.rod(xyz(0,.028,butt),xyz(0,.028,tip+.02),.016,0xD9AC70,8,.12f);
    for (const auto z:{butt,lower,tip}) m.rod(xyz(0,.028,z-.01),xyz(0,.028,z+.02),.021,ink);
    return m;
}

Builder safetyBoard()
{
    Builder m;
    m.box({},xyz(.05,1,.64),ink);
    m.box({},xyz(.054,.96,.60),0xFFFDF2,.08f);
    for (int s:{-1,1}) {
        lettering(m,"SC",xyz(s*.031,0),xyz(0,s*.8),xyz(0,0,.45),ink);
        for (double y:{-.44,.44}) for (double z:{-.26,.26})
            m.rod(xyz(-.03,y,z),xyz(.03,y,z),.013,steel);
    }
    m.rod(xyz(0,-.52,-.30),xyz(0,-.52,.32),.033,steel);
    return m;
}

Builder extinguisher()
{
    Builder m;
    constexpr unsigned enamel=0xCE101C;
    m.limb(xyz(0,.038,0),xyz(0,.038,1),{{-.559,.086,ink},{-.542,.102,ink},{-.506,.102,rubber},
        {-.502,.098,enamel},{-.219,.098,enamel},{-.169,.098,white},{-.14,.098,enamel},
        {-.113,.086,enamel},{-.09,.05,enamel},{-.086,.03,enamel},{-.052,.028,metal}},16);
    m.box(xyz(0,.133,-.344),xyz(.092,.01,.184),white);
    m.box(xyz(0,.139,-.286),xyz(.081,.004,.043),0x163655);
    for (int i=0;i<5;++i) m.box(xyz(0,.139,-.331-.017*i),xyz(.066,.003,.005),ink);
    m.rod(xyz(0,.038,-.058),xyz(0,.038,-.015),.03,0xB78A47);
    m.rod(xyz(0,.052,-.06),xyz(0,.093,-.06),.023,ink,10);
    m.rod(xyz(0,.093,-.06),xyz(0,.096,-.06),.019,white,10);
    m.box(xyz(0,0,-.023),xyz(.152,.036,.025),ink);
    m.box(xyz(0,0,.029),xyz(.156,.032,.016),enamel);
    return m;
}

Builder nozzle()
{
    Builder m;
    constexpr unsigned tape=0xFFEB4D;
    const std::array rows{Builder::Limb{-.058,.023,ink},Builder::Limb{.069,.023,ink},Builder::Limb{.069,.031,metal},
        Builder::Limb{.092,.031,metal},Builder::Limb{.092,.027,tape},Builder::Limb{.133,.027,tape},
        Builder::Limb{.133,.031,ink},Builder::Limb{.235,.031,ink},Builder::Limb{.235,.036,rubber},Builder::Limb{.254,.036,rubber}};
    for (std::size_t i=1;i<rows.size();++i) {
        const auto a=rows[i-1],b=rows[i];
        if (b.along>a.along) m.rod(xyz(0,a.along),xyz(0,b.along),b.radius,b.paint,12);
    }
    m.rod(xyz(0,.246),xyz(0,.255),.022,0x050608,12);
    for (double y:{.15,.169,.188}) m.rod(xyz(0,y),xyz(0,y+.008),.034,rubber,10);
    return m;
}

Builder blanket()
{
    Builder m;
    constexpr double z=-.162;
    m.rod(xyz(0,-.233,z),xyz(0,.233,z),.106,white,14,.08f);
    for (int s:{-1,1}) {
        const auto strap=s*.139;
        m.rod(xyz(0,strap-.018,z),xyz(0,strap+.018,z),.111,ink,14);
        m.box(xyz(0,strap,z+.126),xyz(.031,.024,.089),ink);
        for (int j=0;j<4;++j) m.rod(xyz(0,s*(.234+.002*j),z),xyz(0,s*(.237+.002*j),z),.089-j*.022,j%2 ? white : 0xBCB9AF,14);
    }
    m.box({},xyz(.032,.29,.023),rubber);
    m.box(xyz(-.106,0,z),xyz(.012,.184,.082),hardRed);
    m.box(xyz(-.113,0,z),xyz(.005,.122,.02),white);
    return m;
}

Builder radio()
{
    Builder m;
    m.box(xyz(-.035,0),xyz(.069,.049,.171),rubber);
    m.box(xyz(-.035,.025,.051),xyz(.06,.006,.048),ink);
    for (int i=0;i<4;++i) m.box(xyz(-.035,.029,.066-i*.009),xyz(.05,.004,.004),0x7F827F);
    m.box(xyz(-.071,0,.019),xyz(.008,.022,.036),red);
    m.rod(xyz(-.016,0,.085),xyz(-.009,0,.239),.006,ink);
    return m;
}

Builder tyre(double r,double w,bool racing)
{
    Builder m;
    const double hub=r*(racing ? .66 : .61);
    m.limb(xyz(0,-w),xyz(0,w),{{0,hub,rubber},{0,r*.901,rubber},{.10,r*.971,rubber},
        {.19,r,0x272A31},{.81,r,0x272A31},{.90,r*.971,rubber},{1,r*.901,rubber},{1,hub,rubber}},28);
    for (int s:{-1,1}) {
        m.rod(xyz(0,s*w*.61),xyz(0,s*w*.99),hub,steel,24,.46f);
        m.rod(xyz(0,s*w*.991),xyz(0,s*w*.999),hub*.82,ink,24,.30f);
        m.rod(xyz(0,s*w*.97),xyz(0,s*w*1.03),hub*.295,metal,16,.68f);
        for (int j=0;j<8;++j) {
            const auto a=tau*j/8;
            m.rod(xyz(.04*std::cos(a),s*w,.04*std::sin(a)),xyz(.89*hub*std::cos(a+.13),s*w,.89*hub*std::sin(a+.13)),.018,metal,6);
        }
    }
    return m;
}

// Four-axle mobile carrier. Its longitudinal axis is local X, with
// the slew bearing offset to the rear of the centre of the chassis.
Builder craneCarrier()
{
    Builder m;
    m.box(xyz(0,0,.89),xyz(8.88,1.83,.49),slate);
    m.box(xyz(0,0,1.34),xyz(8.91,2.65,.39),gold);
    m.box(xyz(-.64,0,1.546),xyz(7.53,2.69,.092),ink);
    m.box(xyz(-3.14,0,1.798),xyz(2.11,2.36,.43),steel);
    for (int s:{-1,1}) {
        for (double x:{-3.02,-1.78,1.34,2.58}) {
            auto hub=[&](double y){return xyz(x,s*y,.615);};
            m.rod(hub(.84),hub(1.31),.54,rubber,18,.04f);
            m.rod(hub(1.31),hub(1.33),.345,metal,16);
            m.rod(hub(1.33),hub(1.352),.239,slate,12);
            m.rod(hub(1.35),hub(1.381),.129,steel,10);
        }
        for (double x:{-3.78,3.32}) {
            m.box(xyz(x,s*1.78,.858),xyz(.42,2.91,.345),steel);
            m.box(xyz(x,s*1.16,.901),xyz(.51,1.84,.419),gold);
            m.rod(xyz(x,s*3.18,.568),xyz(x,s*3.18,1.43),.216,gold,10);
            m.rod(xyz(x,s*3.18,1.134),xyz(x,s*3.18,1.273),.226,hardRed,10);
        }
        for (int i=0;i<12;++i)
            m.box(xyz(-4.12+.73*i,s*1.332,1.353),xyz(.37,.023,.21),i%2?cream:hardRed);
        m.box(xyz(4.63,s*.845,1.32),xyz(.043,.51,.21),cream);
        m.box(xyz(-4.47,s*1.027,1.34),xyz(.05,.42,.19),hardRed);
        m.box(xyz(3.76,s*1.192,2.17),xyz(1.39,.024,.682),glass,.5f);
        m.box(xyz(3.31,s*1.214,2.175),xyz(.074,.04,.743),ink);
        m.box(xyz(4.39,s*1.365,2.09),xyz(.066,.28,.065),ink);
        m.box(xyz(4.39,s*1.49,2.21),xyz(.121,.134,.371),ink);
        m.rod(xyz(3.51,s*.89,2.72),xyz(3.51,s*.89,2.938),.113,amber,10);
        lettering(m,"SUZUKA",xyz(-3.14,s*1.187,1.81),xyz(-s*1.68,0),xyz(0,0,.266),cream);
    }
    m.box(xyz(3.812,0,1.884),xyz(1.61,2.368,1.461),gold);
    m.box(xyz(3.79,0,2.651),xyz(1.79,2.45,.148),cream);
    m.box(xyz(4.625,0,2.166),xyz(.037,2.229,.678),glass,.47f);
    m.box(xyz(4.652,0,2.166),xyz(.031,.097,.71),ink);
    m.box(xyz(4.545,0,.884),xyz(.238,2.644,.265),slate);
    return m;
}

Builder craneUpper()
{
    Builder m;
    for (int i=0;i<3;++i) m.rod(xyz(0,0,1.59+.09*i),xyz(0,0,1.68+.09*i),i==1 ? .96 : 1.04,i==1 ? steel : ink,20);
    m.box(xyz(0,-.24,2.065),xyz(2.78,3.83,.41),gold);
    m.box(xyz(0,-.24,2.225),xyz(2.8,3.85,.09),slate);
    m.box(xyz(0,-1.92,2.33),xyz(2.86,1.02,.12),ink);
    m.box(xyz(0,-1.92,2.76),xyz(2.86,1.02,.74),hardRed);
    m.box(xyz(0,-1.92,3.165),xyz(2.86,1.02,.07),slate);
    m.rod(xyz(-.31,1.52,2.30),xyz(.31,1.52,2.30),.09,steel);
    for (int s:{-1,1}) {
        m.box(xyz(s*.22,1.48,2.35),xyz(.09,.39,.20),gold);
        m.box(xyz(s*.54,-.69,2.65),xyz(.19,1.26,.76),gold);
        m.rod(xyz(s*.44,-.69,2.98),xyz(s*.64,-.69,2.98),.30,gold,16);
        m.rod(xyz(s*.63,-.69,2.98),xyz(s*.71,-.69,2.98),.15,steel,14);
        m.rod(xyz(s*.49,-1.76,3.17),xyz(s*.57,-1.76,3.17),.36,ink,20);
        for (int i=0;i<3;++i) {
            const double x=s*(.04+i*.32);
            m.face(cream,{xyz(x,-2.434,3.10),xyz(x+.16*s,-2.434,3.10),xyz(x+.39*s,-2.434,2.42),xyz(x+.23*s,-2.434,2.42)});
        }
    }
    m.rod(xyz(-.51,-1.76,3.17),xyz(.51,-1.76,3.17),.28,slate,16);
    for (int i=-5;i<5;++i) m.rod(xyz(i*.1,-1.76,3.17),xyz(i*.1+.045,-1.76,3.17),.289,ink,16);
    m.box(xyz(1.03,-.14,2.66),xyz(.77,2.37,.79),gold);
    m.box(xyz(1.03,-.14,3.10),xyz(.8,2.39,.08),slate);
    m.rod(xyz(1.15,-1,3.14),xyz(1.15,-1,3.68),.092,ink);
    m.box(xyz(-1.01,.50,2.46),xyz(.78,1.41,.36),gold);
    m.box(xyz(-1.01,.50,3.63),xyz(.83,1.42,.13),gold);
    m.box(xyz(-1.01,1.19,3.1),xyz(.75,.064,.91),glass,.72f);
    m.box(xyz(-1.42,.50,3.10),xyz(.048,1.35,.91),glass,.72f);
    m.box(xyz(-.60,.50,3.10),xyz(.048,1.35,.91),glass,.72f);
    m.box(xyz(-1.01,-.14,3.10),xyz(.77,.064,.91),slate);
    return m;
}

Builder craneBoom(unsigned index)
{
    Builder m;
    const double w=std::array{.82,.66,.49,.34}[index],length=index ? 8 : 8.3;
    auto sleeve=[&](double start,double end,double extra,unsigned paint) {
        const double a=w/2+extra,b=.595*w+extra,c=.12*w;
        const std::array<CircuitPoint,8> profile{{{-a+c,-b},{a-c,-b},{a,-b+c},{a,b-c},
                                                {a-c,b},{-a+c,b},{-a,b-c},{-a,-b+c}}};
        std::array rings{Builder::Ring{{},paint},Builder::Ring{{},paint}};
        for (auto p:profile) {
            rings[0].points.push_back(xyz(p.x,end,p.y));
            rings[1].points.push_back(xyz(p.x,start,p.y));
        }
        m.loft(rings,.24f);
    };
    sleeve(-length,0,0,index<2 ? gold : slate);
    sleeve(-.31,0,.055,hardRed);
    sleeve(-.44,-.31,.02,cream);
    sleeve(-.07,.025,.06,ink);
    if (!index) m.rod(xyz(-.29,5.5-8.3,-.44),xyz(.29,5.5-8.3,-.44),.13,steel);
    for (int s:{-1,1}) {
        const double x=s*w/2;
        m.rod(xyz(x,-length,-.37*w),xyz(x,-.4,-.37*w),.0175,steel);
        for (double z:{-.34*w,.34*w}) m.rod(xyz(x,-.18,z),xyz(x+s*.08,-.18,z),.038,steel,6);
        if (!index) {
            m.box(xyz(x+s*.012,-length/2,.04),xyz(.018,5.36,.59),ink);
            lettering(m,"RECOVERY",xyz(x+s*.024,-length/2,.04),xyz(0,s*4.9),xyz(0,0,.38),cream);
        }
    }
    return m;
}

Builder craneHead()
{
    Builder m;
    for (int s:{-1,1}) {
        const auto x=s*.17;
        m.rod(xyz(x-.065,.12),xyz(x+.065,.12),.17,ink,16);
        m.box(xyz(s*.30,-.05,.05),xyz(.09,.74,.57),gold);
    }
    m.rod(xyz(-.40,.12),xyz(.40,.12),.079,steel);
    m.box(xyz(0,-.18,.27),xyz(.57,.2,.14),slate);
    m.rod(xyz(0,-.18,.34),xyz(0,-.18,.64),.09,hardRed);
    return m;
}

Builder craneBlock()
{
    Builder m;
    constexpr double z=1.31;
    m.rod(xyz(0,-.18,z),xyz(0,.18,z),.17,ink,16);
    for (int s:{-1,1}) {
        m.box(xyz(0,s*.19,z-.2),xyz(.62,.10,.71),gold);
        for (int i=0;i<3;++i) {
            const auto x=s*(-.30+i*.19);
            m.face(ink,{xyz(x,s*.245,z-.36),xyz(x+.12*s,s*.245,z-.10),
                        xyz(x+.22*s,s*.245,z-.10),xyz(x+.10*s,s*.245,z-.36)});
        }
    }
    m.rod(xyz(0,0,z-.69),xyz(0,0,z-.48),.18,ink);
    m.rod(xyz(0,0,z-.76),xyz(0,0,z-.69),.115,steel);
    constexpr std::array<CircuitPoint,13> hook{{{0,.69},{0,.87},{-.05,.94},{-.14,1.01},{-.19,1.10},{-.18,1.20},
        {-.12,1.28},{-.07,1.31},{.07,1.31},{.16,1.28},{.22,1.21},{.24,1.12},{.28,1.06}}};
    for (std::size_t i=1;i<hook.size();++i) {
        const auto a=hook[i-1],b=hook[i];
        const auto r=i<=8 ? .067 : .066-.009*(i-8);
        m.rod(xyz(a.x,0,z-a.y),xyz(b.x,0,z-b.y),r,steel,12,.48f);
        m.ball(xyz(a.x,0,z-a.y),xyz(r,r,r),steel,8,4,.48f);
    }
    return m;
}

void crossMark(Builder& m,Vec p,Vec x,Vec y)
{
    m.face(green,{p-x*.5f-y*.16f,p+x*.5f-y*.16f,p+x*.5f+y*.16f,p-x*.5f+y*.16f});
    m.face(green,{p-x*.16f-y*.5f,p+x*.16f-y*.5f,p+x*.16f+y*.5f,p-x*.16f+y*.5f});
}

Builder vehicle(bool van,bool japan=false)
{
    Builder m;
    const double w=van ? 1.0 : .91, r=van ? .346 : .306, rear=van ? -2.57 : -2.29, front=van ? 2.51 : 2.29;
    const auto axles=van ? std::array{-1.61,1.66} : std::array{-1.39,1.36};
    const auto arch=r+.058, top=2*r+.085;
    m.box(xyz(0,0,.38),xyz(front-rear-.1,2*w-.57,.32),ink);
    for (int s:{-1,1}) {
        const double y=s*w;
        const std::array<CircuitPoint,3> sections{{{rear,axles[0]-arch},{axles[0]+arch,axles[1]-arch},{axles[1]+arch,front}}};
        for (auto p:sections) {
            m.box(xyz((p.x+p.y)/2,s*(w-.16),(top+.21)/2),xyz(p.y-p.x,.32,top-.21),cream);
            m.box(xyz((p.x+p.y)/2,y,.245),xyz(p.y-p.x,.012,.064),slate);
        }
        for (auto a:axles) {
            for (int j=0;j<14;++j) {
                auto rim=[&](int k){return xyz(a+arch*std::cos(pi*k/14),y,r+arch*std::sin(pi*k/14));};
                const auto lo=rim(j),hi=rim(j+1);
                if (s>0) m.face(cream,{lo,hi,xyz(hi.x,y,top),xyz(lo.x,y,top)});
                else m.face(cream,{hi,lo,xyz(lo.x,y,top),xyz(hi.x,y,top)});
                m.rod(lo,hi,.019,slate,6,.12f);
            }
        }
        m.box(xyz(front+.056,s*.656,.595),xyz(.024,.33,.158),0xFAF3D8,.95f);
        m.box(xyz(front+.057,s*.855,.595),xyz(.025,.055,.168),orange,.8f);
        m.box(xyz(rear-.045,s*.78,van?.90:.59),xyz(.037,.24,.185),hardRed,.9f);
    }
    m.box(xyz(front-.06,0,.38),xyz(.28,2*w+.06,.155),slate);
    m.box(xyz(front-.11,0,.58),xyz(.24,2*w,.29),cream);
    m.box(xyz(front+.021,0,.596),xyz(.038,.87,.217),ink);
    for (int i=0;i<4;++i) m.box(xyz(front+.044,0,.52+.049*i),xyz(.017,.84,.012),metal);
    const double screenLow=van ? 1.11 : .851,roof=van ? 1.99 : 1.472;
    const double cowl=van ? 2.042 : 1.067,cap=van ? 1.693 : .395;
    const double back=van ? .296 : -1.19;
    m.box(xyz((cap+back)/2,0,roof),xyz(cap-back+.07,van ? 1.80 : 1.56,.082),cream);
    m.face(glass,{xyz(cowl,-w*.927,screenLow),xyz(cowl,w*.927,screenLow),
                  xyz(cap,w*.83,roof),xyz(cap,-w*.83,roof)},.66f);
    for (int s:{-1,1}) {
        m.rod(xyz(cowl,s*w*.927,screenLow),xyz(cap,s*w*.83,roof),van ? .066 : .052,cream,8);
        m.rod(xyz(back,s*w*.96,screenLow),xyz(back,s*w*.88,roof),.066,cream,8);
        if (van) {
            m.box(xyz(-1.083,s*.934,1.536),xyz(2.97,.131,1.608),cream);
            m.box(xyz(-1.08,s*1.003,1.18),xyz(2.97,.021,.183),orange);
            m.box(xyz(-1.08,s*1.003,1.034),xyz(2.97,.021,.054),green);
            m.box(xyz(-1.08,s*1.003,2.19),xyz(2.97,.023,.075),green);
            lettering(m,"AMBULANCE",xyz(-1.087,s*1.018,1.894),xyz(-s*2.535,0),xyz(0,0,.297),green);
            lettering(m,japan?"SUZUKA":"ADELAIDE",xyz(-1.676,s*1.018,1.479),xyz(-s*1.272,0),xyz(0,0,.142),ink);
            crossMark(m,xyz(-.346,s*1.018,1.514),xyz(-s*.373,0),xyz(0,0,.373));
            m.box(xyz(1.433,s*.958,.969),xyz(2.156,.076,.394),cream);
            m.box(xyz(1.44,s*.999,.951),xyz(2.133,.025,.112),orange);
            m.face(glass,{xyz(back,s*.956,1.174),xyz(cowl,s*.95,1.174),xyz(cap,s*.84,1.925),xyz(back,s*.87,1.925)},.66f);
        } else {
            m.box(xyz(-.892,s*.917,.785),xyz(.872,.011,.169),teal);
            m.box(xyz(1.508,s*.917,.79),xyz(1.55,.013,.081),teal);
            m.box(xyz(-.458,s*.851,1.142),xyz(.093,.079,.677),slate);
            m.face(glass,{xyz(-1.755,s*.859,.899),xyz(-.454,s*.889,.937),
                          xyz(-.454,s*.78,1.43),xyz(-1.19,s*.743,1.472)},.63f);
        }
    }
    if (van) {
        m.box(xyz(-1.087,0,2.39),xyz(2.965,1.99,.153),cream);
        m.box(xyz(-1.05,0,.59),xyz(3.04,1.90,.20),steel);
        m.box(xyz(-2.619,0,.443),xyz(.288,1.954,.126),slate);
        m.box(xyz(-2.653,0,.517),xyz(.195,1.394,.025),metal);
        m.box(xyz(2.232,0,.911),xyz(.554,1.988,.407),cream);
        crossMark(m,xyz(-1.658,0,2.471),xyz(.887,0),xyz(0,.887));
        for (int s:{-1,1}) m.rod(xyz(-2.56,s*.22,.733),xyz(-.68,s*.22,.733),.023,metal);
    } else {
        m.box(xyz(1.51,0,.772),xyz(1.56,1.82,.151),cream);
        m.box(xyz(-1.371,0,.801),xyz(1.838,1.82,.21),cream);
        m.box(xyz(-2.28,0,.587),xyz(.063,1.80,.23),ink);
        m.face(glass,{xyz(-1.756,-.859,.899),xyz(-1.756,.859,.899),xyz(-1.156,.737,1.473),xyz(-1.156,-.737,1.473)},.66f);
        crossMark(m,xyz(1.61,0,.852),xyz(.68,0),xyz(0,.68));
        lettering(m,"MEDICAL",xyz(1.05,0,.852),xyz(0,1.15),xyz(-.16,0),green);
    }
    return m;
}

Builder door(bool van,int s)
{
    Builder m;
    if (van) {
        const double y=s*(.395-.94);
        m.box(xyz(0,y,1.465),xyz(.074,.786,1.556),cream);
        m.box(xyz(-.044,y,1.814),xyz(.028,.654,.543),ink);
        m.box(xyz(-.06,y,1.814),xyz(.014,.601,.486),glass,.67f);
        m.box(xyz(-.04,y,1.18),xyz(.018,.784,.183),orange);
        m.box(xyz(-.04,y,1.034),xyz(.018,.784,.054),green);
        m.box(xyz(-.057,s*(.11-.94),1.37),xyz(.045,.153,.06),ink);
        crossMark(m,xyz(-.074,y,1.815),xyz(0,-.304),xyz(0,0,.304));
        for (double z:{.885,2.03}) m.rod(xyz(0,0,z-.088),xyz(0,0,z+.088),.043,ink);
    } else {
        constexpr double x=.152-.73;
        m.box(xyz(x,-s*.011,.677),xyz(1.155,.047,.504),cream);
        m.box(xyz(x,s*.015,.752),xyz(1.154,.022,.161),teal);
        m.box(xyz(x,s*.015,.625),xyz(1.154,.021,.041),orange);
        m.box(xyz(x,s*.023,.883),xyz(1.154,.026,.038),slate);
        m.box(xyz(-.277-.73,s*.039,.868),xyz(.161,.026,.036),metal);
        lettering(m,"DOCTOR",xyz(x,s*.029,.752),xyz(-s*.846,0),xyz(0,0,.122),cream);
        m.rod(xyz(-1.142,-s*.010,.892),xyz(-1.142,-s*.144,1.415),.024,ink);
        m.face(glass,{xyz(-1.142,-s*.01,.892),xyz(.336,-s*.065,.893),xyz(-.331,-s*.16,1.415),xyz(-1.142,-s*.144,1.415)},.68f);
    }
    return m;
}

Builder stretcher()
{
    Builder m;
    m.box(xyz(0,0,-.026),xyz(1.92,.511,.041),amber);
    for (auto panel:{CircuitPoint{-.688,.487},CircuitPoint{-.147,.578},CircuitPoint{.556,.805}}) {
        m.box(xyz(panel.x,0,.021),xyz(panel.y,.496,.071),0x1D776E);
        m.box(xyz(panel.x,0,.05),xyz(panel.y-.009,.487,.039),0x60BDB3);
    }
    m.box(xyz(-.714,0,.079),xyz(.36,.421,.026),white);
    for (int side:{-1,1}) {
        const auto y=side*.26;
        m.rod(xyz(-1.039,y),xyz(1.039,y),.023,metal,10);
        for (int s:{-1,1}) {
            const auto x=s*.727;
            m.box(xyz(x,y*.78,-.082),xyz(.101,.055,.092),metal);
            m.rod(xyz(x,side*.159,-.13),xyz(x,side*.221,-.13),.06,ink,12);
            m.rod(xyz(x,side*.213,-.13),xyz(x,side*.225,-.13),.035,metal,12);
            m.rod(xyz(s*.905,y),xyz(s*1.046,y),.029,ink);
            m.rod(xyz(s*.899,y),xyz(s*.923,y),.031,amber);
            m.box(xyz(s*.607,y,.008),xyz(.114,.047,.073),amber);
            m.rod(xyz(s*.607,y,.01),xyz(s*.607,y,.178),.019,metal,8,.35f,false);
        }
        m.rod(xyz(-.611,y,.175),xyz(.611,y,.175),.021,metal);
        m.rod(xyz(-.29,y,.175),xyz(.29,y,.175),.027,amber,9);
        m.rod(xyz(0,y,.013),xyz(0,y,.175),.017,metal,8,.35f,false);
        m.rod(xyz(side*1.017,-.262),xyz(side*1.017,.262),.021,ink);
    }
    return m;
}

Builder tractor(bool heavy)
{
    Builder m;
    if (heavy) {
        m.box(xyz(0,0,.438),xyz(5.12,1.353,.361),ink);
        m.box(xyz(0,0,.72),xyz(5.09,1.994,.119),navy);
        m.box(xyz(-2.4,0,.32),xyz(.57,.214,.168),metal);
        m.rod(xyz(-2.654,0,.225),xyz(-2.654,0,.441),.055,gold);
        for (double x:{-1.84,-1.02,1.65}) m.rod(xyz(x,-.88,.346),xyz(x,.88,.346),.088,metal,12);
        m.box(xyz(1.636,0,.971),xyz(1.817,1.988,.434),gold);
        m.box(xyz(1.596,0,1.248),xyz(1.753,1.996,.175),navy);
        m.box(xyz(.783,0,1.855),xyz(.116,1.951,1.09),navy);
        m.box(xyz(1.582,0,2.455),xyz(1.797,2.05,.121),gold);
        m.box(xyz(1.582,0,2.387),xyz(1.816,2.048,.042),ink);
        m.box(xyz(2.535,0,1.014),xyz(.064,1.248,.417),ink);
        m.box(xyz(2.534,0,.517),xyz(.22,2.05,.23),navy);
        lettering(m,"RECOVERY",xyz(2.482,0,1.251),xyz(0,1.122),xyz(0,0,.118),cream);
        for (int i=0;i<6;++i) m.box(xyz(2.571,0,.871+.058*i),xyz(.035,1.206,.019),metal);
        for (int i=0;i<12;++i) m.box(xyz(-2.298+i*.392,0,.777),xyz(.206,1.954,.012),0x53626a);
        for (int s:{-1,1}) {
            m.box(xyz(1.552,s*.48,1.287),xyz(.442,.474,.084),slate);
            m.box(xyz(1.303,s*.48,1.564),xyz(.077,.448,.532),ink);
            m.box(xyz(1.301,s*.48,1.894),xyz(.111,.263,.15),steel);
            m.rod(xyz(2.418,s*.947,1.25),xyz(2.229,s*.947,2.42),.058,gold);
            m.box(xyz(.855,s*.947,1.85),xyz(.128,.111,1.166),gold);
            m.box(xyz(1.595,s*.992,1.12),xyz(1.36,.018,.063),cream);
            lettering(m,"RECOVERY",xyz(1.621,1.003*s,1.253),xyz(-s*1.277,0),xyz(0,0,.128),cream);
            m.box(xyz(1.086,s*1.011,1.09),xyz(.183,.042,.041),ink);
            m.box(xyz(1.006,s*.885,.515),xyz(.472,.281,.131),metal);
            m.box(xyz(1.006,s*.885,.323),xyz(.472,.281,.087),navy);
            m.rod(xyz(2.28,s*.947,1.53),xyz(2.214,s*1.135,1.708),.018,metal);
            m.box(xyz(2.196,s*1.135,1.73),xyz(.076,.156,.324),rubber);
            m.box(xyz(2.575,s*.805,.988),xyz(.049,.29,.16),cream,.85f);
            for (int i=0;i<4;++i) m.box(xyz(.084,.979*s,.372+i*.066),xyz(.951,.025,.024),metal);
            m.box(xyz(.184,s*.28,1.051),xyz(.339,.111,.56),gold);
            m.rod(xyz(-.42,s*.22,.85),xyz(-.93,s*.089,1.327),.061,hardRed);
            m.rod(xyz(-.93,s*.089,1.327),xyz(-1.14,s*.068,1.56),.037,metal);
            m.rod(xyz(1.281,s*.624,2.514),xyz(1.281,s*.624,2.59),.125,ink);
            m.rod(xyz(1.281,s*.624,2.59),xyz(1.281,s*.624,2.753),.109,orange);
        }
        m.rod(xyz(.206,0,1.197),xyz(-2.225,0,1.916),.168,gold,8);
        m.rod(xyz(-2.02,0,1.857),xyz(-2.646,0,2.041),.097,navy,8);
        m.rod(xyz(-2.64,-.122,2.035),xyz(-2.64,.122,2.035),.119,metal,14);
        m.rod(xyz(-2.744,0,2.033),xyz(-2.692,0,.42),.018,ink,8);
        m.rod(xyz(-2.692,0,.43),xyz(-2.658,0,.336),.037,gold,8);
        return m;
    }
    m.box(xyz(0,0,.31),xyz(2.47,1.05,.30),ink);
    m.box(xyz(.78,0,.67),xyz(.81,1.03,.53),gold);
    m.box(xyz(1.19,0,.68),xyz(.04,.61,.38),ink);
    m.box(xyz(-.98,0,.65),xyz(.46,1.03,.40),gold);
    m.box(xyz(-.36,0,.61),xyz(.50,.50,.27),ink);
    m.box(xyz(-.62,0,.88),xyz(.12,.49,.56),ink);
    m.box(xyz(-.11,0,1.88),xyz(1.57,1.25,.083),white);
    m.box(xyz(-.11,0,1.81),xyz(1.46,1.16,.062),ink);
    for (int i=0;i<6;++i) m.box(xyz(1.22,0,.526+i*.06),xyz(.02,.59,.012),metal);
    for (int s:{-1,1}) {
        const double y=s*.54;
        for (double x:{-.77,.78}) {
            m.box(xyz(x,y,.688),xyz(.83,.34,.075),gold);
            m.box(xyz(x,y*1.25,.808),xyz(.80,.046,.17),hardRed);
        }
        m.box(xyz(.04,y,.263),xyz(.68,.29,.07),metal);
        m.rod(xyz(-.74,y,.64),xyz(-.74,y,1.88),.035,ink);
        m.rod(xyz(.52,y,.64),xyz(.42,y,1.87),.029,ink);
        m.rod(xyz(1.18,.79*y,.77),xyz(1.24,.79*y,.77),.081,white,12);
    }
    m.rod(xyz(.38,0,.57),xyz(.116,0,1.07),.034,ink);
    m.rod(xyz(0,0,1.92),xyz(0,0,2.02),.106,ink,16);
    m.rod(xyz(0,0,2.02),xyz(0,0,2.14),.089,orange,16,.85f);
    return m;
}

void rescueHardware(std::map<Model,std::vector<Vertex>>& meshes)
{
    auto save=[&](Part key,Builder b,unsigned id=0){meshes.emplace(Model{key,id},std::move(b.data));};
    for (unsigned kind=0;kind<3;++kind) save(Part::flagpole,flagpole(kind),kind);
    save(Part::safetyBoard,safetyBoard());
    save(Part::extinguisher,extinguisher());
    save(Part::nozzle,nozzle());
    save(Part::blanket,blanket());
    save(Part::radio,radio());
    Builder bag;
    bag.ball(xyz(0,0,-.19),xyz(.13,.20,.19),0x414D53,9,6);
    bag.rod(xyz(0,-.10,-.04),xyz(0,.10,-.04),.015,ink);
    bag.box(xyz(0,0,-.09),xyz(.21,.19,.03),amber);
    save(Part::debrisBag,std::move(bag));
    save(Part::tyre,tyre(.306,.135,true),0);
    save(Part::tyre,tyre(.344,.198,true),1);
    save(Part::vehicleWheel,tyre(.306,.136,false),0);
    save(Part::vehicleWheel,tyre(.346,.140,false),1);
    save(Part::tractor,tractor(false));
    save(Part::heavyTruck,tractor(true));
    Builder drawbar;
    drawbar.rod({},xyz(0,1),.033,gold);
    drawbar.rod(xyz(0,.05),xyz(0,.26),.043,ink);
    save(Part::drawbar,std::move(drawbar));
    save(Part::craneCarrier,craneCarrier());
    Builder jackLeg,pad;
    jackLeg.rod({},xyz(0,1),.112,metal,10);
    pad.box(xyz(0,0,-.114),xyz(.846,.846,.22),slate);
    pad.rod({},xyz(0,0,.098),.327,steel,12);
    save(Part::outriggerJack,std::move(jackLeg));
    save(Part::outriggerPad,std::move(pad));
    save(Part::craneUpper,craneUpper());
    for (unsigned i=0;i<4;++i) save(Part::craneBoom,craneBoom(i),i);
    save(Part::craneHead,craneHead());
    save(Part::craneBlock,craneBlock());
    Builder line,piston,cylinder,web,link,clip;
    line.rod({},xyz(0,1),.024,ink,10);
    piston.rod({},xyz(0,1),.105,steel,12,.6f);
    cylinder.rod({},xyz(0,2.76),.17,gold,12);
    cylinder.rod(xyz(0,2.63),xyz(0,2.77),.185,ink,12);
    web.box(xyz(0,.5),xyz(.08,1,.013),0xFF601D,.16f);
    for (int s:{-1,1}) web.box(xyz(s*.031,.5),xyz(.006,.996,.015),0x912619);
    web.box(xyz(0,.072),xyz(.083,.112,.018),gold);
    for (int i=0;i<20;++i) {
        const auto loop=[](int i){return xyz(.102*std::cos(tau*i/20),0,-.043+.126*std::sin(tau*i/20));};
        link.rod(loop(i),loop(i+1),.019,metal);
    }
    link.rod(xyz(-.089,0,-.147),xyz(.089,0,-.147),.025,ink);
    clip.box({},xyz(.118,.066,.095),ink);
    clip.rod(xyz(-.072,0),xyz(.072,0),.031,metal);
    clip.box(xyz(0,.032),xyz(.065,.023,.046),red);
    save(Part::cable,std::move(line));save(Part::piston,std::move(piston));save(Part::cylinder,std::move(cylinder));
    save(Part::webbing,std::move(web));save(Part::masterLink,std::move(link));save(Part::quickPin,std::move(clip));
    save(Part::responseCar,vehicle(false));save(Part::ambulance,vehicle(true));
    save(Part::ambulance,vehicle(true,true),1);
    for (int i=0;i<2;++i) {
        save(Part::responseDoor,door(false,2*i-1),unsigned(i));
        save(Part::ambulanceDoor,door(true,2*i-1),unsigned(i));
        Builder lamps;
        lamps.box({},xyz(.20,.87,.07),ink);
        lamps.box(xyz(0,-.27,.057),xyz(.17,.34,.13),i==0 ? 0xEA221B : 0xFF4434,.88f);
        lamps.box(xyz(0,.27,.057),xyz(.17,.34,.13),i==0 ? 0x476DC8 : 0x175ACDu,.88f);
        save(Part::beacon,std::move(lamps),unsigned(i));
    }
    save(Part::stretcher,stretcher());
    Builder straps;
    for (double x:{-.27,.26,.64}) {
        const auto a=xyz(x,-.249,.09),b=xyz(x,-.09,.30),c=xyz(x,.08,.30),d=xyz(x,.249,.09);
        straps.box(blend(b,c,.5),xyz(.056,.052,.019),metal);
        straps.rod(a,b,.015,ink);straps.rod(b,c,.016,ink);straps.rod(c,d,.015,ink);
    }
    save(Part::straps,std::move(straps));
}

void pitTools(std::map<Model,std::vector<Vertex>>& meshes)
{
    auto save=[&](Part key,Builder b){meshes.emplace(Model{key,0},std::move(b.data));};
    Builder paddle,gun,socket,hose,jack,handle;
    paddle.rod(xyz(0,0,.02),xyz(0,0,1.63),.014,cream,10);
    paddle.rod({},xyz(0,0,.04),.018,rubber);
    paddle.rod(xyz(0,-.021,1.78),xyz(0,.021,1.78),.166,0xDA3524,28);
    lettering(paddle,"STOP",xyz(0,-.022,1.78),xyz(.25,0),xyz(0,0,.10),cream);
    lettering(paddle,"STOP",xyz(0,.022,1.78),xyz(-.25,0),xyz(0,0,.10),cream);
    const std::array gunRings{Builder::Limb{-.350,.036,slate},Builder::Limb{-.340,.049,steel},
        Builder::Limb{-.326,.054,steel},Builder::Limb{-.315,.060,metal},Builder::Limb{-.250,.060,metal},
        Builder::Limb{-.243,.056,slate},Builder::Limb{-.146,.054,metal},Builder::Limb{-.136,.049,metal},
        Builder::Limb{-.114,.040,steel},Builder::Limb{-.106,.034,metal}};
    for (std::size_t i=1;i<gunRings.size();++i) {
        const auto a=gunRings[i-1],b=gunRings[i];
        gun.limb(xyz(0,a.along),xyz(0,b.along),{{0,a.radius,a.paint},{1,b.radius,b.paint}},12);
    }
    for (double y:{-.232,-.217,-.202}) gun.rod(xyz(0,y),xyz(0,y+.006),.059,slate,12);
    gun.box(xyz(0,-.235,-.069),xyz(.026,.026,.039),slate);
    gun.rod(xyz(0,-.258,-.03),xyz(0,-.285,-.132),.031,metal,10);
    gun.rod(xyz(0,-.268,-.067),xyz(0,-.283,-.126),.032,rubber,10);
    gun.rod(xyz(0,-.285,-.127),xyz(0,-.285,-.143),.034,steel,10);
    gun.rod(xyz(0,-.285,-.143),xyz(0,-.285,-.165),.020,0xC49748);
    socket.rod(xyz(0,-.113),xyz(0,-.064),.021,steel,12);
    socket.rod(xyz(0,-.071),xyz(0,-.021),.027,metal,12);
    socket.rod(xyz(0,-.025),{},.023,slate,12);
    hose.rod({},xyz(0,1),.015,0xE0A83E,8,.19f);
    jack.box(xyz(0,-.275,.046),xyz(.176,.604,.036),slate);
    jack.box(xyz(0,-.517,.097),xyz(.166,.131,.079),steel);
    jack.rod(xyz(0,-.505,.108),xyz(0,-.085,.064),.032,metal);
    jack.rod(xyz(0,0,.056),xyz(0,0,.078),.044,hardRed,12);
    jack.rod(xyz(0,0,.078),xyz(0,0,.095),.059,rubber,16);
    for (int s:{-1,1}) {
        jack.box(xyz(s*.09,-.29,.068),xyz(.025,.565,.063),slate);
        for (double y:{-.061,-.529}) {
            const auto r=y<-.1 ? .049 : .043;
            jack.rod(xyz(s*.097,y,r),xyz(s*.134,y,r),r,slate,12);
            jack.rod(xyz(s*.133,y,r),xyz(s*.139,y,r),r*.77,metal,12);
        }
        handle.rod(xyz(s*.133,0),xyz(s*.198,-.60,.725),.018,ink,10);
        handle.rod(xyz(s*.107,0),xyz(s*.155,0),.032,steel,10);
    }
    handle.rod(xyz(-.207,-.60,.725),xyz(.207,-.60,.725),.016,steel);
    save(Part::lollipop,std::move(paddle));save(Part::wheelGun,std::move(gun));save(Part::socket,std::move(socket));
    save(Part::airHose,std::move(hose));save(Part::jack,std::move(jack));save(Part::jackHandle,std::move(handle));

    Builder rig,nozzle,port,fuelLine,stand;
    rig.box(xyz(0,0,.14),xyz(.49,.44,.08),slate);
    rig.rod(xyz(0,0,.19),xyz(0,0,.91),.197,0xB5452B,16);
    rig.rod(xyz(0,0,.91),xyz(0,0,.94),.163,metal,16);
    rig.rod(xyz(-.16,.11,.93),xyz(.02,.11,.93),.029,metal);
    rig.rod(xyz(-.12,-.13,.14),xyz(-.12,-.13,1.01),.018,metal);
    for (int side:{-1,1})
        rig.rod(xyz(side*.20,-.14,.09),xyz(side*.24,-.14,.09),.09,rubber,14);
    rig.rod(xyz(-.21,-.15,1.005),xyz(.18,-.15,1.005),.020,rubber);
    nozzle.rod(xyz(0,0),xyz(0,.31),.038,metal,12);
    nozzle.rod(xyz(0,.013),xyz(0,.099),.054,rubber,12);
    nozzle.rod(xyz(0,.223),xyz(0,.278),.054,steel,12);
    nozzle.rod(xyz(-.08,.055,.07),xyz(0,.07),.020,slate);
    nozzle.rod(xyz(.035,.147,.045),xyz(.035,.25,.045),.022,slate);
    port.rod(xyz(0,-.009),xyz(0,.013),.055,steel,16);
    port.rod(xyz(0,-.010),xyz(0,.014),.036,slate,16);
    fuelLine.rod({},xyz(0,1),.040,rubber,10,.16f);
    for (double y:{-.36,.36}) {
        stand.box(xyz(0,y,.20),xyz(.57,.044,.045),steel);
        stand.box(xyz(0,y,.72),xyz(.51,.047,.049),0xB8A683);
        for (int side:{-1,1}) {
            stand.rod(xyz(side*.24,y,.15),xyz(side*.17,y,.72),.016,steel);
            stand.rod(xyz(side*.25,y,.09),xyz(side*.28,y,.09),.064,rubber,10);
        }
    }
    stand.rod(xyz(.22,-.36,.31),xyz(.22,.36,.31),.015,slate);
    stand.rod(xyz(-.22,-.36,.31),xyz(-.22,.36,.31),.015,slate);
    save(Part::fuelRig,std::move(rig));save(Part::fuelNozzle,std::move(nozzle));
    save(Part::fuelPort,std::move(port));save(Part::fuelHose,std::move(fuelLine));
    save(Part::wingStand,std::move(stand));
}

} // namespace

void equipment(std::map<Model,std::vector<Vertex>>& meshes)
{
    rescueHardware(meshes);
    pitTools(meshes);
    garageEquipment(meshes);
    Builder board;
    constexpr unsigned alloy=0xC0C6BE,black=0x11161B;
    board.rod(xyz(0,0,-.315),xyz(0,0,.315),.019,alloy);
    for (int side:{-1,1}) {
        const double grip=side*.18,rail=side*.285;
        board.rod(xyz(0,0,grip-.073),xyz(0,0,grip+.073),.022,black);
        board.box(xyz(0,.268,rail),xyz(.041,.562,.037),alloy,.57f);
        board.box(xyz(0,.47,rail),xyz(.052,.12,.052),black);
        board.rod(xyz(-.03,.48,rail),xyz(.03,.48,rail),.011,alloy);
        board.box(xyz(0,1.055+side*.535,.15),xyz(.067,.033,1.162),alloy,.46f);
        for (double h:{.707,-.407})
            board.rod(xyz(-.036,1.055+side*.535,h),xyz(.036,1.055+side*.535,h),.009,black);
    }
    board.box(xyz(0,1.055,.15),xyz(.042,1.072,1.162),black,.055f);
    for (double h:{.387,.115,-.155}) board.box(xyz(0,1.055,h),xyz(.057,1.032,.012),0x707876,.38f);
    for (double h:{.716,-.416}) board.box(xyz(0,1.055,h),xyz(.063,1.03,.033),navy);
    board.box(xyz(0,1.055,.683),xyz(.05,1.03,.019),alloy);
    meshes.emplace(Model{Part::pitBoard,0},std::move(board.data));

    Builder step;
    for (double x:{-.396,.396}) {
        for (double y:{-.286,.278}) step.box(xyz(x,y,-.335),xyz(.056,.056,.623),0x525961);
        step.box(xyz(x,0,-.075),xyz(.064,.654,.085),alloy);
    }
    for (int i=0;i<4;++i)
        step.box(xyz(0,-.248+.163*i,-.024),xyz(.926,.156,.048),0x9A7250);
    step.box(xyz(0,-.426,-.324),xyz(.926,.225,.048),0x9A7250);
    meshes.emplace(Model{Part::pitBoardStep,0},std::move(step.data));
}

} // namespace df::personnel::detail

namespace df::adelaide {
void responseType(personnel::detail::Builder& b,std::string_view text,Vec centre,Vec width,Vec height,unsigned colour)
{
    if (!text.empty()) personnel::detail::lettering(b,text,centre,width*-1.f,height,colour);
}
} // namespace df::adelaide
