#include "broadcast.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui {
namespace {
constexpr Colour metal=0x798684,bright=0xe6e8d8,rubber=0x0c1114,ivory=0xf2ebce,signal=0xf72b10;
Point rotate(float degrees) {
    float radians=degrees*(std::numbers::pi_v<float>/180);
    return {std::cos(radians),std::sin(radians)};
}
Colour paint(Colour c,float gain) {
    auto tone=[=](int i){return unsigned(std::min(255.f,float((c>>i)&255u)*gain))<<i;};
    return tone(16)|tone(8)|tone(0);
}
struct Layer {float a,b;Colour colour;};
struct Tone {float width;Colour colour;};
struct Instruments {
    Board& b;
    Box area;
    float scale;
    Colour body;
    Point xy(Point p) const {return {area.x+p.x*scale,area.bottom()+(p.y-768)*scale};}
    Box bounds(Box a) const {auto p=xy({a.x,a.y});return {p.x,p.y,a.w*scale,a.h*scale};}
    void circle(Point p,float r,Colour c) {b.ellipse(xy(p),r*scale,r*scale,c,1,r>24?72:18);}
    void rod(Point p,Point q,float width,Colour c) {b.rule(xy(p),xy(q),c,width*scale);}
    void centred(Point p,std::string_view txt,int size,Colour c,float w=50,Face face=Face::mono) {
        auto q=xy(p);
        int height=std::max(6,int(std::round(float(size)*scale*(face==Face::mono?.72f:1.f))));
        b.label(q.x,q.y-height*.5f,txt,height,c,face,w*scale,Align::centre,.35f*scale);
    }
    void rivet(Point p,float r=6) {
        circle(p+Point{0,2},r+1,rubber);circle(p,r,metal);
        circle(p-Point{0,1},r-1,bright);circle(p+Point{1,1},r-2,0x6c746f);
        rod(p+Point{-r+2,2},p+Point{r-2,-2},2,rubber);
    }
    void mirrors(unsigned rear) {
        for(int side:{-1,1}) {
            auto point=[side](float distance,float y){return Point{640+side*distance,y};};
            for (auto layer:std::initializer_list<Layer>{
                {16,1,rubber},{13,0,metal},{11,1,0x3e494a},{4,-4,0xbbcdcf},{1,-6,bright}}) {
                auto [wide,dy,c]=layer;
                auto a=point(474,477+dy),q=point(349,543+dy),z=point(278,608+dy);
                rod(a,q,wide,c);rod(q,z,wide,c);circle(q,wide*.5f,c);
            }
            auto centre=point(510,449.5f);
            for (auto layer:std::initializer_list<Layer>{
                 {2,28,rubber},{0,26,body},{0,21,rubber},{0,19,metal},{-1,16,0xc2c9c1},{-2,13,bright},
                 {0,10,0x5a686c},{0,7,rubber}}) {
                auto [dy,grow,c]=layer;
                b.ellipse(xy(centre+Point{0,dy}),(209+grow)*scale*.5f,(83+grow)*scale*.5f,c,1,84);
            }
            if (rear) b.mirror(bounds({centre.x-104.5f,408,209,83}),rear,side==1);
            rivet(point(447,497));
        }
    }
    void cowl() {
        struct Band {float offset;Colour colour;};
        const Band trim[]={{0,rubber},{3,paint(body,.62f)},{7,paint(body,1.3f)},{11,body},{26,paint(body,.7f)},
            {29,metal},{31,bright},{33,0x54615f},{37,rubber},{41,0x2a3234}};
        // Build each strip once, using adjacent samples of the same curved lip.
        auto arch=[](float x){float a=(x-640)/470;return 512.f+128*a*a;};
        for (int j=0;j<192;++j) {
            float x=64.f+6*j,y=arch(x),z=arch(x+6);
            for(size_t i=0;i<std::size(trim);++i) {
                auto [dy,c]=trim[i];bool last=i+1==std::size(trim);
                auto a=xy({x,y+dy}),q=xy({x+6,z+dy});
                auto e=xy({last?x+6+(x-634)/9:x+6,last?806:z+trim[i+1].offset});
                auto d=xy({last?x+(x-640)/9:x,last?806:y+trim[i+1].offset});
                b.triangle(a,q,e,c);b.triangle(a,e,d,c);
            }
        }
        for(int sign:{-1,1}) {
            for(auto [dx,dy]:{Point{242,578},{325,607},{389,639},{441,666},{497,696},{216,677},{324,677},{370,677}})
                rivet({640+sign*dx,dy},5);
            rivet({640.f+sign*90,577});
            for(int j=0;j<6;++j) {
                Point p{640.f+sign*(404+15*j),665.f+7*j};
                rod(p,p+Point{0,23},8,metal);rod(p,p+Point{0,21},8,rubber);
            }
        }
        for(float x:{368.f,404.f,876.f,912.f}) {
            circle({x,656},11,rubber);circle({x,656},9,bright);circle({x,656},7,metal);
            rod({x,655},{x+3,641},8,rubber);rod({x,655},{x+3,641},5,bright);
            circle({x+3,640},5,metal);circle({x+3,639},3,bright);
        }
    }
    void gauge(Point p,float radius,int marks,int subdivisions,float value,int units=0,bool v10=false) {
        bool tach=radius>60;
        for (auto layer:std::initializer_list<Layer>{
            {-4,3,0x06090c},{-2,0,0x505a5c},{0,0,bright},{2,1,0x788380},{4,1,rubber},{7,1,0x172224}}) {
            auto [gap,y,c]=layer;circle(p+Point{0,y},radius-gap,c);
        }
        auto sweep=[tach](float t){return rotate(tach?135+270*t:162+216*t);};
        for(int j=0;j<=marks*subdivisions;++j) {
            bool major=j%subdivisions==0;
            auto ray=sweep(float(j)/(marks*subdivisions));
            bool warning=tach && j>=(v10?7.25f:9.5f)*subdivisions;
            Colour col=warning?signal:ivory;
            Point edge=p+ray*(radius-9);
            rod(edge,edge-ray*(major?9.f:4.f),major||warning?2.f:1.f,col);
            if (major) {
                int k=j/subdivisions;
                auto tag=units?std::to_string(k*units):k==0?std::string("R"):k==1?std::string("N"):std::to_string(k-1);
                centred(p+ray*(radius-(tach?26.f:24.f)),tag,tach?14:11,col,26);
            }
        }
        Point needle=sweep(std::clamp(value,0.f,1.f)),side{-needle.y,needle.x};
        auto base=p-needle*10;
        b.triangle(xy(p+needle*(radius-(tach?9.f:8.f))),xy(base+side*2.5f),xy(base-side*2.5f),signal);
        circle(p,8,rubber);circle(p,6,bright);circle(p,4,metal);
    }
    void panel(const Car& car,const PowertrainSpec& spec,bool v10) {
        int speed=int(std::round(std::abs(car.speed)*3.6));
        double rpm=car.rpm;
        if (v10 && rpm>0 && !spec.engine.voice1989) {
            const double t=std::clamp((rpm-spec.idleRpm)/std::max(1.,spec.redlineRpm-spec.idleRpm),0.,1.);
            rpm=std::lerp(double(spec.engine.idleRpm),double(spec.engine.redlineRpm),t);
        }
        gauge({640,619},73,v10?8:11,v10?8:4,float(rpm)/(v10?16000.f:11000.f),v10?2:1,v10);
        gauge({485,646},56,3,10,float(speed)/300,100);
        gauge({795,646},56,6,2,float(car.gear+1)/6);
        centred({640,640},"RPM",12,ivory);
        centred({640,657},"×1000",12,ivory,64);
        centred({485,680},"KM/H",12,ivory);
        centred({795,680},"GEAR",12,ivory);
        for(float x:{485.f,795.f}) {
            b.rect(bounds({x-18,655,36,18}),rubber);
            centred({x,664},x<640?digits(speed,3):car.gear<0?"R":!car.gear?"N":std::to_string(car.gear),17,bright,34);
        }
        for (float x:{575.f,705.f}) {
            circle({x,572},8,rubber);circle({x,572},6,rpm>(v10?14500:9700)?signal:0x642a1c);
        }
    }
    void wheel(float turn) {
        Point p{640,766};
        for(float degrees:{-4.f,90.f,184.f}) {
            Point direction=rotate(turn+degrees),side{-direction.y,direction.x};
            for (auto [width,c]:{Tone{17,rubber},{15,bright},{13,0x949f9e}}) {
                b.polygon({xy(p+side*(width*1.5f)),xy(p+direction*265+side*width),
                           xy(p+direction*265-side*width),xy(p-side*(width*1.5f))},c);
            }
            for (int i=0;i<6;++i) {
                auto q=p+direction*(76.f+i*30);
                circle(q,11.f-i,bright);circle(q-Point{0,1},10.f-i,rubber);circle(q-Point{0,1},8.f-i,0x273030);
            }
        }
        constexpr int segments=192;
        for (auto layer:std::initializer_list<Layer>{
            {286,34,rubber},{283,28,0x472012},{280,22,0x672c17},{278,16,0x833f21},{276,7,0xa2542d},{274,3,0xb36236}}) {
            auto [radius,width,c]=layer;
            Point u=rotate(180);
            for (int j=1;j<=segments/2+1;++j) {
                Point v=rotate(180+360.f*j/segments);
                b.polygon({xy(p+u*radius),xy(p+v*radius),xy(p+v*(radius-width)),xy(p+u*(radius-width))},c);u=v;
            }
        }
        for(int j=0;j<128;++j) {
            float theta=turn+360.f*j/128;
            rod(p+rotate(theta)*257,p+rotate(theta+1.2f)*257,2,0xc3854b);
        }
        auto marker=rotate(turn-90);
        rod(p+marker*253,p+marker*285,15,rubber);rod(p+marker*254,p+marker*284,11,gold);
        for(auto [size,c]:{Tone{62,rubber},{59,metal},{55,0xc9caba},{39,rubber},{36,gold},{32,0x0a554e}})
            circle(p,size,c);
        for(int i=0;i<8;++i) rivet(p+rotate(turn+i*45.f-90)*48,5);
        centred(p,"DF",33,bright,59,Face::title);
    }
};
}

void cockpitPanel(Board& b,Box area,const Car& car,const Vehicle& carModel,Colour body,unsigned rear,bool v10) {
    b.clip(area);
    Instruments draw{b,area,area.w/1280.f,body};
    draw.mirrors(rear);draw.cowl();draw.panel(car,carModel.engine.spec,v10);
    draw.wheel(float(carModel.rack.rim));
    b.unclip();
}
} // namespace df::ui
