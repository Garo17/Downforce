#include "adelaide_tv_scene.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <numbers>

namespace df::tv::scene {
namespace {

constexpr double tau=2*std::numbers::pi;
constexpr unsigned rubber=0x242832;

struct Ring {double z,x,y,shift;unsigned pigment;};

void clothing(Builder& m,std::initializer_list<Ring> rows)
{
    std::vector<Builder::Ring> rings;
    for (const auto& row:rows) {
        auto& ring=rings.emplace_back(Builder::Ring{{},row.pigment});
        for (int j=0;j<16;++j) {
            const double angle=j*tau/16.,c=std::cos(angle),s=std::sin(angle);
            ring.points.push_back(xyz(row.x*std::copysign(std::pow(std::abs(c),.74),c),
                row.shift+row.y*std::copysign(std::pow(std::abs(s),.79),s),row.z));
        }
    }
    m.loft(rings,.12f);
}

Builder torso(const Outfit& o)
{
    Builder m;
    const auto face=o.vest?o.trim:o.coat;
    clothing(m,{{-.088,.144,.108,-.024,o.trousers},{.04,.181,.143,-.008,o.trousers},
        {.094,.176,.127,0,o.trousers},{.106,.174,.131,0,graphite},{.132,.170,.126,.004,face},
        {.189,.175,.129,.006,face},{.25,.171,.12,.01,face},{.331,.197,.127,.013,face},
        {.385,.201,.133,.012,face},{.426,.214,.128,.008,face},{.451,.222,.127,.005,o.coat},
        {.506,.206,.112,-.005,o.coat},{.545,.154,.093,-.005,o.coat},{.554,.088,.081,.001,o.coat}});
    m.rod(xyz(0,0,.542),xyz(0,.010,.564),.084,o.coat,14);
    m.limb(xyz(0,.016,.55),xyz(0,.026,.625),{{0,.068,o.skin},{.42,.063,o.skin},{1,.053,o.skin}},13);
    if (o.tie) {
        const unsigned shirt=0xe9e3d2;
        m.face(shirt,{xyz(-.089,.104,.551),xyz(.088,.105,.551),xyz(.043,.139,.391),xyz(-.043,.139,.391)});
        m.face(o.trim,{xyz(-.01,.128,.507),xyz(.010,.128,.507),xyz(.021,.147,.300),
                       xyz(0,.150,.274),xyz(-.023,.147,.300)});
        for (int s:{-1,1}) m.face(o.coat,{xyz(s*.126,.114,.545),xyz(s*.092,.146,.396),xyz(s*.026,.145,.356)});
    } else {
        for (int s:{-1,1}) {
            m.face(o.trim,{xyz(s*.062,.087,.556),xyz(s*.099,.104,.531),xyz(s*.039,.138,.471),xyz(s*.005,.122,.529)});
            m.rod(xyz(s*.139,.148,.422),xyz(s*.084,.148,.418),.006,o.trim,8);
            m.box(xyz(s*.106,.137,.329),xyz(.091,.012,.075),face);
            m.box(xyz(s*.106,.148,.367),xyz(.100,.010,.012),o.coat);
        }
        m.rod(xyz(0,.142,.132),xyz(0,.151,.437),.004,o.vest?graphite:o.trim,6);
    }
    m.box(xyz(.004,.138,.113),xyz(.051,.012,.038),steel,.31f);
    if (!o.mark.empty()) {
        panel(m,xyz(-.113,.148,.450),.113,.045,o.vest?blue:navy);
        label(m,o.mark.substr(0,5),xyz(-.113,.152,.451),.022,white);
        Builder back;
        panel(back,xyz(0,.127,.393),.237,.061,blue);
        label(back,o.mark,xyz(0,.132,.394),.036,white);
        combine(m,back,at({},std::numbers::pi));
        if (o.vest) {
            panel(m,xyz(.075,.147,.305),.065,.100,cream);
            panel(m,xyz(.075,.152,.336),.066,.026,red);
            label(m,"TV",xyz(.075,.156,.326),.023,white);
            m.rod(xyz(.066,.147,.351),xyz(.036,.111,.540),.003,navy,6);
        }
    }
    return m;
}

Builder head(const Outfit& o)
{
    Builder m;
    struct Slice {double z,y0,bridge,mouth,cheek,w,back;};
    const double chin=o.longHair?.054:.062;
    const Slice slices[]{
        {-.008,.066,.066,.059,.049,.033,-.013}, {.009,.079,.080,.078,.071,chin*.79,-.04},
        {.027,.088,.084,.081,.076,chin,-.062}, {.045,.095,.093,.091,.083,chin+.004,-.070},
        {.061,.092,.092,.088,.081,.068,-.083}, {.073,.113,.103,.093,.084,.073,-.091},
        {.085,.124,.117,.093,.085,.075,-.095}, {.099,.110,.100,.088,.087,.077,-.098},
        {.118,.100,.094,.091,.084,.079,-.099}, {.138,.101,.099,.095,.090,.082,-.098},
        {.157,.096,.094,.092,.086,.081,-.095}, {.182,.082,.081,.080,.074,.075,-.081},
        {.204,.047,.046,.043,.031,.055,-.061}, {.219,.008,.009,.009,.008,.023,-.024},
    };
    std::vector<Builder::Ring> rings;
    for (const auto& row:slices) {
        auto& r=rings.emplace_back(Builder::Ring{{},o.skin});
        const auto side=[&](double s) {
            return std::array{xyz(s*.009,row.bridge,row.z),xyz(s*.019,row.mouth,row.z),
                xyz(s*row.w*.55,row.cheek,row.z),xyz(s*row.w*.85,row.cheek*.69,row.z),xyz(s*row.w,.004,row.z),
                xyz(s*row.w*.92,.59*row.back,row.z),xyz(s*row.w*.55,.91*row.back,row.z)};
        };
        const auto left=side(-1),right=side(1);
        r.points.push_back(xyz(0,row.y0,row.z));
        r.points.insert(r.points.end(),left.begin(),left.end());
        r.points.push_back(xyz(0,row.back,row.z));
        r.points.insert(r.points.end(),right.rbegin(),right.rend());
    }
    m.loft(rings,.10f);
    std::map<coachwork::Point,Vec> normals;
    for (const auto& vertex:m.data) {
        auto& average=normals[vertex.position];
        average=average+xyz(vertex.normal[0],vertex.normal[1],vertex.normal[2]);
    }
    for (auto& vertex:m.data) {
        const auto p=vertex.position;
        const auto flat=xyz(vertex.normal[0],vertex.normal[1],vertex.normal[2]);
        const float smooth=p[1]>.087f && p[2]>.058f && p[2]<.11f?.47f:.78f;
        const auto rounded=unit(flat*(1.f-smooth)+unit(normals.at(p))*smooth);
        vertex.normal={rounded.x,rounded.y,rounded.z};
    }
    for (int s:{-1,1}) {
        m.ball(xyz(.078*s,-.013,.102),xyz(.015,.024,.034),o.skin,12,6);
        m.ball(xyz(.087*s,-.005,.106),xyz(.005,.011,.018),0xb0775c,10,6);
        m.ball(xyz(.034*s,.090,.119),xyz(.017,.005,.007),0xe4cfb8,11,6);
        m.ball(xyz(.033*s,.094,.119),xyz(.006,.003,.006),0x413b30,10,6);
        m.ball(xyz(.033*s,.097,.119),xyz(.003,.002,.003),0x211917,8,5);
        m.ball(xyz(.032*s,.100,.121),xyz(.002,.001,.002),0xe9dace,8,5);
        m.rod(xyz(.012*s,.101,.137),xyz(.050*s,.087,.141),o.moustache?.0047:.0038,o.hair,7);
        if (o.moustache) m.rod(xyz(.003*s,.103,.063),xyz(.035*s,.090,.054),.006,o.hair,7);
        if (o.glasses) {
            for (int i=0;i<12;++i) {
                const auto lens=[&](int j){return xyz((.037+.027*std::sin(j*tau/12.))*s,.113,
                    .12+.016*std::cos(j*tau/12.));};
                m.rod(lens(i),lens(i+1),.0016,graphite,6,.41f);
            }
            m.rod(xyz(s*.061,.112,.122),xyz(s*.083,-.022,.121),.002,graphite,6);
        }
    }
    if (o.glasses) m.rod(xyz(-.011,.115,.122),xyz(.011,.115,.122),.0025,graphite,6,.42f);
    m.ball(xyz(0,-.035,o.cap?.149:.176),xyz(.084,.083,o.cap?.042:.063),o.hair,17,9);
    if (!o.cap) for (int i=-4;i<=4;++i) {
        const double fall=o.longHair?(i+4)*.002:std::abs(i)*.004;
        m.ball(xyz(i*.017,.047,.184-fall),xyz(.024,.043,.041),o.hair,12,7);
    }
    for (int s:{-1,1}) {
        m.ball(xyz(s*.071,-.037,o.cap?.121:.151),xyz(.019,.059,o.cap?.031:.054),o.hair,13,7);
        if (o.longHair) {
            m.ball(xyz(s*.067,-.061,.088),xyz(.032,.050,.078),o.hair,13,7);
            m.ball(xyz(s*.060,-.084,.011),xyz(.035,.041,.073),o.hair,13,7);
        }
    }
    if (o.cap) {
        clothing(m,{{.164,.091,.111,.005,o.coat},{.178,.094,.114,.003,o.coat},
            {.203,.088,.089,-.008,cream},{.229,.069,.079,-.012,cream},{.237,.037,.041,-.018,cream}});
        m.ball(xyz(0,.099,.171),xyz(.085,.070,.009),blue,16,7);
        panel(m,xyz(0,.092,.205),.064,.023,blue);
        label(m,"GP1",xyz(0,.096,.205),.016,cream);
    }
    if (o.headset) {
        const double top=o.cap?.258:.240;
        for (int i=-5;i<5;++i) {
            const auto band=[&](int j){const double x=j*.28;return xyz(.099*std::sin(x),-.017,.132+(top-.132)*std::cos(x));};
            m.rod(band(i),band(i+1),.0075,black,8,.33f);
        }
        for (int s:{-1,1}) {
            m.ball(xyz(s*.088,-.015,.111),xyz(.018,.035,.044),black,13,7);
            m.ball(xyz(s*.101,-.015,.111),xyz(.013,.032,.038),o.trim,13,7);
            m.ball(xyz(s*.111,-.016,.111),xyz(.006,.024,.029),navy,13,7);
        }
        m.rod(xyz(-.106,.005,.112),xyz(-.073,.073,.056),.0045,graphite,9);
        m.rod(xyz(-.073,.073,.056),xyz(-.030,.114,.049),.0045,graphite,9);
        m.ball(xyz(-.028,.115,.049),xyz(.013,.010,.007),black,10,5);
    }
    return m;
}

Matrix figure(Vec origin,double yaw,const Outfit& o)
{
    auto model=at(origin,yaw);
    for (int i=0;i<3;++i) {
        model.m[i][0]*=float(o.scale*o.breadth);
        model.m[i][1]*=float(o.scale);
        model.m[i][2]*=float(o.scale);
    }
    return model;
}

Vec reach(Vec target,Vec origin,double yaw,const Outfit& o)
{
    const Vec q=target-origin;
    const auto pose=at({},yaw);
    return xyz(q.dot(pose.axis(0))/(o.scale*o.breadth),q.dot(pose.axis(1))/o.scale,q.z/o.scale);
}

void boot(Builder& m,Vec anchor,unsigned trim)
{
    m.ball(anchor+xyz(0,.047,.028),xyz(.064,.136,.027),0x24272e,14,6);
    m.ball(anchor+xyz(0,.043,.061),xyz(.059,.126,.049),0x343a40,14,7,.19f);
    m.ball(anchor+xyz(0,-.015,.093),xyz(.055,.064,.042),0x383e43,13,7);
    for (int i=0;i<4;++i)
        m.rod(anchor+xyz(-.032,.027+i*.017,.102-i*.004),anchor+xyz(.032,.022+i*.017,.102-i*.004),.004,trim,6);
}

Vec elbow(Vec shoulder,Vec hand,int side)
{
    const Vec span=hand-shoulder;
    const double length=norm(span);
    const auto axes=unit(span);
    constexpr double arm=.298,forearm=.292;
    const double x=std::clamp((length*length+arm*arm-forearm*forearm)/(2*std::max(.01,length)),.01,arm);
    Vec angle=xyz(.51*side,.07,-.89);
    angle=unit(angle-axes*angle.dot(axes));
    return shoulder+axes*float(x)+angle*float(std::sqrt(arm*arm-x*x));
}

void hands(Builder& m,Vec joint,Vec hand,unsigned skin,int side)
{
    const auto direction=unit(hand-joint);
    const auto frame=personnel::detail::bone(hand-direction*.031f,hand+direction*.029f,.060);
    Builder fingers;
    fingers.ball(xyz(0,.021,0),xyz(.035,.042,.020),skin,12,7);
    for (int i=0;i<4;++i) {
        const double x=(i-1.5)*.014;
        fingers.rod(xyz(x,.037,.006),xyz(x,.068-.004*std::abs(i-1),-.005),.0073,skin,8);
        fingers.ball(xyz(x,.062,-.009),xyz(.007,.012,.008),skin,8,5);
    }
    fingers.rod(xyz(side*.024,.009,.001),xyz(side*.044,.035,-.003),.010,skin,9);
    fingers.ball(xyz(side*.040,.039,-.008),xyz(.010,.014,.010),skin,9,6);
    combine(m,fingers,frame);
}

void arm(Builder& m,Vec shoulder,Vec hand,const Outfit& o,int side)
{
    const auto joint=elbow(shoulder,hand,side);
    const auto sleeves=o.coat;
    m.limb(shoulder,joint,{{-.10,.065,sleeves},{.10,.081,sleeves},{.35,.079,sleeves},
        {.43,.075,o.trim},{.52,.073,sleeves},{.83,.056,sleeves},{1.03,.052,sleeves}},10);
    m.limb(joint,hand,{{-.07,.053,sleeves},{.24,.058,sleeves},{.54,.044,sleeves},{.81,.034,sleeves},
        {.87,.035,o.trim},{.93,.031,o.trim},{1.00,.026,o.skin}},10);
    hands(m,joint,hand,o.skin,side);
}

void cable(Builder& m,std::span<const Vec> stations,double diameter=.009)
{
    for (std::size_t i=1;i<stations.size();++i) m.rod(stations[i-1],stations[i],diameter,black,7,.20f);
}

void mic(Builder& out,Vec grip,Vec aimed)
{
    const Vec direction=unit(aimed-grip);
    out.rod(grip-direction*.108f,grip+direction*.098f,.020,black,12,.32f);
    out.rod(grip+direction*.061f,grip+direction*.081f,.023,steel,14,.44f);
    const Vec tip=grip+direction*.118f;
    out.ball(tip,xyz(.039,.043,.040),black,16,9);
    const Vec cube=grip+direction*.042f;
    Builder flag;
    flag.box({},xyz(.068,.066,.066),cream);
    panel(flag,xyz(0,.035,0),.063,.038,blue);
    label(flag,"GP1",xyz(0,.041,.002),.020,white);
    combine(out,flag,at(cube,.32));
}

void diagram(Builder& out,Vec grip,double tilt)
{
    Builder m;
    m.box({},xyz(.147,.201,.009),cream);
    m.box(xyz(0,.091,.006),xyz(.122,.018,.008),navy);
    for (int i=0;i<5;++i) m.box(xyz(-.008,.056-i*.026,.006),xyz(.123-i*.004,.004,.003),steel);
    combine(out,m,at(grip,.4,tilt,.36));
}

void filmCamera(Builder& out,Vec where,Vec toward,double k=1.)
{
    Builder m;
    m.box(xyz(0,-.056),xyz(.280,.446,.253),0x364450,.28f);
    m.box(xyz(0,-.331,.015),xyz(.217,.15,.217),black,.25f);
    m.box(xyz(.151,-.049,-.010),xyz(.023,.332,.191),0x596573);
    m.box(xyz(-.153,-.081,-.019),xyz(.033,.326,.171),0x242d36,.21f);
    m.box(xyz(0,.159,.011),xyz(.221,.052,.174),0x63737f,.27f);
    m.rod(xyz(0,.172,.020),xyz(0,.275,.02),.074,graphite,20,.36f);
    m.rod(xyz(0,.263,.020),xyz(0,.307,.02),.088,black,20,.37f);
    m.box(xyz(0,.311,.019),xyz(.212,.076,.174),rubber);
    m.rod(xyz(0,.352,.020),xyz(0,.357,.02),.071,0x223b4e,20,.85f);
    m.ball(xyz(.005,.358,.024),xyz(.051,.009,.048),0x233f56,18,9,.81f);
    m.ball(xyz(-.014,.368,.040),xyz(.013,.002,.009),0x7c96a6,9,5,.8f);
    m.rod(xyz(-.139,-.086,.093),xyz(-.242,-.086,.093),.037,graphite,12,.32f);
    m.rod(xyz(-.242,-.076,.093),xyz(-.243,-.21,.092),.029,black,15,.20f);
    m.ball(xyz(-.242,-.216,.092),xyz(.048,.051,.043),rubber,13,7);
    m.rod(xyz(0,-.16,.117),xyz(0,-.16,.193),.014,steel,10,.55f);
    m.rod(xyz(0,-.16,.192),xyz(0,.051,.192),.019,black,11,.25f);
    m.rod(xyz(0,.050,.117),xyz(0,.052,.192),.014,steel,10,.55f);
    m.box(xyz(0,.108,.141),xyz(.071,.037,.028),black);
    m.box(xyz(0,.13,.145),xyz(.052,.015,.014),0xff3e27,1.35f);
    m.box(xyz(0,-.13,-.145),xyz(.145,.225,.036),black);
    m.box(xyz(.134,-.042,-.073),xyz(.023,.155,.028),cream);
    for (int i=0;i<5;++i) m.box(xyz(.165,-.139+i*.031,.025),xyz(.006,.008,.047),graphite);
    m.rod(xyz(.113,.140,-.097),xyz(.143,.209,-.181),.033,black,10,.23f);
    const auto aimed=unit(toward-where);
    const double yaw=face(aimed),rise=std::asin(aimed.z);
    auto matrix=at(where,yaw,0,rise);
    for (int i=0;i<3;++i) for (int j=0;j<3;++j) matrix.m[i][j]*=float(k);
    combine(out,m,matrix);
}

Outfit driver(int number)
{
    constexpr unsigned skins[]{0xe9a77b,0xaa623f,0xd79268,0xecb786,0x9a593d};
    constexpr unsigned hair[]{0x38201a,0x714827,0x272026,0x956139};
    const int key=std::max(0,number);
    const auto& colours=team(number);
    return {colours.base,colours.base,colours.trim,skins[key%5],hair[key%4],false,false,false,key%4==1,
        false,key%11==4,false,colours.name,.99+.008*(key%5),.96+.013*(key%5)};
}

float speaking(const Frame& frame,Speaker speaker)
{
    return frame.caption.speaker==speaker?frame.mouth:0.f;
}

} // namespace

void Cast::actor(Builder& out,Vec stance,double yaw,const Outfit& outfit,double time,bool sitting,
                 Vec left,Vec right,double look,double nod,float open,double seed)
{
    auto [slot,added]=costumes_.try_emplace(outfit);
    if (added) slot->second={torso(outfit),head(outfit)};
    const auto body=figure(stance,yaw,outfit);
    const double sway=.008*std::sin(time*1.21+seed);
    const double rise=.004*std::sin(time*2.1+seed)-.002;
    const Vec hip=xyz(sway,sitting?0:-.020,(sitting?.493:.889)+rise);
    const auto torsoPose=at(hip,0,.021*std::sin(time*.92+seed),sitting?.074:.012);
    combine(out,slot->second.torso,body*torsoPose);
    const auto headPose=torsoPose*at(xyz(0,.012,.619),look,nod*.14,nod*.45);
    combine(out,slot->second.head,body*headPose);
    Builder animation;
    if (open>.025f) {
        Builder lips;
        lips.ball(xyz(0,.099,.041-open*.003),xyz(.025,.004,.0026+open*.0105),0x512b25,14,6);
        if (open>.43f) lips.ball(xyz(0,.103,.044),xyz(.018,.002,.0027),0xded5bb,12,5);
        combine(animation,lips,headPose);
    } else {
        const Vec edge=point(headPose,xyz(-.021,.098,.042));
        const Vec far=point(headPose,xyz(.021,.098,.042));
        animation.rod(edge,far,.002,0x744337,7);
    }
    for (int side:{-1,1}) {
        const Vec shoulder=point(torsoPose,xyz(side*.191,.007,.458));
        arm(animation,shoulder,side<0?left:right,outfit,side);
        const Vec pelvis=hip+xyz(side*.110,0,-.014);
        const Vec foot=xyz(side*(sitting?.145:.172),sitting?.48:side*.062,0);
        const Vec knee=sitting?xyz(side*.141,.326,.455):xyz(side*.141,.045,.487);
        animation.limb(pelvis,knee,{{-.05,.092,outfit.trousers},{.17,.104,outfit.trousers},
            {.43,.091,outfit.trousers},{.77,.079,outfit.trousers},{1.06,.066,outfit.trousers}},12);
        animation.limb(knee,foot+xyz(0,-.026,.089),{{-.04,.068,outfit.trousers},{.26,.067,outfit.trousers},
            {.52,.059,outfit.trousers},{.80,.048,outfit.trousers},{1.09,.044,outfit.trousers}},11);
        boot(animation,foot,outfit.trim);
    }
    combine(out,animation,body);
}

void Cast::pit(Builder& m,const Frame& f)
{
    const auto& colours=team(f.number);
    const Outfit reporter{0x2a4471,0x273545,0xe6e2ce,0xd69769,0x41251b,false,false,true,false,false,true,false,"GP1",.97,.94};
    const Outfit engineer{colours.base,graphite,colours.trim,0xd5a17d,0x443d33,true,false,false,false,false,false,true,colours.name};
    const Outfit camera{blue,navy,gold,0xe8b182,0x56321e,true,true,false,true,true,false,false,"CAMERA"};
    const Outfit sound{0x394d56,0x354452,0xdca446,0xa46a4d,0x25201d,true,true,false,false,true,false,false,"SOUND",1.02};
    const Outfit assist{0x27456f,0x3d4652,0x9b8d70,0xd5a27c,0x514334,true,true,false,false,true,false,false,"CABLE",.96};
    const auto t=f.time;
    const bool answering=f.caption.speaker==Speaker::engineer;
    const double turn=std::fmod(t,8.4)-(answering?3.15:0.);
    const auto exchange=personnel::detail::ease(turn,0.,.32);
    const double swing=answering?exchange:1-exchange;
    const auto reporterBase=xyz(.47,-.47),engineerBase=xyz(-.48,-.61);
    const auto grip=xyz(.21-.52*swing,.007-.121*swing,1.300+.08*swing+f.mouth*.012);
    const auto prompt=xyz(.65,-.31,1.055+.027*std::sin(t*2.3));
    const auto aimed=answering?engineerBase+xyz(.06,.09,1.54):reporterBase+xyz(-.07,.08,1.50);
    actor(m,reporterBase,.62,reporter,t,false,reach(grip,reporterBase,.62,reporter),
          reach(prompt,reporterBase,.62,reporter),.33+.044*std::sin(t*1.5),.036*std::sin(t*3.1),speaking(f,Speaker::reporter),2);
    actor(m,engineerBase,-.55,engineer,t,false,xyz(-.211,.079,.95+.032*std::sin(t)),
          xyz(.197,.23+.06*std::sin(t*2.1),1.07+.09*exchange*f.mouth),-.37,.065*std::sin(t*3.2),speaking(f,Speaker::engineer),1);
    mic(m,grip,aimed);
    diagram(m,prompt,.31);

    const auto cameraBase=xyz(-1.61,.92);
    const auto cameraEye=xyz(-1.41,.786,1.476+.018*std::sin(t*1.4));
    const double cameraman=-2.30+.056*std::sin(t*.72);
    const Vec cameraTarget=xyz(-.10+.22*std::sin(t*.67),-.49,1.42);
    actor(m,cameraBase,cameraman,camera,t,false,reach(cameraEye+xyz(-.040,-.044,-.085),cameraBase,cameraman,camera),
          reach(cameraEye+xyz(.170,-.13,-.162),cameraBase,cameraman,camera),-.07,.025,0,4);
    filmCamera(m,cameraEye,cameraTarget);

    const auto soundBase=xyz(1.88,-.26);
    const auto boomEnd=xyz(.17-.21*swing,-.39,2.008+.027*std::sin(t*1.9));
    const auto boomTail=xyz(2.70,-.047,1.343+.018*std::sin(t*2.0));
    const auto soundLeft=blend(boomTail,boomEnd,.46),soundRight=blend(boomTail,boomEnd,.23);
    const double soundYaw=.48;
    actor(m,soundBase,soundYaw,sound,t,false,reach(soundLeft,soundBase,soundYaw,sound),
          reach(soundRight,soundBase,soundYaw,sound),.50,.055*std::sin(t*1.9),0,5);
    m.rod(boomTail,boomEnd,.019,graphite,14,.31f);
    for (double u:{.21,.39,.70,.87}) m.rod(blend(boomTail,boomEnd,u),blend(boomTail,boomEnd,u+.022),.024,black,12);
    m.rod(boomEnd,boomEnd+xyz(0,-.031,-.092),.018,red,11,.28f);
    m.ball(boomEnd+xyz(-.053,-.033,-.091),xyz(.111,.047,.047),0x56595a,17,9,.04f);
    const std::array boomLine{boomTail,xyz(2.69,-.049,.67),xyz(2.57,-.32,.06),xyz(2.21,-.41,.031),
        soundBase+xyz(.195,.028,.051),soundBase+xyz(.194,.029,.991)};
    cable(m,boomLine,.0065);

    const auto assistBase=xyz(-2.60,.19);
    const auto rollHand=xyz(-2.33,.47,1.055+.045*std::sin(t*2.8));
    actor(m,assistBase,-1.14,assist,t,false,reach(rollHand,assistBase,-1.14,assist),xyz(.16,.27,1.034),-.39,
          .031*std::sin(t*1.43),0,6);
    const auto reel=xyz(-2.99,.70,.246);
    m.box(reel+xyz(0,0,-.216),xyz(.51,.42,.061),steel);
    for (double y:{-.129,.129}) {
        m.rod(reel+xyz(-.182,y,-.213),reel+xyz(0,y),.019,steel,9);
        m.rod(reel+xyz(.186,y,-.213),reel+xyz(0,y),.019,steel,9);
        m.rod(reel+xyz(0,y-.021),reel+xyz(0,y+.021),.191,red,22,.39f);
    }
    for (int i=0;i<12;++i) {
        const double y=-.105+i*.019;
        m.rod(reel+xyz(0,y),reel+xyz(0,y+.014),.146,black,21,.20f);
    }
    const std::array cameraLine{cameraEye+xyz(-.192,.144,-.019),xyz(-1.62,1.025,.81),xyz(-1.67,1.021,.231),
        xyz(-1.88,.94,.152),xyz(-2.13,.69,.193),rollHand,xyz(-2.48,.52,.43),xyz(-2.65,.67,.067),reel+xyz(.104,0,-.13)};
    cable(m,cameraLine,.010);
    for (int i=0;i<24;++i) {
        const auto coil=[&](int j){return rollHand+xyz(.11*std::cos(j*tau/24),-.055+j*.004,-.14+.139*std::sin(j*tau/24));};
        m.rod(coil(i),coil(i+1),.008,black,7,.21f);
    }
}

void Cast::booth(Builder& m,const Frame& f)
{
    const Outfit max{0x24466a,navy,0xdba657,0xe69e6f,0x897368,true,false,true,true,false,false,false,"GP1",1.01};
    const Outfit eva{0xc1cccd,navy,0xb63842,0xb86c45,0x422623,true,false,false,false,false,true,false,"GP1",.97,.94};
    const auto time=f.time;
    const double cue=personnel::detail::ease(f.cueAge,.08,.52);
    actor(m,xyz(-.565,-.052),-.16,max,time,true,xyz(-.176,.42,.906),
          xyz(.199,.44,.921+(f.caption.speaker==Speaker::max?.09*cue*f.mouth:0)),
          -.22+.14*std::sin(time*1.23),.14*std::sin(time*2.6),speaking(f,Speaker::max),2);
    actor(m,xyz(.565,-.052),.17,eva,time,true,xyz(-.195,.43,.928+(f.caption.speaker==Speaker::eva?.13*cue*f.mouth:0)),
          xyz(.216,.412,.925),.25+.14*std::sin(time*1.46),-.13*std::sin(time*2.78),speaking(f,Speaker::eva),4);
    const auto pen=xyz(.817,.50,.926);
    m.rod(pen,pen+xyz(-.05,-.094,-.02),.0051,navy,8,.33f);
}

void Cast::control(Builder& m,const Frame& f)
{
    const Outfit sound{0x377c94,0x303b48,0xd6a84e,0x9a5738,0x251f1e,true,false,false,false,false,false,false,"SOUND",1.01};
    const Outfit vision{0x376fac,0x2a3444,0x77c4d1,0xeab084,0x84442a,true,false,false,false,false,false,false,"VISION",1.02};
    const Outfit produce{0xa7213a,0x293845,0xdab55e,0xd49264,0x534d47,true,false,false,true,false,false,true,"TV",1.02};
    const auto time=f.time;
    const auto mixerShift=.092*std::sin(time*1.54);
    const auto mixer=xyz(-1.075,.093);
    const auto audio=xyz(.54,.092);
    actor(m,mixer,2.94,vision,time,true,reach(xyz(-.95+mixerShift,-.34,1.068),mixer,2.94,vision),
          reach(xyz(-1.26,-.302+.066*std::sin(time*1.54),1.076),mixer,2.94,vision),
          -.26-.53*double(f.caption.speaker==Speaker::mixer),-.13+.06*std::sin(time*3),speaking(f,Speaker::mixer),8);
    actor(m,audio,-2.96,sound,time,true,reach(xyz(.751,-.311,1.082),audio,-2.96,sound),
          reach(xyz(.32,-.363+.06*std::sin(time*1.3+.99),1.070),audio,-2.96,sound),.27+.24*std::sin(time*.93),.11,0,7);
    const auto producer=xyz(1.88,-.055);
    const auto note=xyz(1.816,.214,1.157+.028*std::sin(time*.96));
    const auto pointTo=xyz(1.47-.091*double(2-f.source),-.27,1.467+.151*f.mouth);
    actor(m,producer,1.86,produce,time,false,reach(pointTo,producer,1.86,produce),
          reach(note,producer,1.86,produce),.28-.14*f.source,.09*std::sin(time*2.5),speaking(f,Speaker::producer),9);
    diagram(m,note,.15);
}

void Cast::press(Builder& m,const Frame& f)
{
    constexpr double seats[]{0,-1.10,1.10};
    const Outfit moderator{0xc4d9e0,navy,0x316094,0xd59466,0x938881,true,false,true,true,false,false,true,"GP1",1.01};
    const Outfit journalist{0x685544,0x29353a,0xf4dfb0,0xb57349,0x341d1c,false,false,false,false,false,false,true,"PRESS",1.05};
    const Outfit photographer{0x2b4f67,navy,0x3f6d8b,0xeca373,0x634d37,false,true,false,false,true,false,false,"PRESS"};
    const auto time=f.time;
    const bool asking=f.caption.speaker==Speaker::moderator;
    const auto rank=std::clamp(int(time/6.),0,std::max(0,f.count-1));
    const double target=seats[rank];
    actor(m,xyz(-2.16,-.262),-.29,moderator,time,true,xyz(-.175,.346,.871),
          xyz(.216,.325,.882+.085*double(asking)*f.mouth),-.40-(target+1.1)*.07,
          .043*std::sin(time*3),speaking(f,Speaker::moderator),3);
    for (int i=0;i<f.count;++i) {
        const int number=f.leaders[i].number;
        const bool talking=f.caption.speaker==Speaker::driver && f.caption.number==number;
        const double nod=.079*std::sin(time*2.3+.81*i);
        actor(m,xyz(seats[i],-.262),.1,driver(number),time,true,
              xyz(-.186,.432,.854+.066*f.mouth*double(talking)),xyz(.163,.418,.854),
              talking?.19+.15*std::sin(time):.34+.068*std::sin(time+.8*i),nod,talking?f.mouth:0,2.+i*.71);
    }
    const auto press=xyz(-1.87,2.145);
    const auto hand=xyz(-1.93+.059*std::sin(time*5),1.71,.842+.009*std::sin(time*9));
    actor(m,press,2.95,journalist,time,true,reach(xyz(-1.70,1.68,.831),press,2.95,journalist),
          reach(hand,press,2.95,journalist),.16,.39*(.52+.37*std::sin(time*1.68)),0,12);
    m.rod(hand,hand+xyz(.044,-.077,-.031),.0057,0xaa693f,10);
    const auto photo=xyz(1.50,2.17);
    const auto camera=xyz(1.43,1.79,1.21+.044*std::sin(time*2.1));
    actor(m,photo,3.37,photographer,time,true,reach(camera+xyz(.145,-.042,-.08),photo,3.37,photographer),
          reach(camera+xyz(-.125,.03,-.088),photo,3.37,photographer),-.27,.103,0,17);
    filmCamera(m,camera,xyz(target,-.275,1.21),.58);
}

void Cast::draw(Builder& mesh,const Frame& frame)
{
    switch (frame.channel) {
    case Channel::pit: pit(mesh,frame);break;
    case Channel::booth: booth(mesh,frame);break;
    case Channel::control: control(mesh,frame);break;
    case Channel::press: press(mesh,frame);break;
    }
}

} // namespace df::tv::scene
