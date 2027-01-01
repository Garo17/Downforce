#include "personnel_internal.hpp"

namespace df::personnel::detail {
namespace {

struct Uniform {unsigned shirt,trim,yoke,trousers,seams,gloves,shoes;};
constexpr Uniform uniforms[]{
    {0xFF6419,0xFFF4D9,white,navy,0x49546B,0x684131,0x372E2A},
    {0xEF3721,0xFFEB4D,0xEF3721,red,0x1F2430,0x41444A,0x1F2430},
    {gold,white,0x223858,0x223858,ink,0xD59556,ink},
    {white,0x09545B,white,0x1D3C4A,ink,0x89D9EA,0x28333E},
    {0x0B7874,0xFFD970,white,0x1D3C4A,ink,0x89D9EA,0x28333E},
    {0xE4E7E8,0xC52D1A,0xE4E7E8,0xE4E7E8,0xB7B5B4,0x424F5C,0x343441},
    {0xF9851B,white,navy,navy,ink,0xC7B997,0x2C2B2D},
    {0xFAFAF4,gold,0xFAFAF4,navy,ink,navy,navy},
    {0xC52D1F,white,0x1B3043,0x1B3043,ink,0xFFE9BF,ink},
    {0x008672,white,0x008672,0x162D3A,0x22493E,white,0x1C2838},
    {0x096E61,white,0x1B2A4D,0x172846,0x152343,0x19514E,ink},
    {0x106758,0xF5F0E3,white,0x113F3A,white,white,ink},
};
static_assert(std::size(uniforms)==unsigned(Outfit::count));

struct Face {unsigned skin,hair;int jaw,nose;bool moustache;};
constexpr Face marshals[]{
    {0xD69A73,0x422E27,69,131,true},{0xEEAF86,0x82492D,58,125,false},
    {0xAC6D4C,0x291C1B,64,125,false},{0xE29C70,0x68605A,73,133,true},
    {0xF1BB95,0xAF7744,60,125,false},{0xBE855D,0x2A1D1C,67,121,false},{0x8E573D,0x1D1A1A,62,125,false},
};
constexpr Face firefighters[]{
    {0xBB7953,0x2B1915,69,125,true},{0xE5AC80,0x704427,62,125,false},
    {0xDF9264,0x533324,73,130,false},{0x865238,0x211A17,67,125,true},
    {0xE7B387,0x473A32,62,125,true},{0xCF8965,0x3E2518,72,125,false},
};
constexpr Face riggers[]{
    {0xC5835A,0x39251C,72,125,true},{0xE9AC80,0x704427,61,131,false},{0x99583F,0x241B21,65,125,false},
};
constexpr Face medics[]{
    {0xD89A70,0x5A4537,69,125,true},{0x8E5235,0x281D1C,64,125,false},
    {0xE6AB7B,0x84512C,60,125,false},{0xC17855,0x40281C,71,125,true},
};
constexpr Face extraction[]{
    {0xA36346,0x30231D,53,125,false},{0xDF9965,0x532F22,60,125,true},
};

struct HatRing {double z,width,depth,rake;unsigned paint;};
void crown(Builder& m,std::initializer_list<HatRing> rows,int sides,double shift=0)
{
    std::vector<Builder::Ring> rings;
    for (const auto row:rows) {
        auto& ring=rings.emplace_back(Builder::Ring{{},row.paint});
        for (int j=0;j<sides;++j) {
            const auto a=tau*j/sides;
            ring.points.push_back(xyz(row.width*std::cos(a),shift+row.depth*std::sin(a),row.z+row.rake*std::sin(a)));
        }
    }
    m.loft(rings,.18f);
}

void firefighterHelmet(Builder& m,bool backup)
{
    const unsigned paint=backup ? 0xFFBF1A : white;
    crown(m,{{.120,.121,.143,.038,ink},{.128,.153,.194,.054,ink},{.136,.154,.194,.054,paint},
             {.144,.128,.145,.042,paint},{.163,.124,.143,.033,0x831F18},{.178,.124,.142,.028,0xFFEB4D},
             {.221,.110,.129,.014,paint},{.255,.076,.096,.006,paint},{.266,.04,.053,0,paint}},18,-.011);
    const std::array crest{xyz(0,-.121,.211),xyz(0,-.069,.269),xyz(0,.047,.277),xyz(0,.115,.225)};
    for (std::size_t i=1;i<crest.size();++i) m.rod(crest[i-1],crest[i],.014,paint);
    m.ball(xyz(0,-.064,.056),xyz(.106,.07,.093),0x1F2430);
    for (int s:{-1,1}) {
        m.ball(xyz(s*.09,-.025,.069),xyz(.029,.079,.082),0x1F2430,8,5);
        m.rod(xyz(s*.093,.03,.094),xyz(s*.052,.066,.009),.013,ink);
        m.rod(xyz(s*.11,.017,.156),xyz(s*.129,.017,.156),.023,ink);
        m.rod(xyz(s*.13,.017,.156),xyz(s*.133,.017,.156),.012,metal);
    }
    const auto visor=backup ? std::array{.005,.051,.062,.067} : std::array{-.088,-.082,-.013,.007};
    const std::array colours{ink,0x25394Bu,0x537F94u};
    auto visorPoint=[](int i,double z) {return xyz(.12*std::sin(i*.213),.006+.139*std::cos(i*.213),.16+z*std::cos(i*.213));};
    for (int i=-7;i<7;++i) for (int j=0;j<3;++j)
        m.face(colours[j],{visorPoint(i,visor[j]),visorPoint(i+1,visor[j]),
                          visorPoint(i+1,visor[j+1]),visorPoint(i,visor[j+1])},.85f);
}

void pitHeadset(Builder& m,Outfit outfit,unsigned index,unsigned hair) {
    const auto crew=uniforms[unsigned(outfit)].shirt;
    m.ball(xyz(0,-.024,.16),xyz(.101,.111,.096),hair,14,9);
    for (int k=-3;k<=3;++k) {
        const double x=k*.021;
        m.ball(xyz(x,.081,.19-.006*std::abs(k)),xyz(.024,.031,.05+.002*((k+int(index))&3)),hair,9,5);
    }
    for (int s:{-1,1}) {
        m.rod(xyz(.093*s,-.023,.162),xyz(.045*s,-.019,.248),.014,ink,8);
        m.rod(xyz(.045*s,-.019,.248),xyz(0,-.019,.254),.014,ink,8);
        m.ball(xyz(.095*s,-.01,.108),xyz(.025,.054,.062),ink,12,6);
        m.ball(xyz(.112*s,-.01,.108),xyz(.014,.044,.05),crew,10,6);
        if (outfit==Outfit::catCrew) {
            const auto a=xyz(.012*s,.038,.225),b=xyz(.088*s,.012,.196);
            const auto c=xyz(.08*s,.028,.309),d=xyz(.06*s,-.053,.216);
            m.face(hair,{a,b,c});m.face(hair,{d,c,b});m.face(hair,{d,a,c});
            m.face(0xFFBDCA,{xyz(.036*s,.042,.232),xyz(.079*s,.026,.219),xyz(.075*s,.035,.289)});
            m.ball(xyz(.084*s,-.088,.115),xyz(.045,.044,.037),crew);
            m.ball(xyz(.117*s,-.095,.057),xyz(.054,.063,.096),hair);
            m.ball(xyz(.139*s,-.106,-.022),xyz(.032,.049,.061),hair);
        } else if (outfit==Outfit::schoolCrew) {
            for (int k=0;k<7;++k) {
                const auto x=s*(.078+.005*std::sin(k)+.006*(k%2));
                m.ball(xyz(x,-.065+.019*k,.107-.034*k),xyz(.029,.028,.034),hair,8,5);
            }
            m.ball(xyz(s*.091,.052,-.113),xyz(.028,.021,.016),0xAD4255);
            for(int k=0;k<10;++k) {
                auto lens=[&](int n){return xyz(.039*s+.031*std::cos(n*tau/10),.111,.117+.021*std::sin(n*tau/10));};
                m.rod(lens(k),lens(k+1),.0025,0x35274B,5);
            }
            m.rod(xyz(0,.111,.122),xyz(.012*s,.111,.119),.003,ink,5);
        } else {
            m.ball(xyz(.051*s,-.098,.179),xyz(.062,.056,.062),hair,12,6);
            for (int k=0;k<6;++k) {
                const auto a=.22*k;
                m.ball(xyz(s*.099*std::sin(a),.015,.154+.107*std::cos(a)),xyz(.025,.024,.031),white,9,5);
            }
        }
    }
    m.rod(xyz(-.11,.005,.11),xyz(-.051,.122,.064),.005,ink,7);
    m.ball(xyz(-.04,.12,.064),xyz(.015,.01,.01),ink,8,5);
}

Builder head(Outfit outfit,unsigned i)
{
    auto f=outfit==Outfit::fire ? firefighters[i%6] : outfit==Outfit::recovery ? riggers[i%3] :
        outfit==Outfit::extraction ? extraction[i%2] :
        outfit==Outfit::medic || outfit==Outfit::doctor ? medics[i%4] : marshals[i%7];
    if (outfit>=Outfit::catCrew) {
        constexpr unsigned hair[][4]={{0xEC85B2,0xCC5486,0xE9B5BC,0xC675AC},
                                      {0x302753,0x202442,0x463864,0x2B2949},
                                      {0xC28337,0x743A1F,0xE4AE5D,0x956037}};
        f.hair=hair[unsigned(outfit)-unsigned(Outfit::catCrew)][i%4];
        f.jaw=53;f.nose=117;f.moustache=false;
    }
    const double jaw=f.jaw,nose=f.nose;
    Builder m;
    struct Row {double z,tip,bridge,muzzle,cheek,width,back;};
    const Row rows[]{
        {0,82,81,79,68,36,12},{13,96,95,93,80,jaw-11,-13},{33,92,92,91,78,jaw,-37},
        {51,102,102,98,86,jaw+3,-57},{68,100,100,97,88,72,-78},{76,121,112,102,90,75,-91},
        {85,nose,118,100,93,78,-96},{103,116,104,96,92,81,-99},{121,107,97,91,86,80,-102},
        {140,105,103,101,94,81,-103},{167,98,97,96,88,83,-98},{203,75,74,73,67,72,-80},
        {225,41,40,38,27,46,-52},
    };
    std::vector<Builder::Ring> rings;
    for (const auto& row:rows) {
        auto& r=rings.emplace_back(Builder::Ring{{},f.skin});
        auto p=[&](double x,double y){return xyz(x*.001,y*.001,row.z*.001);};
        const std::array side{p(8,row.bridge),p(18,row.muzzle),p(row.width*.57,row.cheek),
            p(row.width*.87,row.cheek*.68),p(row.width,8),p(row.width*.87,row.back*.61),p(row.width*.55,row.back*.9)};
        r.points.push_back(p(0,row.tip));
        for (auto v:side) r.points.push_back(xyz(-v.x,v.y,v.z));
        r.points.push_back(p(0,row.back));
        r.points.insert(r.points.end(),side.rbegin(),side.rend());
    }
    m.loft(rings,.08f);
    for (int s:{-1,1}) {
        m.ball(xyz(s*.077,-.013,.105),xyz(.019,.032,.036),f.skin,8,5);
        m.ball(xyz(s*.032,.095,.118),xyz(.016,.006,.007),0xF4DCC0,8,4);
        m.ball(xyz(s*.031,.100,.119),xyz(.006,.004,.006),0x25191A,8,4);
        m.rod(xyz(s*.011,.107,.133),xyz(s*.056,.089,.139),.0045,f.hair,6);
        if (f.moustache) m.rod(xyz(0,.108,.059),xyz(s*.032,.093,.051),.008,f.hair,6);
    }
    m.rod(xyz(-.025,.099,.046),xyz(.025,.099,.046),.0025,0x784232,6);
    if (outfit>=Outfit::catCrew) {pitHeadset(m,outfit,i,f.hair);return m;}
    if (outfit==Outfit::fire) {firefighterHelmet(m,i%2!=0);return m;}
    if (outfit==Outfit::patient) {
        const std::array paint{0xF0F0EBu,0xD62614u,0xF0BA2Au,0x234A94u};
        crown(m,{{.018,.090,.113,0,paint[i%4]},{.056,.116,.125,0,paint[i%4]},
                 {.117,.117,.131,0,ink},{.164,.118,.129,0,ink},{.179,.116,.125,0,paint[i%4]},
                 {.221,.094,.101,0,paint[i%4]},{.251,.05,.059,0,paint[i%4]}},18);
        return m;
    }
    if (outfit==Outfit::recovery || outfit==Outfit::extraction) {
        const std::array paint{white,gold,0xED5627u};
        const auto tint=outfit==Outfit::extraction && i%2 ? 0xC52D1Fu : paint[i%3];
        crown(m,{{.138,.104,.115,.019,ink},{.143,.125,.157,.019,ink},{.152,.126,.157,.019,tint},
                 {.158,.112,.125,.019,tint},{.173,.111,.125,.019,navy},{.211,.102,.113,.019,tint},
                 {.249,.07,.081,.019,tint},{.259,.042,.055,.019,tint}},16);
        for (int s:{-1,1}) {
            m.rod(xyz(.03*s,-.088,.228),xyz(.03*s,-.04,.255),.008,tint,6);
            m.rod(xyz(.03*s,-.04,.255),xyz(.03*s,.06,.26),.008,tint,6);
        }
        m.box(xyz(0,.123,.205),xyz(.075,.009,.036),navy);
        return m;
    }
    m.ball(xyz(0,-.027,.161),xyz(.087,.089,.072),f.hair,12,6);
    if (outfit!=Outfit::marshal || i%5!=2) {
        const unsigned shade=outfit==Outfit::medic ? 0x0B7874 : white;
        const unsigned peak=outfit==Outfit::marshal && i%3 ? 0xFF6419 : navy;
        crown(m,{{.155,.087,.107,-.007,peak},{.165,.089,.109,-.007,shade},
                 {.201,.086,.093,0,shade},{.229,.061,.076,0,shade},{.235,.031,.042,0,shade}},14);
        m.ball(xyz(0,.094,.153),xyz(.082,.074,.008),peak,12,4);
    }
    if (i%5==0 || i%5==1 || i%5==3) {
        for (int s:{-1,1}) {
            m.box(xyz(s*.044,.104,.123),xyz(.063,.014,.035),ink,.4f);
            m.rod(xyz(s*.07,.108,.13),xyz(s*.088,-.037,.131),.004,ink);
        }
        m.rod(xyz(-.02,.109,.128),xyz(.02,.109,.128),.004,ink);
    }
    if (i%4==0) {
        for (int s:{-1,1}) m.rod(xyz(s*.082,-.013,.121),xyz(s*.106,-.013,.121),.036,ink,12,.18f);
        m.rod(xyz(-.102,.005,.11),xyz(-.048,.105,.065),.006,ink,8);
        m.ball(xyz(-.043,.11,.063),xyz(.013,.012,.009),ink,8,4);
    }
    return m;
}

void radio(Builder& m,Vec centre)
{
    m.box(centre,xyz(.077,.053,.139),ink,.19f);
    for (int j=0;j<4;++j) m.box(centre+xyz(0,.027,.022-j*.011),xyz(.055,.004,.005),0x525968);
    m.box(centre+xyz(0,.028,-.043),xyz(.036,.005,.01),0xF94E23);
    m.rod(centre+xyz(-.025,.004,.063),centre+xyz(-.036,.004,.219),.005,ink);
}

Builder torso(Outfit outfit,const Uniform& u)
{
    Builder m;
    m.ball({},xyz(.196,.144,.137),u.trousers);
    constexpr std::array<CircuitPoint,12> section{{{1,-.44},{1,.44},{.86,.79},{.62,1},{-.62,1},{-.86,.79},
        {-1,.44},{-1,-.44},{-.86,-.79},{-.62,-1},{.62,-1},{.86,-.79}}};
    const HatRing rows[]{
        {-.042,.177,.124,0,u.trousers},{.066,.185,.139,0,u.trousers},{.07,.187,.142,0,ink},
        {.11,.185,.141,0,u.seams},{.123,.18,.13,0,u.shirt},{.143,.194,.15,0,u.shirt},
        {.188,.184,.14,0,u.shirt},{.21,.189,.14,0,u.shirt},{.315,.20,.141,0,u.shirt},
        {.337,.214,.142,0,u.shirt},{.354,.216,.143,0,u.trim},{.452,.225,.143,0,u.yoke},
        {.471,.223,.141,0,u.trim},{.523,.214,.12,0,u.shirt},{.56,.111,.099,0,u.shirt},
    };
    std::vector<Builder::Ring> rings;
    for (const auto ring:rows) {
        auto& r=rings.emplace_back(Builder::Ring{{},ring.paint});
        for (const auto p:section) r.points.push_back(xyz(p.x*ring.width,p.y*ring.depth,ring.z));
    }
    m.loft(rings);
    m.rod(xyz(0,0,.54),xyz(0,0,.585),.086,u.shirt,10);
    m.limb(xyz(0,0,.55),xyz(0,.018,.662),{{0,.073,0xCA8C65},{1,.058,0xCA8C65}},10);
    m.box(xyz(0,.145,.09),xyz(.062,.014,.043),metal,.64f);
    m.box(xyz(0,.153,.09),xyz(.041,.006,.025),ink);
    m.box(xyz(0,.144,.32),xyz(.013,.01,.295),u.seams);
    if (outfit>=Outfit::catCrew) {
        if (outfit==Outfit::maidCrew) {
            m.box(xyz(0,.15,.27),xyz(.204,.013,.303),white);
            for (int s:{-1,1}) for (int i=0;i<8;++i) {
                m.ball(xyz(.099*s,.154,.155+i*.036),xyz(.025,.011,.026),white,9,5);
            }
        }
        const unsigned collar=outfit==Outfit::schoolCrew?0x152044:white;
        for (int s:{-1,1}) {
            m.face(collar,{xyz(0,.154,.434),xyz(s*.165,.137,.506),xyz(.084*s,.093,.566)});
            m.rod(xyz(0,.155,.429),xyz(s*.165,.139,.503),.008,white,6);
            m.ball(xyz(s*.031,.157,.44),xyz(.037,.017,.024),outfit==Outfit::schoolCrew?0xAC363D:gold);
        }
    }
    for (int s:{-1,1}) {
        m.box(xyz(.095*s,.143,.09),xyz(.021,.012,.06),u.trousers);
        m.box(xyz(.085*s,.145,.284),xyz(.091,.012,.082),u.shirt);
        m.box(xyz(.085*s,.153,.316),xyz(.102,.009,.024),u.trim);
    }
    if (outfit==Outfit::marshal || outfit==Outfit::wheel) {
        m.box(xyz(-.078,.144,.399),xyz(.084,.006,.061),navy);
        for (int i=0;i<4;++i) for (int j=0;j<3;++j) if ((i+j)%2==0)
            m.box(xyz(-.1035+i*.017,.148,.382+j*.017),xyz(.017,.002,.017),white);
        radio(m,xyz(-.138,.142,.118));
    }
    if (outfit==Outfit::fire || outfit==Outfit::recovery || outfit==Outfit::extraction) {
        for (int s:{-1,1}) {
            m.box(xyz(0,.148*s,.201),xyz(.305,.016,.041),u.trim);
            m.box(xyz(0,.158*s,.201),xyz(.302,.011,.015),white);
        }
        m.box(xyz(0,-.146,.397),xyz(.265,.014,.080),ink);
        for (int i=0;i<4;++i) m.box(xyz(-.088+i*.058,-.154,.397),xyz(.026,.007,.032),white);
    }
    if (outfit==Outfit::extraction) for (int s:{-1,1}) {
        m.box(xyz(0,.158*s,.215),xyz(.254,.017,.045),0xFFD737);
        m.box(xyz(0,.170*s,.215),xyz(.252,.006,.024),white);
        m.box(xyz(.124*s,.151,.295),xyz(.063,.032,.081),navy);
        m.box(xyz(.124*s,.169,.311),xyz(.053,.008,.021),white);
        m.rod(xyz(.124*s,.134,.447),xyz(.124*s,.073,.533),.02,0xFFD737);
    }
    if (outfit==Outfit::medic || outfit==Outfit::doctor) {
        const unsigned patch=outfit==Outfit::doctor ? 0x0B7874 : white;
        for (int s:{-1,1}) {
            m.box(xyz(.08,.147*s,.407),xyz(.080,.012,.080),patch);
            m.box(xyz(.08,.157*s,.407),xyz(.058,.010,.024),u.shirt);
            m.box(xyz(.08,.157*s,.407),xyz(.024,.010,.058),u.shirt);
        }
    }
    return m;
}

Builder shoe(const Uniform& u)
{
    constexpr std::array<CircuitPoint,10> outline{{{.055,-.047},{.063,.105},{.055,.188},{.036,.212},
        {-.036,.212},{-.060,.185},{-.064,.105},{-.054,-.047},{-.038,-.08},{.038,-.08}}};
    const std::array rows{Builder::Limb{0,.96,ink},Builder::Limb{.012,1,ink},Builder::Limb{.031,1,0x313743},
        Builder::Limb{.041,.99,u.shoes},Builder::Limb{.067,.95,u.shoes},Builder::Limb{.125,.77,u.shoes}};
    Builder m;
    std::vector<Builder::Ring> rings;
    for (const auto row:rows) {
        auto& r=rings.emplace_back(Builder::Ring{{},row.paint});
        for (const auto p:outline) r.points.push_back(xyz(p.x*row.radius,p.y,row.along-(row.along>.1 ? std::max(0.,p.y-.033)*.31 : 0)));
    }
    m.loft(rings);
    for (int s:{-1,1}) {
        for (double y:{.004,.049}) {
            const auto a=xyz(s*.061,y,.040),b=xyz(s*.064,y+.025,.040);
            const auto c=xyz(s*.049,y+.073,.116),d=xyz(s*.048,y+.047,.120);
            if (s>0) m.face(u.trim,{a,b,c,d}); else m.face(u.trim,{d,c,b,a});
        }
    }
    for (int i=0;i<4;++i) m.box(xyz(0,.056+.019*i,.12-.006*i),xyz(.071,.009,.01),u.seams);
    return m;
}

Builder glove(const Uniform& u,int sign)
{
    Builder m;
    m.ball({},xyz(.041,.05,.057),u.gloves,10,6,.16f);
    for (int j=0;j<4;++j) {
        const double z=(j-1.5)*.024;
        const double reach=std::array{.059,.074,.080,.071}[j];
        const auto middle=xyz(sign*.015,reach*.68,z);
        m.rod(xyz(sign*.018,.009,z),middle,.013,u.gloves,6,.13f);
        m.limb(middle,xyz(-sign*.031,reach*.47,z),{{-.18,.013,u.gloves},{.8,.0117,u.gloves},{1,.0066,u.gloves}},6);
    }
    m.rod(xyz(-sign*.016,-.019,.018),xyz(-sign*.037,.01,.043),.017,u.gloves,8);
    m.rod(xyz(-sign*.037,.01,.043),xyz(-sign*.047,.032,.022),.015,u.gloves,8);
    return m;
}

void garments(std::map<Model,std::vector<Vertex>>& meshes,Outfit outfit)
{
    const auto& u=uniforms[unsigned(outfit)];
    auto store=[&](Part part,Builder m,unsigned detail=0){meshes.emplace(Model{part,variant(outfit,detail)},std::move(m.data));};
    store(Part::shoe,shoe(u));
    store(Part::torso,torso(outfit,u));
    for (unsigned i=0;i<figuresPerRole;++i) store(Part::head,head(outfit,i),i);
    for (int i=0;i<2;++i) store(Part::glove,glove(u,2*i-1),unsigned(i));
    Builder leg;
    leg.limb({},xyz(0,shin),{{0,.068,u.shoes},{.18,.072,u.seams},{.23,.077,u.seams},{.26,.072,u.trousers},
        {.31,.081,u.trousers},{.37,.074,u.trousers},{.72,.093,u.trousers},{.88,.085,u.trousers},
        {.94,.098,u.trousers},{1.04,.092,u.trousers}});
    if (outfit==Outfit::fire || outfit==Outfit::recovery)
        leg.limb({},xyz(0,shin),{{0,.068,u.shoes},{.30,.083,u.shoes},{.34,.085,ink},{.415,.086,u.trim},
            {.484,.09,white},{.536,.092,u.trim},{.555,.091,u.shirt}},10);
    leg.ball(xyz(0,shin),xyz(.098,.104,.097),u.trousers,9,5);
    store(Part::shin,std::move(leg));
    Builder upperLeg;
    upperLeg.limb({},xyz(0,thigh),{{-.025,.097,u.trousers},{.11,.101,u.trousers},{.16,.094,u.trousers},
        {.21,.102,u.trousers},{.70,.119,u.trousers},{1.08,.106,u.trousers}},10);
    store(Part::thigh,std::move(upperLeg));
    Builder sleeve;
    sleeve.ball({},xyz(.094,.087,.088),u.yoke,9,5);
    sleeve.limb({},xyz(0,upperArm),{{-.1,.09,u.yoke},{.17,.097,u.yoke},{.34,.085,u.shirt},
        {.50,.089,u.trim},{.56,.089,u.shirt},{.73,.076,u.shirt},{.88,.079,u.shirt},{1.06,.061,u.shirt}});
    if (outfit==Outfit::extraction) for (double p:{.121,.143,.165})
        sleeve.rod(xyz(0,p-.012),xyz(0,p+.012),.093,p==.143 ? white : 0xFFD737,12,.09f,false);
    store(Part::upperArm,std::move(sleeve));
    Builder lower;
    lower.limb({},xyz(0,forearm-.023),{{-.12,.062,u.shirt},{.11,.076,u.shirt},{.33,.071,u.shirt},
        {.47,.067,u.shirt},{.61,.057,u.trim},{.75,.053,u.shirt},{.86,.051,u.seams},{1,.049,u.gloves}});
    store(Part::forearm,std::move(lower));
}

} // namespace

double workerFloor(std::span<const Instance> body)
{
    // Keep the tipping rig in contact with its ground plane. Bounds come from
    // the actual garments, including the helmet, shoes and both gloves.
    static const auto corners=[] {
        std::map<Model,std::vector<Vertex>> kit;
        garments(kit,Outfit::wheel);
        std::map<Model,std::array<Vec,8>> result;
        for (const auto& [key,triangles]:kit) {
            auto lo=triangles.front().position,hi=lo;
            for (const auto& v:triangles) for (int i=0;i<3;++i) {
                lo[i]=std::min(lo[i],v.position[i]);hi[i]=std::max(hi[i],v.position[i]);
            }
            for (int k=0;k<8;++k)
                result[key][k]=xyz((k&1?hi:lo)[0],(k&2?hi:lo)[1],(k&4?hi:lo)[2]);
        }
        return result;
    }();
    double lowest=1.e6;
    for (const auto& part:body) for (Vec vertex:corners.at(part.mesh))
        lowest=std::min(lowest,double(point(part.model,vertex).z));
    return lowest;
}
} // namespace df::personnel::detail

namespace df::personnel {

Kit::Kit()
{
    for (unsigned type=0;type<unsigned(detail::Outfit::count);++type) detail::garments(meshes_,detail::Outfit(type));
    detail::equipment(meshes_);
    detail::responseEquipment(meshes_);
}

} // namespace df::personnel
