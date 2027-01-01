#include "plan.hpp"
#include <algorithm>
#include <numbers>

namespace df::ui {
namespace {
constexpr Colour edge=0x091a1d,rubber=0x141a1d,nickel=0xb9c3b8,steel=0x5c6a69,ivory=0xfff1cc,brass=0xd39b46;
constexpr float pi=std::numbers::pi_v<float>;
struct Plan {
    Board& board;
    Point origin;
    float scale;
    const Plate& car;
    Point forward{scale*std::cos(car.yaw),scale*std::sin(car.yaw)},across{-forward.y,forward.x};
    bool fine=scale>=50;
    Point map(double x,double y) const {return origin+forward*float(x)+across*float(y);}
    void panel(Colour c,double a,double b,double y,double v,float opacity=1) {
        board.polygon({map(a,y),map(b,y),map(b,v),map(a,v)},c,opacity);
    }
    void rod(double x,double y,double u,double v,double r,Colour c=nickel,Colour rim=edge) {
        auto a=map(x,y),b=map(u,v);
        board.rule(a,b,rim,float(r*2)*scale);
        board.rule(a,b,c,float(r*1.12)*scale);
        if (fine && r>.014) board.rule(a,b,0xf4f1da,float(r*.44)*scale);
    }
    void oval(Colour c,double x,double y,double rx,double ry=0,float opacity=1) {
        Point a=map(x,y);
        if (ry==0) ry=rx;
        int n=fine ? (rx>.18 ? 36:18):10;
        Point last=map(x+rx,y);
        for (int i=1;i<=n;++i) {
            const float t=2*pi*i/n;
            auto p=map(x+rx*std::cos(t),y+ry*std::sin(t));
            board.triangle(a,last,p,c,opacity); last=p;
        }
    }
    void shadow() {
        auto o=origin;
        for (int j=0;j<6;++j) {
            origin=o+Point{.048f,.077f}*scale;
            double g=.013*j;
            oval(black,.43,0,2.02+g,.365+g,.074f);
            for (int s:{-1,1}) {
                if (!(car.missing&(1u<<(s==1 ? 1:0)))) panel(black,1.12-g,1.72+g,s*(.61-g),s*(.83+g),.067f);
                if (!(car.missing&(1u<<(2+(s==1))))) panel(black,-1.37-g,-.69+g,s*(.56-g),s*(.88+g),.075f);
                panel(black,-1.68-g,-.38,s*.05,s*(.37+g),.057f);
            }
        }
        origin=o;
    }
    void suspension() {
        constexpr double links[][2]={{-.37,-.06},{.31,.06},{-.13,-.095},{.21,.023},{-.34,-.023}};
        for (int s:{-1,1}) for (double x:{1.42,-1.03}) {
            double side=x>0 ? .61:.56,end=x>0 ? .54:.50;
            for (auto& link:links) rod(x+link[0],(x>0?.2:.117)*s,x+link[1],s*side,.017);
            rod(x,.22*s,x,s*end,.034,steel);
            if (fine) for (int i=0;i<8;++i) {
                double y=s*(.32+i*.02);
                rod(x-.034,y,x+.034,y+.009*s,.008);
            }
            panel(0xb6341f,x-.04,x+.04,s*(end-.05),s*(end-.025));
            rod(x-.07,s*(side-.038),x+.07,s*(side-.038),.031);
            panel(edge,x-.136,x+.136,s*(side-.033),s*(side+.08));
            panel(nickel,x-.116,x+.116,s*(side-.022),s*(side-.007));
            panel(brass,x-.03,x+.043,s*(side-.055),s*(side-.006));
            oval(edge,x,s*(side-.033),.014);
        }
    }
    void engine() {
        panel(edge,-1.3,-.23,-.21,.21);
        for (int s:{-1,1}) {
            rod(-.42,.29*s,-1.22,.16*s,.035); rod(-.39,.22*s,-.96,.34*s,.03);
            for (double y:{.277,.36}) {
                rod(-1.68,y*s,-.92,y*s,.042,0xd5c6ab);
                panel(edge,-1.7,-1.64,(y-.041)*s,(y+.041)*s);
                panel(steel,-1.686,-1.641,(y-.029)*s,(y+.016)*s);
            }
            for (int i=5;i>=0;--i) {
                double x=-.355-i*.119,y=(.44-i*.036)*s,end=(i<3?.36:.277)*s;
                rod(x,.20*s,x-.031,y*.89,.029);
                rod(x-.031,y*.89,x-.08,y,.029);
                rod(x-.08,y,x-.19,y,.029);
                rod(x-.19,y,-1.19,end,.029);
            }
            panel(edge,-1.05,-.24,.057*s,.257*s);
            panel(steel,-1.02,-.28,.075*s,.237*s);
            panel(edge,-1.005,-.29,.079*s,.219*s);
            panel(brass,-.98,-.31,.230*s,.241*s);
            for (int i=0;i<6;++i) {
                double x=-.36-i*.118,y=.151*s;
                if (fine) {rod(x,y,-.643,.02*s,.008,0xc16438);oval(nickel,x,s*.216,.008);}
                oval(edge,x,y,.062);oval(nickel,x,y,.055);
                if (fine) {oval(0xf9e7bf,x+.006,y-.006,.047);oval(0x766c52,x,y,.039);}
                oval(0x101719,x-.002,y+.003,.033);
            }
        }
        panel(0x2c4145,-1.06,-.25,-.05,.05);
        rod(-.95,0,-.34,0,.016,brass);
        oval(edge,-.65,0,.053); oval(0xcb562b,-.65,0,.035);
        panel(edge,-1.53,-1.04,-.147,.147);panel(steel,-1.5,-1.07,-.128,.128);
        panel(nickel,-1.45,-1.09,-.104,.055);
        for (int i=0;i<5;++i) {
            double x=-1.44+i*.078;
            panel(edge,x,x+.031,-.13,.13);panel(0xafb6a9,x,x+.013,-.127,.13);
        }
        panel(edge,-1.57,-1.49,-.07,.07);panel(0xa02f1f,-1.575,-1.53,-.052,.052);
    }
    void roundel() {
        double radius=car.number>=10?.24:.216;
        oval(edge,1.033,0,radius+.011); oval(ivory,1.033,0,radius);
        if (car.number==7) {
            panel(edge,1.112,1.17,-.093,.092);
            board.polygon({map(1.17,.066),map(1.126,.092),map(.895,.002),map(.895,-.071)},edge);
        } else if (car.number==8) {
            for (double x:{1.098,.969}) {
                double w=x>1?.091:.10;
                oval(edge,x,0,.084,w); oval(ivory,x,0,.033,w-.059);
            }
        } else if (car.number==9) {
            oval(edge,1.09,-.005,.099,.101); oval(ivory,1.09,-.005,.045,.041);
            board.polygon({map(1.09,.096),map(.985,.084),map(.89,-.022),map(.892,-.082),map(.946,-.082),map(1.075,.041)},edge);
        } else {
            panel(edge,.894,1.176,-.115,-.062);
            panel(edge,1.087,1.147,-.141,-.094);
            if (car.number==10) {oval(edge,1.034,.059,.143,.082);oval(ivory,1.034,.059,.089,.029);}
            else if (car.number==11) panel(edge,.894,1.176,.025,.078);
            else {
                oval(edge,1.102,.059,.079,.08);oval(ivory,1.102,.059,.029,.031);
                board.rule(map(1.06,.11),map(.92,0),edge,scale*.056f);
                panel(edge,.894,.945,-.023,.13);
            }
        }
    }
    void shell() {
        // Longitudinal stations and lacquer stops from the DF-01 artwork.
        constexpr double stations[][2]={{-.31,.257},{-.19,.343},{.4,.367},{.76,.335},{1.18,.302},
            {1.62,.282},{2,.258},{2.22,.236},{2.33,.193},{2.4,.127}};
        std::array<Colour,14> palette={0x0a201f,0x12413d,0x17675d,0x238376,0x6aada1,0x348979,0x157261,
            0x09604f,0x095649,0x064639,0x063a34,0x083530,0x0a2827,0x0c1d1d};
        if (car.paint!=teal) {
            constexpr float intensity[]={.30f,.64f,1.04f,1.23f,1.58f,1.28f,1.09f,1,.89f,.76f,.65f,.55f,.42f,.25f};
            for (int i=0;i<14;++i) palette[i]=intensity[i]>1 ? mix(car.paint,white,intensity[i]-1):mix(black,car.paint,intensity[i]);
        }
        int bands=fine ? 48:14;
        for (int i=0;i<bands;++i) {
            float s=13.f*i/(bands-1);
            auto colour=mix(palette[int(s)],palette[std::min(13,int(s)+1)],s-int(s));
            float lo=std::sin((float(i)/bands-.5f)*pi),hi=std::sin((float(i+1)/bands-.5f)*pi);
            for (int j=1;j<10;++j) {
                auto& a=stations[j-1];auto& b=stations[j];
                board.polygon({map(a[0],a[1]*lo),map(b[0],b[1]*lo),map(b[0],b[1]*hi),map(a[0],a[1]*hi)},colour);
            }
        }
        if (car.number==9 || car.number==10) {
            for (auto u:{1.87,1.945}) for (int s:{-1,1}) {
                double v=u>1.9?2.084:1.911;
                board.polygon({map(u,s*.24),map(v,s*.24),map(v+.115,0),map(u+.115,0)},car.number==10?ivory:gold);
            }
        } else if (car.number==12) {
            for (int s:{-1,1}) panel(ivory,-.31,2.4,s*.016,s*.088);
        } else {
            panel(car.number==8?0xf1bc42:ivory,-.31,2.4,-.064,.064);
            for (int s:{-1,1}) panel(car.number==7?brass:ivory,-.31,2.4,s*.075,s*.091);
        }
        oval(edge,2.308,0,.067,.128);oval(nickel,2.309,0,.057,.118);oval(edge,2.316,0,.049,.109);
        if (fine) for (int j=-3;j<=3;++j) panel(steel,2.28,2.349,j*.025-.003,j*.025+.003);
        for (int s:{-1,1}) {
            for (int j=0;j<6;++j) {
                double x=1.49+j*.049;
                panel(edge,x,x+.024,s*.12,s*.206);
                if (fine) panel(palette[4],x,x+.009,s*.12,s*.206);
            }
            if (fine) {
                for (int j=1;j<10;++j) {
                    auto& a=stations[j-1];auto& b=stations[j];
                    rod(a[0],.947*a[1]*s,b[0],.947*b[1]*s,.004,nickel,palette[10]);
                    if (j%2==0) {
                        rod(b[0],.095*s,b[0],.94*b[1]*s,.006,steel);
                        oval(ivory,b[0],.82*b[1]*s,.010);
                    }
                }
                for (double x:{-.1,.065,.23,.39,.56,.7}) oval(nickel,x,s*.308,.008);
            }
        }
        roundel();
    }

