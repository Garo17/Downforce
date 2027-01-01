#include "adelaide_tv_scene.hpp"

#include <array>
#include <cmath>

namespace df::tv::scene {
namespace {

constexpr std::array teams{
    Team{"WREN","FW13",0x122851,0xffbe19},Team{"VELA","640",0xd61414,0xf2f4e9},
    Team{"TORO","B189",0x008247,0xffdd28},Team{"SOTTO","101",0xffd12a,0x192453},
    Team{"CRUDE","BT58",0xf2f4e9,0x122a63},Team{"PMS","ORE-1",0x243989,0xff70af},
    Team{"TORO","A11",0xf2f4e9,0x861935},Team{"RIVIERA","CG891",0x38bfd0,0xf2f4e9},
    Team{"CASH","M189",0x171820,0xffb41f},Team{"SOTTO","JS33",0x215ba9,0xf2f4e9},
    Team{"CURVA","BMS189",0xb41021,0x142752},Team{"CURVA","LC89",0xffcc25,0x00643e},
    Team{"FOSSIL","MP4/5",0xf2f4e9,0xff3824},
};

constexpr std::array<std::array<unsigned char,7>,36> rows{{
    {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},{30,1,1,14,1,1,30},
    {2,6,10,18,31,2,2},{31,16,16,30,1,1,30},{14,16,16,30,17,17,14},{31,1,2,4,8,8,8},
    {14,17,17,14,17,17,14},{14,17,17,15,1,1,14},
    {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{14,17,16,16,16,17,14},{28,18,17,17,17,18,28},
    {31,16,16,30,16,16,31},{31,16,16,30,16,16,16},{14,17,16,23,17,17,15},{17,17,17,31,17,17,17},
    {14,4,4,4,4,4,14},{7,2,2,2,18,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17},{17,25,21,19,17,17,17},{14,17,17,17,17,17,14},{30,17,17,30,16,16,16},
    {14,17,17,17,21,18,13},{30,17,17,30,20,18,17},{15,16,16,14,1,1,30},{31,4,4,4,4,4,4},
    {17,17,17,17,17,17,14},{17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4},{31,1,2,4,8,16,31},
}};

std::array<unsigned char,7> glyph(char ch)
{
    if (ch>='0' && ch<='9') return rows[ch-'0'];
    if (ch>='A' && ch<='Z') return rows[ch-'A'+10];
    if (ch=='/') return {1,1,2,4,8,16,16};
    if (ch=='-') return {0,0,0,31,0,0,0};
    if (ch==':') return {0,4,4,0,4,4,0};
    return {};
}

std::string numeral(int number)
{
    return (number>=0 && number<10?"0":"")+std::to_string(number);
}

void flat(Builder& m,Vec p,double w,double h,unsigned colour,float material=1.2f)
{
    const auto a=xyz(w/2,0,h/2),b=xyz(w/2,0,-h/2);
    m.face(colour,{p-a,p-b,p+a,p+b},material);
}

void tile(Builder& m,Vec p,double w,double d,unsigned colour)
{
    const Vec a=xyz(w/2,d/2),b=xyz(w/2,-d/2);
    m.face(colour,{p-a,p+b,p+a,p-b});
}

void floor(Builder& m,unsigned colour,bool exterior=false)
{
    m.box(xyz(0,.25,-.068),xyz(exterior?60:13,exterior?54:18,.132),colour);
    if (exterior) {
        for (int i=-7;i<=7;++i)
            tile(m,xyz(i*2.43,.05,.001),.009,14,0x797771);
        for (int i=-4;i<=4;++i)
            tile(m,xyz(0,i*1.88,.002),26,.01,0x95918a);
        tile(m,xyz(0,3.3,.004),52,.065,0xf5d653);
        tile(m,xyz(0,3.6,.004),52,.036,0xf5e9c6);
    } else {
        for (int i=-9;i<=9;++i) tile(m,xyz(i*.48,0,.002),.006,11,0x303d49);
        for (int i=-9;i<=9;++i) tile(m,xyz(0,i*.48,.002),12,.006,0x303d49);
    }
}

void louvers(Builder& m,Vec centred,int n,double width,double pitch)
{
    for (int i=0;i<n;++i) {
        const auto spot=centred+xyz(0,0,(i-(n-1)*.5)*pitch);
        panel(m,spot,width,.011,black);
        panel(m,spot+xyz(0,.004,-.008),width,.004,0x59636c);
    }
}

void tyre(Builder& m,Vec p,double radius,double wide)
{
    m.rod(p,p+xyz(0,0,wide),radius,0x222529,26,.04f,false);
    for (int i=0;i<2;++i) {
        const auto centre=p+xyz(0,0,wide*i);
        const double height=.04*(i?1:-1);
        for (int j=0;j<24;++j) {
            const auto rim=[&](int k,double r,double z) {
                const double a=k*6.283185307179586/24;
                return centre+xyz(std::cos(a)*r,std::sin(a)*r,z);
            };
            m.face(0x34383a,{rim(j,radius*.59,height),rim(j+1,radius*.59,height),
                             rim(j+1,radius,0),rim(j,radius,0)},.09f);
        }
    }
}

void pitRoom(Builder& m,bool japan)
{
    floor(m,0xa9a39a,true);
    m.box(xyz(0,-5.93,1.55),xyz(26,.31,3.10),0xa4a9a5);
    m.box(xyz(0,-5.50,3.01),xyz(26,2.4,.24),0xd5d0bc);
    m.box(xyz(0,-4.31,2.86),xyz(26,.095,.19),0x34494f);
    m.box(xyz(0,-4.27,2.91),xyz(26,.048,.026),red);
    for (int bay=-3;bay<=3;++bay) {
        const double x=bay*3.35;
        m.box(xyz(x,-5.71,1.21),xyz(2.86,.065,2.42),0x4d6166);
        m.box(xyz(x,-5.62,1.28),xyz(2.56,.063,1.96),0x747f80);
        for (int slat=0;slat<25;++slat)
            panel(m,xyz(x,-5.573,.34+slat*.078),2.55,.009,0x4a565a);
        for (int s:{-1,1}) m.box(xyz(x+s*1.45,-4.75,1.37),xyz(.137,.91,2.74),0xd6d1be);
        panel(m,xyz(x,-4.216,2.835),2.58,.13,navy);
        label(m,bay==0?(japan?"SUZUKA   /   1989":"ADELAIDE   /   1989"):"PADDOCK",xyz(x,-4.212,2.839),.068,cream);
    }
    m.box(xyz(-2.4,-4.70,3.30),xyz(8.8,.17,.26),0x848e89);
    m.box(xyz(-2.4,-4.78,3.48),xyz(8.8,.63,.21),0x6d8186);
    for (int i=-8;i<=8;++i) {
        const double x=i*1.31;
        m.box(xyz(x,-8.3,3.10+(.18*(i%4))),xyz(1.30,2.3,1.77+.1*(i%3)),0x9fa9a5);
        panel(m,xyz(x,-7.12,3.64),1.17,.36,0x52778b);
    }
    for (double x:{-4.05,3.3,3.98}) {
        for (int i=0;i<(x>3.5?2:3);++i) tyre(m,xyz(x,-2.8,.04+i*.231),.31,.22);
    }
    m.box(xyz(-3.92,-2.27,.38),xyz(.83,.58,.72),0x9c292a);
    for (int i=0;i<5;++i) {
        panel(m,xyz(-3.92,-1.974,.27+i*.104),.74,.018,0x502d29);
        m.rod(xyz(-4.15,-1.957,.30+i*.104),xyz(-3.70,-1.957,.30+i*.104),.011,steel);
    }
    m.box(xyz(-3.92,-2.27,.77),xyz(.89,.62,.08),graphite);
    m.box(xyz(4.16,-2.6,.45),xyz(.40,.38,.90),0x325072);
    for (int i=0;i<5;++i) m.box(xyz(4.16,-2.397,.34+i*.091),xyz(.33,.013,.009),black);
}

void windowView(Builder& m)
{
    // The room is high above the straight. These surfaces sit outside its sill.
    flat(m,xyz(0,-7.3,3.03),20,4.2,0x8fb6ca,1.15f);
    for (int i=-16;i<=16;++i) {
        const double x=i*.43,roof=2.36+.16*std::sin(i*.51)+.15*std::sin(i*1.43);
        const double width=.35+.09*std::cos(i*1.74);
        flat(m,xyz(x,-6.67,(roof+1.42)*.5),width,roof-1.42,0x77939a,1.10f);
        if (i%5==0) {
            const double tower=roof+.50+.12*std::sin(i*1.77);
            flat(m,xyz(x,-6.665,(tower+roof)*.5),width*.73,tower-roof,0x839ea7,1.10f);
            flat(m,xyz(x,-6.664,tower+.013),width*.81,.025,0x637e91,1.10f);
        }
        for (int s:{-1,1}) for (int j=0;j<4;++j)
            flat(m,xyz(x+width*.21*s,-6.663,roof-.076-j*.092),width*.13,.028,0x8aa1a9,1.10f);
    }
    for (int i=-19;i<=19;++i) {
        const double x=i*.33,top=1.79+.14*std::sin(i*.82)+.16*std::sin(i*1.74);
        const double row=-5.89+.11*std::sin(i*1.7);
        m.rod(xyz(x,row,1.10),xyz(x+.021,row,top-.15),.025,0x64655c,9,1.07f);
        const auto colour=i%3==0?0x66816e:0x577f70;
        m.ball(xyz(x,row,top-.13),xyz(.212,.19,.301),colour,10,6,1.11f);
        m.ball(xyz(x+.094,row+.04,top-.181),xyz(.17,.18,.168),colour,11,7,1.09f);
    }
    tile(m,xyz(0,-4.4,1.17),14,4.2,0x8d949d);
    for (int i=-6;i<7;++i) tile(m,xyz(i*.9,-3.73,1.18),.63,.044,white);
    flat(m,xyz(0,-3.03,1.22),13,.20,0xaaaaa2,1.10f);
    for (int i=-15;i<=15;++i) flat(m,xyz(i*.42,-3.026,1.24),.42,.11,i%2?red:cream,1.10f);
}

void boothRoom(Builder& m,bool japan)
{
    floor(m,0x3d4e60);
    windowView(m);
    for (const int s:{-1,1}) {
        m.box(xyz(s*2.1,-1.56,1.49),xyz(.54,.22,2.97),navy);
        m.box(xyz(s*2.42,-.82,1.49),xyz(.19,1.63,2.97),0x304258);
        for (int i=0;i<10;++i) m.box(xyz(s*(1.88+i*.048),-1.422,1.47),xyz(.029,.036,2.93),0x233957);
        m.box(xyz(s*.565,.59,.49),xyz(.044,.54,.70),wood);
        chair(m,xyz(s*.565,-.05),true);
        deskMic(m,xyz(s*.565+s*.24,.71,.88));
        m.box(xyz(s*.565-s*.15,.71,.896),xyz(.30,.18,.018),cream);
    }
    m.box(xyz(0,-1.54,.67),xyz(3.82,.20,1.35),0x304c66);
    m.box(xyz(0,-1.54,2.80),xyz(3.82,.26,.62),navy);
    m.box(xyz(0,-1.39,1.35),xyz(3.88,.36,.075),0x72899a);
    for (double x:{-1.87,-.65,.65,1.87})
        m.box(xyz(x,-1.49,1.92),xyz(.078,.17,1.20),0x354e63);
    sign(m,xyz(0,-1.379,2.715),1.52,.318,japan?"SUZUKA":"ADELAIDE");
    m.box(xyz(0,.62,.85),xyz(2.67,.78,.074),wood,.27f);
    m.box(xyz(0,.62,.886),xyz(2.59,.69,.012),0x394f65);
    m.box(xyz(0,.98,.54),xyz(2.60,.105,.575),navy);
    sign(m,xyz(0,1.05,.55),1.99,.31,"COMMENTARY");
}

constexpr double screenY=-1.56,screenZ=1.92,screenSpacing=1.45;

void crt(Builder& m,double x)
{
    m.box(xyz(x,screenY-.28,screenZ),xyz(1.34,.58,.92),0x393b39,.31f);
    m.box(xyz(x,screenY,screenZ),xyz(1.385,.128,.977),graphite,.16f);
    m.box(xyz(x,screenY+.066,screenZ+.04),xyz(1.25,.066,.756),0x0a151c,.34f);
    m.box(xyz(x,screenY+.073,screenZ-.401),xyz(1.25,.084,.072),black);
    for (int i=0;i<8;++i)
        panel(m,xyz(x-.554+i*.038,screenY+.117,screenZ-.399),.017,.019,0x5c6467);
    for (int i=0;i<4;++i)
        m.rod(xyz(x+.26+i*.076,screenY+.107,screenZ-.399),xyz(x+.26+i*.076,screenY+.128,screenZ-.399),.022,steel,12);
}

void console(Builder& m,double x,bool sound)
{
    m.box(xyz(x,-.62,.919),xyz(1.22,.84,.16),graphite,.30f);
    m.box(xyz(x,-.63,1.006),xyz(1.17,.79,.017),0x414d54);
    for (int i=0;i<11;++i) {
        const double sx=x+(i-5)*.093;
        for (int j=0;j<5;++j) {
            const double sy=-.95+j*.08;
            if (sound) {
                m.rod(xyz(sx,sy,1.019),xyz(sx,sy,1.052),.024,0x222832,10,.24f);
                m.box(xyz(sx,sy-.012,1.052),xyz(.005,.022,.005),i%3==0?cream:steel);
            } else {
                const unsigned tint=j==0?0xdbd9ac:j==1?red:j==2?mint:j==3?cream:0x879199;
                m.box(xyz(sx,sy,1.023),xyz(.041,.037,.025),tint,.38f);
            }
        }
        m.box(xyz(sx,-.351,1.016),xyz(.014,.201,.009),black);
    }
    m.box(xyz(x,-1.026,1.066),xyz(1.15,.10,.12),navy);
    label(m,sound?"SOUND":"VISION",xyz(x,-.967,1.065),.059,cream);
}

void controlRoom(Builder& m)
{
    floor(m,0x374452);
    m.box(xyz(0,-2.17,1.63),xyz(6.83,.26,3.26),0x202c3d);
    for (int i=-3;i<=3;++i) {
        m.box(xyz(i*.853,-1.998,1.68),xyz(.82,.158,3.16),i%2?0x344252:0x293748);
        m.box(xyz(i*.853-.407,-1.885,1.68),xyz(.028,.059,3.16),0x465667);
    }
    for (int s:{-1,1}) {
        m.box(xyz(s*3.41,-.96,1.62),xyz(.19,2.48,3.24),0x405366);
        m.box(xyz(s*2.73,-1.62,1.07),xyz(.48,.54,1.91),graphite);
        m.box(xyz(s*2.73,-1.334,1.18),xyz(.38,.034,1.65),black);
        louvers(m,xyz(s*2.73,-1.310,1.22),28,.28,.046);
    }
    sign(m,xyz(0,-1.76,2.895),2.28,.40,"TV CONTROL");
    for (int i=-1;i<=1;++i) crt(m,i*screenSpacing);
    m.box(xyz(0,-1.57,1.405),xyz(4.76,.83,.091),steel);
    m.box(xyz(0,-1.68,1.31),xyz(4.68,.42,.115),navy);
    m.box(xyz(-.29,-.58,.792),xyz(3.40,1.06,.095),wood,.30f);
    m.box(xyz(-.29,-1.01,.42),xyz(3.36,.091,.735),navy);
    for (double x:{-1.86,1.28}) m.box(xyz(x,-.59,.40),xyz(.14,.95,.78),wood);
    console(m,-1.075,false);
    console(m,.54,true);
    chair(m,xyz(-1.075,.12),false);
    chair(m,xyz(.54,.12),false);
}

constexpr double podium[]{0,-1.10,1.10};
constexpr double moderator=-2.16;

void pressRoom(Builder& m,bool japan)
{
    floor(m,0x465367);
    m.box(xyz(0,-1.44,1.52),xyz(9.1,.16,3.06),navy);
    m.box(xyz(-.53,.06,-.035),xyz(6.04,2.74,.075),0x36465b);
    for (int s:{-1,1}) {
        m.box(xyz(s*4.52,.24,1.53),xyz(.13,3.13,3.07),0x3a4860);
        for (int i=0;i<12;++i)
            m.box(xyz(s*(3.35+i*.092),-1.19,1.54),xyz(.079,.18,3.08),i%2?0x802c47:0x5f273e);
    }
    for (int i=-4;i<=4;++i) for (int j=0;j<5;++j) {
        const double x=i*.729,z=.72+j*.235;
        const bool pale=(i+j)%2==0;
        panel(m,xyz(x,-1.347,z),.722,.226,pale?white:blue);
        label(m,pale?"GP1":"EDS",xyz(x,-1.341,z),.099,pale?navy:white);
        if (!pale) panel(m,xyz(x,-1.342,z-.072),.27,.006,gold);
    }
    sign(m,xyz(0,-1.34,2.112),6.52,.455,japan?"SUZUKA  /  1989":"ADELAIDE  /  1989");
    m.box(xyz(-.515,.37,.788),xyz(4.75,.552,.067),wood,.31f);
    m.box(xyz(-.515,.37,.823),xyz(4.70,.520,.014),0x314563);
    for (int i=0;i<75;++i) {
        const double x=-2.856+i*.0635;
        m.box(xyz(x,.598,.405),xyz(.064,.050,.735),i%2?0x253f6e:0x192d56);
    }
    sign(m,xyz(-.52,.631,.41),3.18,.355,"PRESS CONFERENCE");
    for (double x:{-1.87,1.49}) {
        m.box(xyz(x,1.61,.75),xyz(.85,.47,.075),wood,.23f);
        m.box(xyz(x,1.61,.36),xyz(.06,.415,.72),wood);
        chair(m,xyz(x,2.17),false);
        m.box(xyz(x,1.57,.791),xyz(.35,.30,.014),cream);
        for (int j=0;j<8;++j) m.box(xyz(x,1.43+j*.029,.801),xyz(.31,.004,.002),0x7d97aa);
    }
}

void littleCar(Builder& m,Vec p,int number,double scale,double wheelTurn)
{
    const auto& colours=team(number);
    const auto screen=[&](double x,double z,double w,double h,unsigned rgb,double depth=0) {
        flat(m,p+xyz(x*scale,depth,z*scale),w*scale,h*scale,rgb,1.24f);
    };
    screen(-.325,.061,.056,.136,colours.base);
    screen(-.327,.135,.106,.018,colours.trim,.003);
    screen(0,-.041,.682,.080,colours.base);
    screen(.321,-.066,.150,.024,colours.trim,.004);
    screen(-.009,-.031,.372,.023,colours.trim,.005);
    m.face(colours.base,{p+xyz(-.27*scale,.002,-.017*scale),p+xyz(.29*scale,.002,-.017*scale),
        p+xyz(.11*scale,.002,.018*scale),p+xyz(-.023*scale,.002,.028*scale),
        p+xyz(-.057*scale,.002,.096*scale),p+xyz(-.133*scale,.002,.101*scale)},1.25f);
    for (int s:{-1,1}) {
        const Vec centre=p+xyz(s*.226*scale,.008,-.06*scale);
        m.rod(centre,centre+xyz(0,.003),.073*scale,0x121c22,22,1.13f);
        m.rod(centre+xyz(0,.004),centre+xyz(0,.008),.040*scale,0x86a3a7,15,1.10f);
        const auto turn=xyz(std::sin(wheelTurn+s)*.028*scale,.012,std::cos(wheelTurn+s)*.028*scale);
        m.rod(centre+xyz(0,.012)-turn+xyz(0,.012),centre+turn,.004*scale,black,5,1.15f);
    }
    const Vec visor=p+xyz(.066*scale,.01,.041*scale);
    m.rod(visor,visor+xyz(0,.003),.034*scale,cream,15,1.17f);
    flat(m,visor+xyz(.011*scale,.009,.007*scale),.033*scale,.012*scale,navy);
}

unsigned flagColour(Status state)
{
    switch (state) {
    case Status::racing: return mint;
    case Status::yellow: case Status::safety: return gold;
    case Status::red: return red;
    case Status::finish: return cream;
    }
    return cream;
}

void monitor(Builder& m,const Frame& frame,int i)
{
    const double x=(i-1)*screenSpacing,y=screenY+.101,z=screenZ+.052;
    flat(m,xyz(x,y,z),1.205,.695,0x192b2d);
    if (i<frame.count) {
        const auto& car=frame.leaders[i];
        flat(m,xyz(x,y+.002,z+.172),1.194,.244,0x79adcc);
        flat(m,xyz(x,y+.002,z+.001),1.194,.101,0x516c5c);
        flat(m,xyz(x,y+.002,z-.136),1.194,.177,0x687f88);
        for (int t=0;t<24;++t) {
            const double sx=x-.572+t*.049;
            const double a=(car.distance*.012+frame.time*.6+t*.94);
            const double h=.052+.07*std::abs(std::sin(a*.48));
            flat(m,xyz(sx,y+.005,z+.052+h/2),.049,h,0x476f57);
            flat(m,xyz(sx,y+.008,z-.049),.049,.036,std::sin(a)>0?cream:0xb13b3c);
        }
        const double phase=frame.time*(.73+i*.089)+car.distance*.014;
        const double centre=x+std::sin(phase)*.147;
        littleCar(m,xyz(centre,y+.012,z-.119+std::sin(phase*2)*.010),car.number,1.,phase*5);
        for (int j=0;j<10;++j) {
            const double offset=std::fmod(j*.119+frame.time*.41,1.07)-.54;
            flat(m,xyz(x+offset,y+.009,z-.208),.052,.009,0xadbcc0);
        }
        label(m,"P"+std::to_string(car.position)+"  CAR "+numeral(car.number),xyz(x,y+.011,z-.276),.071,cream,true);
        label(m,"LAP "+std::to_string(car.lap),xyz(x-.414,y+.010,z+.251),.040,navy,true);
    } else {
        for (int j=0;j<11;++j) flat(m,xyz(x,y+.005,z-.30+j*.06),1.19,.007,0x273a45);
        label(m,"NO SIGNAL",xyz(x,y+.009,z),.087,steel,true);
    }
    // The dark horizontal lines carry the texture of the picture tube glass.
    for (int j=0;j<34;++j) flat(m,xyz(x,y+.035,z-.335+j*.020),1.199,.0018,0x334852,1.1f);
    const bool active=i==frame.source && i<frame.count;
    panel(m,xyz(x-.43,screenY+.104,screenZ+.529),.34,.106,black);
    label(m,"CAM "+std::to_string(i+1),xyz(x-.43,screenY+.110,screenZ+.530),.054,active?cream:steel,true);
    flat(m,xyz(x+.515,screenY+.123,screenZ+.529),.120,.061,active?0xff3936:0x57343d,active?1.35f:1.05f);
}

void card(Builder& m,double x,int number,int rank,bool speaking)
{
    const auto& colours=team(number);
    chair(m,xyz(x,-.25));
    deskMic(m,xyz(x+.295,.47,.823));
    m.box(xyz(x,.588,.887),xyz(.55,.089,.125),cream);
    panel(m,xyz(x,.635,.839),.549,.019,rank?colours.base:gold);
    label(m,rank?"P"+std::to_string(rank)+"  "+numeral(number):"PRESS OFFICE",xyz(x,.64,.898),rank?.064:.049,navy);
    if (rank) label(m,colours.name,xyz(x,.64,.856),.024,navy);
    if (speaking) flat(m,xyz(x+.295,.535,.843),.035,.014,red,1.35f);
    const auto spot=xyz(x-.319,.384,.826);
    m.rod(spot,spot+xyz(0,0,.164),.033,0x508581,15,.58f);
    m.rod(spot+xyz(0,0,.065),spot+xyz(0,0,.109),.034,cream,15);
    m.rod(spot+xyz(0,0,.164),spot+xyz(0,0,.201),.017,0x5b9991,14,.45f);
    m.rod(spot+xyz(0,0,.197),spot+xyz(0,0,.213),.019,red,14,.38f);
}

} // namespace

const Team& team(int number)
{
    return teams[std::size_t(std::clamp((number-7)/2,0,int(teams.size())-1))];
}

void label(Builder& m,std::string_view text,Vec centre,double height,unsigned paint,bool light)
{
    if (text.empty()) return;
    const double step=height/7.;
    const double left=centre.x-.5*step*double(text.size()*6-1)+step*.5;
    for (std::size_t i=0;i<text.size();++i) {
        const auto bits=glyph(text[i]);
        for (int z=0;z<7;++z) for (int x=0;x<5;) {
            const int from=x;
            while (x<5 && ((bits[z]>>(4-x))&1)) ++x;
            if (from==x) {++x;continue;}
            const double pos=left+(double(i)*6.+.5*(from+x-1))*step;
            flat(m,xyz(pos,centre.y,centre.z+(3-z)*step),(x-from)*step,step,paint,light?1.3f:.1f);
        }
    }
}

void checks(Builder& m,Vec centre,int columns,double size,unsigned even,unsigned odd)
{
    for (int row=0;row<2;++row) for (int col=0;col<columns;++col)
        flat(m,centre+xyz((col-(columns-1)*.5)*size,0,(.5-row)*size),size,size,(row+col)%2?even:odd,.13f);
}

void sign(Builder& m,Vec centre,double width,double height,std::string_view subtitle)
{
    panel(m,centre,width,height,navy);
    const double unit=height*.5;
    const auto top=centre+xyz(0,.005,height*.482);
    flat(m,top,width,.013,gold,.1f);
    flat(m,centre+xyz(0,.005,-height*.482),width,.013,gold,.1f);
    const double x=centre.x-width*.33;
    label(m,"GP1",xyz(x,centre.y+.006,centre.z),unit,gold);
    checks(m,xyz(x+unit*1.67,centre.y+.006,centre.z),3,unit*.19,cream,navy);
    const double labelSize=std::min(unit*.59,(width*.6)*7./(double(subtitle.size())*6));
    label(m,subtitle,centre+xyz(width*.175,.006,0),labelSize,white);
}

void chair(Builder& m,Vec p,bool front)
{
    const double facing=front?1.:-1.;
    m.box(p+xyz(0,0,.43),xyz(.485,.44,.084),0x233745);
    m.box(p+xyz(0,-.231*facing,.735),xyz(.46,.076,.447),0x273a4a);
    for (int s:{-1,1}) for (int d:{-1,1})
        m.rod(p+xyz(s*.198,d*.21,0),p+xyz(s*.183,d*.195,d*facing>0?.45:.93),.017,steel,10,.55f);
}

void deskMic(Builder& m,Vec p)
{
    m.box(p+xyz(0,0,.027),xyz(.138,.15,.052),black);
    m.rod(p+xyz(0,0,.049),p+xyz(-.009,-.026,.211),.012,steel,10,.59f);
    m.rod(p+xyz(-.009,-.026,.211),p+xyz(-.101,-.19,.289),.011,black,10);
    m.rod(p+xyz(-.101,-.19,.289),p+xyz(-.12,-.229,.309),.020,steel,10);
    m.ball(p+xyz(-.132,-.255,.318),xyz(.038,.046,.035),black,13,7);
    m.rod(p+xyz(0,.079,.028),p+xyz(0,.117,.006),.005,black,8);
}

Builder room(Channel channel,bool japan)
{
    Builder m;
    switch (channel) {
    case Channel::pit: pitRoom(m,japan);break;
    case Channel::booth: boothRoom(m,japan);break;
    case Channel::control: controlRoom(m);break;
    case Channel::press: pressRoom(m,japan);break;
    }
    return m;
}

void dress(Builder& m,const Frame& frame)
{
    switch (frame.channel) {
    case Channel::pit: {
        const auto& colours=team(frame.number);
        const auto c=colours.base;
        const auto lettering=(c>>16)*3+((c>>8)&255)*6+(c&255)>1380?navy:white;
        panel(m,xyz(.52,-3.92,2.06),2.68,.385,colours.base);
        panel(m,xyz(.52,-3.916,1.865),2.69,.024,colours.trim);
        label(m,colours.name,xyz(.22,-3.911,2.078),.138,lettering);
        label(m,colours.code,xyz(1.56,-3.911,2.070),.066,lettering);
        for (const auto x:{-.82,1.86}) m.rod(xyz(x,-4.26,2.876),xyz(x,-3.94,2.236),.009,steel,9);
        break;
    }
    case Channel::booth: {
        for (int i=0;i<frame.count;++i) {
            const auto& car=frame.leaders[i];
            const double x=std::fmod(frame.time*.65+car.distance*.035+i*1.33,7.7)-3.85;
            littleCar(m,xyz(x,-3.40,1.375),car.number,.57,frame.time*12);
        }
        panel(m,xyz(0,1.043,.216),1.82,.118,black);
        std::string orderLine;
        for (int i=0;i<frame.count;++i) orderLine+="  P"+std::to_string(i+1)+"  "+numeral(frame.leaders[i].number);
        label(m,orderLine,xyz(0,1.051,.215),.060,cyan,true);
        flat(m,xyz(.992,.966,.915),.148,.072,frame.caption.speaker==Speaker::eva?red:0x633333);
        flat(m,xyz(-.992,.966,.915),.148,.072,frame.caption.speaker==Speaker::max?red:0x633333);
        break;
    }
    case Channel::control: {
        for (int i=0;i<3;++i) monitor(m,frame,i);
        flat(m,xyz(0,-1.344,1.309),1.52,.11,black);
        label(m,title(frame.status),xyz(0,-1.338,1.31),.070,flagColour(frame.status),true);
        for (int station=0;station<2;++station) for (int i=0;i<11;++i) {
            const double x=(station?.54:-1.075)+(i-5)*.093;
            const double amplitude=std::sin(frame.time*(1.3+.072*i)+i*.75);
            m.box(xyz(x,-.348+.064*amplitude,1.036),xyz(.053,.034,.027),i%4==0?red:cream,.29f);
        }
        break;
    }
    case Channel::press:
        card(m,moderator,0,0,frame.caption.speaker==Speaker::moderator);
        for (int i=0;i<frame.count;++i) {
            const int number=frame.leaders[i].number;
            card(m,podium[i],number,i+1,frame.caption.number==number);
        }
        break;
    }
}

} // namespace df::tv::scene
