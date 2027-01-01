#include "adelaide_response.hpp"

namespace df::personnel::detail {
namespace {
using adelaide::responseType;
constexpr unsigned cobalt=0x26497e,beige=0xd6c6a2,amber=0xff8e1e,signal=0xbc2718,
                   cream=0xfffcde,mint=0x83f0b3,teal=0x126b71,clinical=0xe0eded;
void panel(Builder& b,double x,double y,double z,double w,double h,const char* text,unsigned colour,unsigned bg)
{
    b.box(xyz(x,y,z),xyz(w,.03,h),bg);
    responseType(b,text,xyz(x,y+.017,z),xyz(.90*w,0),xyz(0,0,.63*h),colour);
}
void display(Builder& b,double x,double y,double z,double w,double h,int row)
{
    b.box(xyz(x,y-.18,z),xyz(w,.39,h),steel);
    b.box(xyz(x,y+.018,z+.015),xyz(.88*w,.025,.80*h),ink);
    for (int k=0;k<4;++k) {
        const auto colour=k==0?amber:k==row?white:0x57bca7;
        for (int pos=0;pos<3;++pos) {
            const double l=w*(.074+.013*((row+pos*7+k*3)%7));
            b.box(xyz(x+(.25*pos-.30)*w+l/2,y+.033,z+(.27-.16*k)*h),xyz(l,.004,.036*h),colour);
        }
    }
}
Builder tower(bool japan)
{
    Builder b;
    b.box(xyz(0,0,-.105),xyz(7.6,3.95,.21),0x586374);
    b.box(xyz(0,-1.8,1.43),xyz(7.58,.14,2.9),navy);
    b.box(xyz(0,0,2.93),xyz(7.98,4.1,.19),steel);
    for (int side:{-1,1}) {
        b.box(xyz(side*3.72,0,1.37),xyz(.14,3.6,2.84),cobalt);
        b.rod(xyz(side*3.65,1.76,0),xyz(side*3.65,1.76,2.89),.068,metal);
        b.box(xyz(side*3.65,0,1.95),xyz(.03,3.02,.62),cream);
        b.box(xyz(side*1.21,-.35,2.77),xyz(2.13,.24,.069),cream);
        b.box(xyz(side*2.79,-1.704,.95),xyz(1.5,.07,1.4),cobalt);
        for (int i=0;i<3;++i) display(b,side*(2.26+i*.52),-1.29,1.13,.46,.43,i);
    }
    b.box(xyz(0,.84,.98),xyz(6.94,.65,.09),0x9d815f);
    b.box(xyz(0,1.113,.51),xyz(6.94,.08,.953),navy);
    panel(b,0,1.17,.59,4.89,.43,"RACE CONTROL",cream,cobalt);
    for (int i=-1;i<=1;++i) {
        double x=1.78*i;
        b.box(xyz(x+.39,.79,1.053),xyz(.41,.31,.02),cream);
        for (int j=0;j<8;++j)
            b.box(xyz(x+.37,.69+j*.029,1.065),xyz(.285-.02*(j%4),.008,.003),steel);
        b.box(xyz(x-.28,.96,1.077),xyz(.37,.20,.12),rubber);
        for (int j=-3;j<=3;++j)
            b.rod(xyz(x-.28+.046*j,.97,1.135),xyz(x-.28+.046*j,.97,1.16),.016,j==i?red:cream);
        b.rod(xyz(x-.43,.864,1.13),xyz(x-.26,.69,1.39),.013,ink);
        b.ball(xyz(x-.26,.69,1.39),xyz(.029,.043,.03),ink);
    }
    panel(b,0,1.7,2.72,6.2,.28,japan?"SUZUKA  1989":"ADELAIDE  1989",gold,navy);
    return b;
}

Builder fastback()
{
    Builder b;
    struct Section {double x,w,base,shoulder,roof,top;};
    constexpr Section profile[]{
        {-2.24,.791,.30,.77,.82,.77},{-2.04,.86,.238,.828,.893,.815},
        {-1.62,.899,.265,.89,.955,.78},{-.81,.894,.241,.89,1.37,.724},
        {-.46,.9,.247,.91,1.429,.712},{.366,.875,.236,.872,1.395,.677},
        {.987,.862,.233,.839,.938,.779},{1.83,.846,.286,.756,.807,.776},{2.186,.776,.333,.632,.693,.75}};
    auto p=[](Section a,int sign,int i) {
        if (!i) return xyz(a.x,sign*a.w*.947,a.base);
        if (i==1) return xyz(a.x,sign*a.w,a.shoulder);
        return xyz(a.x,sign*a.top,a.roof);
    };
    for (int i=1;i<int(std::size(profile));++i) {
        const auto l=profile[i-1],r=profile[i];
        for (int s:{-1,1}) for (int j=0;j<2;++j) {
            const auto paint=j && i>=3 && i<=6 ? 0x264157u:white;
            b.face(paint,{p(l,s,j),p(r,s,j),p(r,s,j+1),p(l,s,j+1)},j?.8f:.37f);
        }
        b.face(i==3 || i==6?0x294b60:white,{p(l,-1,2),p(l,1,2),p(r,1,2),p(r,-1,2)},.65f);
    }
    for (int s:{-1,1}) {
        b.box(xyz(s<0?-2.203:2.139,0,.53),xyz(.119,1.567,.43),white);
        b.box(xyz(s<0?-2.24:2.174,0,.337),xyz(.178,1.674,.145),navy);
        b.box(xyz(2.227,s*.547,.611),xyz(.038,.39,.151),cream);
        b.box(xyz(-2.282,s*.516,.63),xyz(.042,.451,.185),red);
        b.box(xyz(-2.033,s*.656,.933),xyz(.061,.061,.198),white);
        b.box(xyz(0,s*.903,.488),xyz(3.73,.017,.228),navy);
        b.box(xyz(-.05,s*.906,.629),xyz(3.69,.019,.061),gold);
        for (int k=-4;k<=4;++k) for (int j=0;j<2;++j)
            b.box(xyz(k*.107,s*.923,.43+.11*j),xyz(.103,.021,.105),((j+k)%2)?navy:white);
        responseType(b,"SAFETY CAR",xyz(0,s*.916,.787),xyz(s*1.33,0),xyz(0,0,.164),navy);
        for (double x:{-.81,-.19,.398})
            b.rod(xyz(x+(x>0?.48:-.05),s*.893,.879),xyz(x,s*.694,1.4),.031,white);
        b.rod(xyz(.73,s*.84,.92),xyz(.72,s*1.,1.),.03,navy);
        b.ball(xyz(.727,s*.986,1.),xyz(.102,.14,.067),navy);
        b.rod(xyz(-.175,s*.443,1.417),xyz(-.175,s*.443,1.52),.039,ink);
    }
    b.box(xyz(2.229,0,.525),xyz(.036,.666,.136),ink);
    for (int i=-4;i<=4;++i) b.box(xyz(2.25,i*.069,.525),xyz(.01,.009,.128),steel);
    b.box(xyz(-2.028,0,1.052),xyz(.196,1.612,.049),navy);
    b.box(xyz(-.175,0,1.526),xyz(.217,1.296,.075),ink);
    for (double d:{-.525,-.262,.262,.525}) b.box(xyz(-.175,d,1.61),xyz(.217,.256,.114),0xa34305);
    return b;
}
Builder tyre() {
    Builder b;
    b.rod(xyz(0,-.111),xyz(0,.111),.309,rubber,32);
    for (int s:{-1,1}) {
        b.rod(xyz(0,s*.105),xyz(0,s*.119),.207,metal,24);
        b.rod(xyz(0,s*.12),xyz(0,s*.121),.179,0x313a46,24);
        b.rod(xyz(0,s*.12),xyz(0,s*.143),.078,steel,16);
        for (int j=0;j<6;++j)
            b.rod(xyz(0,s*.123),xyz(std::cos(tau*j/6)*.179,s*.123,std::sin(tau*j/6)*.179),.022,metal,6);
    }
    return b;
}
Builder appliance(bool japan)
{
    Builder b;
    b.box(xyz(0,0,.78),xyz(7.57,2.17,.49),steel);
    b.box(xyz(2.41,0,1.42),xyz(2.32,2.46,1.16),signal);
    b.box(xyz(2.39,0,2.95),xyz(2.42,2.54,.166),red);
    b.box(xyz(2.4,-1.18,2.25),xyz(2.3,.15,1.41),0x541913);
    b.box(xyz(-1.3,0,1.86),xyz(4.95,2.37,1.913),signal);
    b.box(xyz(-1.38,0,2.926),xyz(4.78,2.43,.24),steel);
    for (int side:{-1,1}) {
        const double y=side*1.22;
        b.box(xyz(-1.307,y,2.65),xyz(4.81,.068,.14),cream);
        b.box(xyz(-1.307,y,1.1),xyz(4.8,.068,.14),gold);
        for (double x:{1.266,2.089,3.526}) b.rod(xyz(x,y,1.84),xyz(x-(x>3?.12:0.),y,2.957),.051,red);
        b.box(xyz(2.37,y,1.777),xyz(2.29,.068,.167),cream);
        responseType(b,"FIRE",xyz(2.37,y+side*.052,1.425),xyz(side*1.12,0),xyz(0,0,.328),white);
        for (int i=0;i<4;++i) for (int k=0;k<11;++k)
            b.box(xyz(-3.05+i*1.175,y,1.26+.116*k),xyz(1.047,.057,.106),k%2==0?metal:0x969fa2);
        for (double x:{-2.462,2.395}) {
            b.rod(xyz(x,side*.895,.491),xyz(x,side*1.238,.491),.491,rubber,28);
            b.rod(xyz(x,side*1.23,.491),xyz(x,side*1.26,.491),.287,steel,22);
            b.rod(xyz(x,side*1.259,.491),xyz(x,side*1.3,.491),.131,signal,18);
        }
        b.rod(xyz(-3.45,side*.55,3.146),xyz(3.04,side*.55,3.146),.062,cream);
        b.rod(xyz(3.1,side*.67,3.04),xyz(3.1,side*.67,3.24),.114,0x288ddd,20);
        b.box(xyz(3.602,side*.818,1.184),xyz(.048,.59,.226),cream);
    }
    b.box(xyz(3.61,0,1.72),xyz(.187,2.461,.283),red);
    b.box(xyz(3.592,0,1.345),xyz(.061,.94,.654),ink);
    for(int i=0;i<16;++i)b.rod(xyz(-3.41+i*.39,-.56,3.14),xyz(-3.41+i*.39,.56,3.14),.035,metal);
    b.box(xyz(-1.426,1.277,1.59),xyz(1.722,.19,1.38),navy);
    panel(b,-1.426,1.38,2.083,1.522,.207,"PUMP  04",cream,signal);
    for(int i=0;i<5;++i) {
        double x=-2.04+i*.31;
        b.rod(xyz(x,1.318,1.812),xyz(x,1.417,1.812),.136,steel,19);
        b.rod(xyz(x,1.416,1.812),xyz(x,1.422,1.812),.111,cream,18);
        b.rod(xyz(x,1.429,1.812),xyz(x+std::cos(.49*i)*.094,1.429,1.812+std::sin(.49*i)*.094),.011,signal);
        b.rod(xyz(x,1.309,1.347),xyz(x,1.51,1.347),.102,metal,14);
        b.rod(xyz(x,1.51,1.347),xyz(x,1.52,1.347),.081,ink,14);
        b.box(xyz(x,1.486,1.465),xyz(.189,.058,.049),red);
    }
    for (int i=0;i<16;++i) {
        auto end=[](int n){double t=n/16.;return xyz(-1.421-2.971*t,1.479+1.22*t+.19*std::sin(t*tau),.064+1.304*std::pow(1-t,5));};
        b.rod(end(i),end(i+1),.065,0xe1b55d,10);
    }
    b.box(xyz(0,0,-.17),xyz(36,25,.33),0x6d777d);
    b.box(xyz(0,-4,2.7),xyz(29,.2,5.4),steel);
    for(int i=-9;i<=9;i+=6) {
        b.box(xyz(i,-3.81,2.3),xyz(5.61,.145,4.6),navy);
        for (int j=0;j<22;++j)b.box(xyz(i,-3.69,.1+j*.197),xyz(5.44,.17,.18),j==12?glass:0xb5bfbc);
    }
    panel(b,1,-3.63,4.965,7.5,.62,japan?"SUZUKA FIRE STATION":"ADELAIDE FIRE STATION",cream,signal);
    return b;
}

Builder flightPad() {
    Builder b;
    b.rod(xyz(0,0,-.38),xyz(0,0,-.008),12.,0x4a565b,56);
    for (int n=0;n<64;++n) {
        const auto p=[](int i){return xyz(7.1*std::cos(tau*i/64),7.1*std::sin(tau*i/64),-.042);};
        b.rod(p(n),p(n+1),.11,gold);
        if (!(n%4)) b.ball(p(n)*1.35f,xyz(.098,.098,.195),0xff7121);
    }
    for (int s:{-1,1}) b.box(xyz(s*1.864,0,-.011),xyz(.474,6.218,.04),white);
    b.box(xyz(0,0,-.011),xyz(3.716,.49,.04),white);
    return b;
}
Builder aircraft() {
    Builder b;
    constexpr unsigned paint=0xffb214;
    b.ball(xyz(0,-.775,-.438),xyz(1.095,2.766,.599),paint,24,14);
    b.ball(xyz(0,-1.603,.184),xyz(1.126,1.914,1.168),signal,24,14);
    b.ball(xyz(0,-1.35,1.112),xyz(.818,1.638,.704),paint,24,12);
    b.rod(xyz(0,-1.44,1.058),xyz(0,-1.44,2.24),.139,steel,18);
    b.rod(xyz(0,-1.44,2.17),xyz(0,-1.44,2.31),.33,ink,20);
    b.ball(xyz(0,.614,1.512),xyz(1.1,1.222,.154),signal,26,10);
    b.box(xyz(0,.02,.167),xyz(2.124,.247,1.496),rubber);
    b.box(xyz(0,1.606,-.108),xyz(1.402,.46,.352),navy);
    b.rod(xyz(0,2.013,-.39),xyz(0,1.557,1.466),.042,ink);
    for(int side:{-1,1}) {
        double s=side;
        b.rod(xyz(s*.97,1.429,-.345),xyz(s*.901,1.27,1.458),.059,rubber);
        b.rod(xyz(s*.987,.17,-.322),xyz(s*.955,.089,1.512),.074,paint);
        b.rod(xyz(s*.99,.22,.053),xyz(s*.987,1.473,.042),.065,signal);
        b.rod(xyz(s*.97,1.429,-.296),xyz(0,2.013,-.32),.062,paint);
        b.rod(xyz(s*.91,1.262,1.422),xyz(0,1.553,1.45),.063,signal);
        b.box(xyz(s*.49,.45,.39),xyz(.606,.133,.869),navy);
        b.box(xyz(s*.49,.854,-.028),xyz(.604,.752,.154),ink);
        b.box(xyz(s*.449,1.554,.029),xyz(.695,.117,.263),0x303944);
        b.rod(xyz(s*.449,1.354,.002),xyz(s*.449+.144,1.241,.577),.021,ink);
        b.rod(xyz(s*.449+.144,1.241,.555),xyz(s*.449+.144,1.241,.607),.032,steel);
        b.rod(xyz(s*.449-.238,1.282,.078),xyz(s*.449-.238,1.301,.5),.024,navy);
        for (int j=-2;j<=2;++j)
            b.rod(xyz(s*.449+j*.117,1.483,.05),xyz(s*.449+j*.117,1.491,.05),.049,j==1?mint:steel,12);
        for (double y:{-2.024,.388})
            b.rod(xyz(s*.724,y,-.573),xyz(s*1.23,y,-1.408),.061,steel);
        b.rod(xyz(s*1.23,-2.81,-1.404),xyz(s*1.23,1.67,-1.404),.084,navy);
        b.rod(xyz(s*1.23,1.67,-1.404),xyz(s*1.23,1.987,-1.262),.084,navy);
        b.box(xyz(s*1.11,-1.74,.221),xyz(.044,1.398,.863),cream);
        b.box(xyz(s*1.138,-1.74,.221),xyz(.033,.247,.715),signal);
        b.box(xyz(s*1.138,-1.74,.221),xyz(.034,.709,.235),signal);
        b.box(xyz(s*.986,-6.171,.812),xyz(2.02,.613,.086),paint);
        b.rod(xyz(s*.483,-1.79,1.054),xyz(s*.483,-2.984,1.474),.176,steel,16);
    }
    b.limb(xyz(0,-2.349,.354),xyz(0,-9.006,1.488),{{0,.601,paint},{.31,.403,paint},{.62,.261,signal},{.816,.195,cream},{1,.128,signal}},16);
    b.face(signal,{xyz(0,-7.593,1.39),xyz(0,-8.983,2.709),xyz(0,-9.536,2.707),xyz(0,-9.064,.352)});
    b.rod(xyz(-.258,-8.937,1.7),xyz(.199,-8.937,1.7),.116,rubber);
    return b;
}
Builder blade(bool tail) {
    Builder b;
    const int count=tail?2:4;
    for (int k=0;k<count;++k) {
        double t=tau*k/count;
        auto p=[&](double u,double v) {
            double x=std::cos(t)*u+std::sin(t)*v,y=std::sin(t)*u-std::cos(t)*v;
            return tail?xyz(0,x*.178,y*.405):xyz(x,y,0.);
        };
        b.rod(p(0,0),p(.8,0),tail?.036:.074,metal);
        b.face(ink,{p(.6,.15),p(6.054,.15),p(6.171,-.096),p(.6,-.155)});
        b.face(gold,{p(6.054,.15),p(6.47,.15),p(6.53,-.096),p(6.171,-.096)});
    }
    return b;
}
Builder treatment(bool japan)
{
    Builder b;
    b.box(xyz(0,0,-.09),xyz(12,14,.18),0xb9c9c4);
    b.box(xyz(0,-2.238,1.568),xyz(9,.144,3.136),clinical);
    b.box(xyz(0,-2.142,1.406),xyz(9,.062,.296),teal);
    b.box(xyz(0,-.622,3.21),xyz(9,4.842,.186),0xe1e4dc);
    panel(b,0,-2.063,2.636,3.456,.402,japan?"SUZUKA MEDICAL CENTRE":"ADELAIDE MEDICAL CENTRE",cream,teal);
    for (int s:{-1,1}) {
        b.box(xyz(s*3.738,.24,1.64),xyz(.117,4.96,3.28),0xafd1ca);
        b.box(xyz(s*2.58,-1.904,.56),xyz(1.33,.568,1.12),white);
        b.box(xyz(s*2.58,-1.904,1.12),xyz(1.397,.622,.063),metal);
        for (int i=0;i<5;++i) {
            b.box(xyz(s*2.58,-1.59,.14+.203*i),xyz(1.282,.026,.172),0x8ba7a3);
            b.box(xyz(s*2.58,-1.541,.199+.203*i),xyz(.321,.075,.023),white);
            b.rod(xyz(s*2.15+s*.151*i,-1.734,1.165),xyz(s*2.15+s*.151*i,-1.734,1.298+.017*i),.044,i%2?teal:cream);
        }
        b.box(xyz(s*1.76,-.148,3.057),xyz(2,.616,.085),cream);
        b.rod(xyz(s*.824,0,.161),xyz(-s*.824,0,.684),.047,steel);
        b.rod(xyz(s*.952,-.318,.696),xyz(s*.952,.32,.696),.035,metal);
        for (int j:{-1,1})
            b.rod(xyz(s*.827,j*.278-.043,.101),xyz(s*.827,j*.278+.043,.101),.101,rubber,16);
    }
    b.box(xyz(0,0,.706),xyz(2.299,.786,.092),steel);
    b.box(xyz(0,0,.827),xyz(2.28,.769,.155),0x28818b);
    b.box(xyz(-.858,0,.94),xyz(.566,.576,.176),cream);
    b.ball(xyz(-.871,0,1.084),xyz(.152,.114,.126),0xb97854,20,14);
    b.ball(xyz(-.948,0,1.055),xyz(.127,.12,.127),0x422b22);
    b.ball(xyz(.174,0,.993),xyz(.852,.279,.221),0x95d6dc,23,12);
    for(int i=0;i<4;++i)b.rod(xyz(-.334+i*.276,-.209,1.066),xyz(-.334+i*.276,.217,1.098),.025,0xb4e7df);
    b.rod(xyz(-1.434,-.635,0),xyz(-1.434,-.635,1.528),.042,steel);
    b.box(xyz(-1.434,-.635,1.494),xyz(.756,.294,.535),0xaaa994);
    b.box(xyz(-1.434,-.469,1.494),xyz(.674,.049,.447),ink);
    b.rod(xyz(1.156,-.668,.118),xyz(1.156,-.668,2.376),.024,metal);
    b.rod(xyz(1.156,-.668,2.29),xyz(.873,-.668,2.29),.021,metal);
    b.box(xyz(.93,-.668,2.039),xyz(.175,.094,.398),clinical);
    return b;
}
}
void responseEquipment(std::map<Model,std::vector<Vertex>>& meshes)
{
    auto add=[&](Part part,Builder b,unsigned variant=0){meshes.emplace(Model{part,variant},std::move(b.data));};
    for (bool japan:{false,true}) {
        add(Part::controlTower,tower(japan),japan);
        add(Part::fireAppliance,appliance(japan),japan);
        add(Part::hospital,treatment(japan),japan);
    }
    add(Part::safetyCar,fastback());
    add(Part::safetyTyre,tyre());
    add(Part::flightPad,flightPad());
    add(Part::rescueCabin,aircraft());
    add(Part::airBlade,blade(false));
    add(Part::tailRotor,blade(true));
}
} // namespace df::personnel::detail