    void cockpit() {
        for (int s:{-1,1}) {
            rod(.49,.27*s,.395,.434*s,.013);
            oval(edge,.395,.43*s,.052,.078);
            oval(0xd9d6b3,.394,.43*s,.04,.065); oval(0x50716e,.405,.43*s,.027,.061);
        }
        oval(edge,.281,0,.46,.244); oval(0x91bbb3,.287,0,.437,.226);
        oval(0xbd9760,.198,0,.399,.237); oval(0x361d18,.195,0,.384,.224);
        oval(0x081414,.193,0,.369,.208); oval(0x65402e,.03,0,.149,.178);
        oval(0x222827,.078,0,.137,.165);
        for (int s:{-1,1}) {
            rod(.05,.109*s,.217,.152*s,.049,0xe2d7ba); rod(.217,.152*s,.353,.107*s,.039,0xe2d7ba);
            oval(edge,.345,.112*s,.044); oval(0x93512f,.365,.112*s,.023);
        }
        oval(0xa5663c,.394,0,.044,.141); oval(edge,.397,0,.026,.124);
        rod(.39,-.101,.39,.101,.009);oval(brass,.392,0,.017);
        rod(-.228,-.217,-.228,.217,.028); rod(-.17,-.155,-.17,.155,.023,steel);
        constexpr Colour helmets[][4]={{0x8d241c,0xda3016,0xf65421,0},{0xaf6316,0xffbe18,0xffe25e,0x143731},
            {0x0e2152,0x174ba0,0x4392df,0xffcf33},{0xb1b2a7,0xf8f5df,0xfffdf0,0xa51917},
            {0x662b10,0xf37213,0xffa536,0x202334},{0x0d534a,0x24b3a0,0x98f4d7,0}};
        auto& palette=helmets[std::clamp(car.number-7,0,5)];
        oval(edge,.031,0,.147);oval(ivory,.031,0,.135);oval(palette[0],.032,0,.122);
        oval(palette[1],.038,-.012,.103);oval(palette[2],.053,-.035,.067);
        if (palette[3]) {panel(palette[3],-.085,.11,-.027,.027);panel(ivory,-.078,.11,-.027,-.018);}
        oval(edge,.134,0,.048,.093);oval(0x406269,.138,-.016,.029,.063);oval(0xffe2a6,.054,-.058,.025,.020);
    }
    void wheel(bool front,int sign) {
        auto saved=origin,ax=forward,ay=across;
        origin=map(front ? 1.42:-1.03,sign*.72);
        if (front) {
            forward=ax*std::cos(car.steer)+ay*std::sin(car.steer);
            across={-forward.y,forward.x};
        }
        double r=front?.306:.344,w=front?.112:.16;
        for (auto k:{1.,.89,.85})
            board.polygon({map(-r,-.8*w*k),map(-.88*r,-w*k),map(.88*r,-w*k),map(r,-.8*w*k),
                map(r,.8*w*k),map(.88*r,w*k),map(-.88*r,w*k),map(-r,.8*w*k)},k==1 ? rubber:k>.88?0x282e30:0x383d3f);
        constexpr Colour tyre[]={0x181c20,0x24282b,0x343a3d,0x434a4c,0x4c5252,0x444947,0x323737,0x1a2225};
        for (int j=-4;j<4;++j) panel(tyre[j+4],r*std::sin(j*pi/8),r*std::sin((j+1)*pi/8),-.79*w,.79*w);
        for (auto y:{-.68,-.26,.26,.68}) panel(rubber,-r,r,(y-.05)*w,(y+.05)*w);
        if (fine) for (int j=-5;j<5;++j) for (int s:{-1,1}) {
            float a=(j+car.phase)*pi/10;
            board.rule(map(r*std::sin(a),.32*s*w),map(r*std::sin(a+.06f),.84*s*w),0x202526,scale*.013f);
        }
        origin=saved; forward=ax; across=ay;
    }
    void foil(bool front) {
        double centre=front ? 2.11:-1.64,span=front ? .8:.72;
        for (int s:{-1,1}) {
            auto inner=front ? s*.18:0.;
            panel(edge,centre-.18,centre+.18,inner,span*s);
            if (!front) rod(-1.38,s*.12,-1.65,s*.41,.032);
            constexpr float tones[]={.35f,.6f,.82f,1.f,1.45f,1.14f,.69f};
            for (int j=0;j<7;++j) {
                double x=centre-.16+j*.045;
                panel(tones[j]<=1 ? mix(black,car.paint,tones[j]):mix(car.paint,white,tones[j]-1),x,x+.045,inner,span*s);
            }
            panel(ivory,centre-.08,centre-.05,inner,span*s);
            panel(edge,centre-.2,centre+.18,s*(span-.018),s*(span+.02));
            rod(centre-.19,s*span,centre+.15,s*span,.012);
        }
    }
    void draw() {
        shadow(); suspension();
        if (car.ground) for (int s:{-1,1}) {
            panel(edge,-.63,1.02,s*.27,s*.65);
            panel(car.paint,-.61,.97,s*.31,s*.63);
            panel(nickel,-.61,.97,s*.60,s*.616);
            for (int n=0;n<6;++n) panel(dark,.62+.05*n,.65+.05*n,s*.35,s*.56);
        }
        engine(); shell(); cockpit();
        for (int i=0;i<4;++i) if (!(car.missing&(1u<<i))) wheel(i<2,(i%2)?1:-1);
        if (car.front) foil(true);
        if (car.rear) foil(false);
        if (fine) for (int i=0;i<3;++i) if (!car.sponsors[i].empty()) {
            auto q=map(i==0 ? 1.96:i==1 ? .76:-1.52,i==1?.208:0.);
            board.label(q.x,q.y-3,upper(car.sponsors[i]),7,ivory,Face::mono,scale*.52f,Align::centre);
        }
    }
};
}
void carPlan(Board& b,Point origin,float scale,const Plate& spec) {
    Plan{b,origin,scale,spec}.draw();
}
} // namespace df::ui
