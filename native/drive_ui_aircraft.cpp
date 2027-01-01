#include "drive_ui_aircraft.hpp"
#include "coachwork_internal.hpp"
#include <array>
#include <numbers>

namespace df::graphics {
namespace {
using Builder=coachwork::detail::Builder;
using M=coachwork::detail::Vec;
using Paint=coachwork::detail::Colour;
constexpr Paint blue=0x18499f,navy=0x212e48,red=0xee3026,gold=0xffc423,white=0xfcfaed,
    glass=0x254960,ink=0x091a1d,black=0x101621,metal=0xb9c3b8;
constexpr double tau=2*std::numbers::pi;
constexpr Vec pivot{0,2.24f,-1.103f},mast{0,0,1.69f},tailHub{.34f,-6.82f,.63f};

struct Section {double z,w,aft,nose;Paint colour;};
constexpr Section sections[]{
    {-.76,.52,-.92,1.67,navy},{-.73,.67,-1.11,1.93,navy},{-.66,.80,-1.33,2.20,navy},
    {-.56,.89,-1.51,2.41,blue},{-.47,.93,-1.65,2.52,red},{-.41,.95,-1.73,2.57,gold},
    {-.39,.955,-1.76,2.58,white},{-.135,.988,-2.02,2.635,blue},{-.095,.99,-2.055,2.63,white},
    {-.047,.99,-2.09,2.62,ink},{.085,.986,-2.18,2.57,glass},{.230,.976,-2.24,2.475,glass},
    {.380,.961,-2.255,2.35,glass},{.500,.940,-2.213,2.204,glass},{.602,.910,-2.130,2.04,glass},
    {.642,.888,-2.055,1.96,ink},{.716,.82,-1.90,1.774,white},{.783,.70,-1.72,1.52,white},
    {.814,.51,-1.51,1.26,white}
};

std::array<M,60> ring(Section q) {
    std::array<M,20> line{{{0,q.aft,q.z},{.45*q.w,.912*q.aft,q.z},{.82*q.w,.688*q.aft,q.z},
        {.972*q.w,.396*q.aft,q.z},{q.w,-.09,q.z},{q.w,.38,q.z},{.985*q.w,.46*q.nose,q.z},
        {.914*q.w,.655*q.nose,q.z},{.762*q.w,.838*q.nose,q.z},{.456*q.w,.962*q.nose,q.z},{0,q.nose,q.z}}};
    for (int i=11;i<20;++i) {line[i]=line[20-i];line[i].x*=-1;}
    std::array<M,60> curved{};
    for (int i=0;i<20;++i) {
        auto a=line[(i+19)%20],b=line[i],c=line[(i+1)%20],d=line[(i+2)%20];
        for (int k=0;k<3;++k) {
            const auto t=k/3.;
            curved[i*3+k]=b+(c-a+(a*2-b*5+c*4-d+((b-c)*3+d-a)*t)*t)*(.5*t);
        }
    }
    return curved;
}

void fuselage(Builder& m,Builder& windows) {
    std::array<std::array<M,60>,std::size(sections)> rings;
    for (size_t i=0;i<rings.size();++i) rings[i]=ring(sections[i]);
    auto normal=[&](size_t j,int i) {
        auto across=rings[j][(i+1)%60]-rings[j][(i+59)%60];
        const auto up=rings[std::min(j+1,rings.size()-1)][i]-rings[j?j-1:0][i];
        return across.cross(up).unit();
    };
    for (size_t j=1;j<rings.size();++j) for (int i=0;i<60;++i) {
        int k=(i+1)%60,panel=std::min(i,59-i)/3;
        auto colour=sections[j].colour;
        if (j>=7 && panel<3) colour=white;
        if (j==14 && colour==glass) colour=0x123b57;
        const bool pane=sections[j].colour==glass && panel>=5;
        const double shine=pane?(j==14?.60:.24):.47;
        auto& skin=pane?windows:m;
        skin.face(colour,{rings[j-1][i],rings[j-1][k],rings[j][k],rings[j][i]},shine,
               {normal(j-1,i),normal(j-1,k),normal(j,k),normal(j,i)});
    }
    for (size_t end:{size_t(0),rings.size()-1})
        for (int i=0;i<60;++i) {
            const auto a=rings[end][i],b=rings[end][(i+1)%60],c=M{0,0,a.z};
            m.face(end?white:navy,end?std::initializer_list<M>{c,a,b}:std::initializer_list<M>{c,b,a});
        }
    for (int index:{15,21,30,39,45})
        for (int i=9;i<15;++i) m.rod(rings[i][index],rings[i+1][index],.023,ink,6);
    m.ball({0,-.49,.82},{.61,1.44,.44},blue,.47,24,13);
    m.ball({0,-1.72,.74},{.38,.43,.25},navy,.39);
    for (int s:{-1,1}) {
        m.ball({s*.52,.12,.855},{.18,.61,.16},0xa8a9a5,.28,18,8);
        m.rod({s*.52,.57,.855},{s*.52,.73,.855},.107,metal,14,.26,true);
        for (int slot=0;slot<6;++slot)
            m.rod({s*(.447+.030*slot),.737,.808},{s*(.447+.030*slot),.743,.900},.012,ink,6,.22);
        for (int slot=0;slot<7;++slot)
            m.rod({s*.586,-.10-.070*slot,.812},{s*.601,-.12-.070*slot,.985},.017,black,6,.26);
    }
    m.rod({0,0,.91},{0,0,1.71},.097,metal,12);
    m.rod({0,0,1.33},{0,0,1.51},.18,navy,12);
    constexpr std::array boom{-1.62,-2.03,-2.38,-2.47,-2.56,-2.91,-3.23,-6.82};
    constexpr std::array colours{white,white,white,navy,white,gold,red,blue};
    auto tube=[&](int station,int i) {
        const auto y=boom[station],a=i*tau/24;
        const auto r=station==0?.483:station==1?.369:.129+.04*(y+6.82);
        return M{r*std::cos(a),y,.63-.077*(y+6.82)+r*std::sin(a)};
    };
    for (int j=1;j<int(boom.size());++j) for (int i=0;i<24;++i)
        m.face(colours[j],{tube(j-1,i),tube(j-1,i+1),tube(j,i+1),tube(j,i)},.48);
    m.rod({0,-1.82,.577},{0,-6.82,.762},.058,white,10);
    m.ball({.19,-6.80,.63},{.20,.23,.17},navy,.42,14,8);
    struct Fin {double z,aft,nose;Paint paint;};
    constexpr Fin fin[]{{-.36,-6.91,-6.52,red},{-.25,-6.93,-6.47,red},{.37,-7.02,-6.03,white},
        {.56,-7.05,-5.96,blue},{.85,-7.14,-6.20,blue},{1.57,-7.38,-6.60,blue},
        {1.69,-7.42,-6.67,gold},{1.89,-7.48,-6.79,red},{1.94,-7.48,-6.87,white}};
    for (int sign:{-1,1}) {
        for (size_t i=1;i<std::size(fin);++i) {
            const double x=sign*.055;
            auto a=fin[i-1],z=fin[i];
            m.face(z.paint,{{x,a.aft,a.z},{x,a.nose,a.z},{x,z.nose,z.z},{x,z.aft,z.z}},.43,
                {{double(sign),0,0},{double(sign),0,0},{double(sign),0,0},{double(sign),0,0}});
        }
        const double x=sign*1.081;
        const Paint lamp=sign<0?red:0x35a77f;
        for (double y:{-.775,1.19}) {
            m.rod({sign*.37,y,-.647},{sign*.81,y,-.89},.058,white,10);
            m.rod({sign*.81,y,-.89},{x,y,-1.42},.058,white,10);
        }
        m.rod({x,-1.76,-1.42},{x,1.90,-1.42},.061,black,12,.45,true);
        m.rod({x,1.90,-1.42},{x,2.28,-1.20},.061,metal,12,.48,true);
        m.rod({x*.85,.90,-1.10},{x*1.20,.90,-1.10},.036,metal);
        m.box({sign*.75,-5.10,.57},{1.50,.40,.09},white);
        m.box({sign*1.49,-5.40,.64},{.075,.42,.44},red);
        m.ball({sign*1.49,-5.20,.65},{.052,.093,.053},lamp,.6);
        m.ball({sign*.132,2.607,-.25},{.084,.06,.081},0xffeabe,.85);
        m.rod({sign*.75,1.79,.63},{sign*.76,.93,.63},.024,white,8);
        m.rod({x,1.85,-1.420},{x,2.16,-1.272},.067,gold,10);
        m.rod({x*.90,-.98,-1.10},{x*.90,1.14,-1.10},.066,black,8);
        m.rod({x*.90,-.98,-1.15},{x*.90,1.14,-1.15},.026,gold,8);

        auto symbol=[&](double y,double z,double width,double height,double skin) {
            auto p=[&](double u,double v) {return M{skin*sign,y+sign*width*(u+.13*v),z+height*v};};
            auto stroke=[&](double a,double b,double lo,double hi,double slant,Paint paint) {
                const M n{double(sign),0,0};
                m.face(paint,{p(a,lo),p(b,lo),p(b+slant,hi),p(a+slant,hi)},.1,{n,n,n,n});
            };
            stroke(-1.32,-1.16,0,1,0,red);stroke(-1.11,-.95,0,1,0,gold);
            stroke(-.88,0,.76,1,0,white);stroke(-.57,-.31,0,.76,0,white);
            stroke(.27,.54,0,1,-.24,white);stroke(.54,.79,0,1,.26,white);
        };
        symbol(.74,-.35,.36,.186,.968);
        symbol(-6.96,1.04,.22,.28,.059);

        const double chair=sign*.41;
        m.box({chair,.721,-.127},{.52,.145,.783},ink);
        m.ball({chair,.969,-.11},{.229,.151,.31},blue,.16,14,9);
        m.ball({chair,1.02,.283},{.136,.144,.16},sign<0?0xe5b74e:white,.32,17,11);
        m.ball({chair,1.149,.227},{.108,.068,.085},0xd99061,.13,13,8);
        m.ball({chair,1.166,.282},{.117,.040,.049},glass,.58,13,8);
        for (int arm:{-1,1}) {
            const auto elbow=M{chair+arm*.25,1.12,-.12},wrist=M{chair+arm*.19,1.42,-.18};
            m.rod({chair+arm*.19,1.02,.04},elbow,.069,blue,9);
            m.rod(elbow,wrist,.053,blue,9);
            m.ball(wrist,{.055,.078,.046},0xd99061,.15,10,6);
            m.rod({chair+arm*.16,1.05,.26},{chair+arm*.17,1.05,.31},.059,navy,8);
        }
    }
    m.box({0,1.82,-.01},{1.33,.37,.11},0x303d50);
    m.box({0,.94,-.49},{1.37,1.48,.18},black);
    m.rod({0,-7.20,1.55},{0,-7.22,1.97},.035,navy,10);
    m.ball({0,-7.22,1.97},{.067,.067,.067},red,.7,10,5);
    m.rod({0,2.24,-.49},{0,2.24,-.71},.173,navy,16);
}

void blade(Builder& m,double angle,bool main) {
    struct Rib {double r,w,up;Paint paint;};
    constexpr Rib blades[]{{.602,.137,0,ink},{.856,.32,.015,white},{.904,.32,.017,red},{4.83,.30,.176,black},
        {4.96,.30,.181,gold},{5.09,.30,.186,black},{5.43,.23,.20,gold}};
    constexpr Rib tails[]{{.137,.092,0,ink},{.223,.174,0,metal},{.583,.163,0,black},{.71,.16,0,red},
        {.835,.16,0,white},{.96,.141,0,red}};
    auto row=main?std::span<const Rib>(blades):std::span<const Rib>(tails);
    auto p=[&](Rib q,int side) {
        const double c=std::cos(angle),s=std::sin(angle);
        const double y=side*.5*q.w-.42*std::max(0.,q.r-5.09);
        return main?M{q.r*c-y*s,q.r*s+y*c,q.up}:M{0.,q.r*c-y*s,q.r*s+y*c};
    };
    for (size_t i=1;i<row.size();++i) {
        const auto a=p(row[i-1],-1),b=p(row[i],-1),c=p(row[i],1),d=p(row[i-1],1);
        m.face(row[i].paint,{a,b,c,d},.45);m.face(row[i].paint,{d,c,b,a},.37);
    }
}
}

void BroadcastAircraft::follow(Frame race,int focus,const Terrain& terrain,double now) {
    const auto& car=race.cars.at(focus);
    const Vec point{float(car.x),float(car.y),float(car.z)};
    const double dt=source_==race.simulation?now-time_:-1;
    if (dt<0 || !source_) bearing_=car.heading+.38;
    const auto angle=bearing_+.096*now,radius=99+29*std::cos(.16*now);
    const Vec outward{float(std::cos(angle)),float(std::sin(angle)),0};
    const Vec tangent{-outward.y,outward.x,0};
    const auto drift=tangent*float(.096*radius)-outward*float(4.64*std::sin(.16*now));
    constexpr double lag=.68;
    const auto change=point-last_;
    const bool cut=dt<0 || dt>1 || !source_ || std::sqrt(change.dot(change))>20+110*dt;
    if (cut) centre_=point-Vec{float(std::cos(car.heading)),float(std::sin(car.heading)),0}*float(lag*car.speed);
    else if (dt>0) {
        const auto step=change*float(lag/dt);
        centre_=point-step+(centre_-last_+step)*float(std::exp(-dt/lag));
    }
    source_=race.simulation;time_=now;last_=point;
    const auto velocity=(point-centre_)*float(1/lag)+drift;
    const double yaw=std::atan2(-velocity.x,velocity.y),speed=std::hypot(velocity.x,velocity.y);
    if (cut) {yaw_=yaw;bank_=0;speed_=speed;}
    else if (dt>0) {
        const auto turn=std::remainder(yaw-yaw_,tau);
        yaw_+=std::clamp(turn*(1-std::exp(-2*dt)),-.65*dt,.65*dt);
        const auto blend=1-std::exp(-3*dt);
        speed_=std::lerp(speed_,speed,blend);
        bank_=std::lerp(bank_,-.38*std::tanh(turn*speed_/8),blend);
    }
    body_=Matrix::rotate(float(yaw_),float(bank_),float(-.14*std::tanh(speed_/55)));
    auto pos=centre_+outward*float(radius)+Vec{0,0,float(56-15*std::cos(.33*std::max(0.,now)))};
    auto mount=pos+transform(body_,pivot),target=point+Vec{0,0,.54f};
    float floor=38;
    for (int i=1;i<=40;++i) {
        const float t=i/40.f;
        auto ray=target+(mount-target)*t;
        const auto rise=(terrain.sample(ray.x,ray.y)-target.z)/t;
        floor=std::max(floor,rise+(i==40?33.f:2.f));
    }
    auto raise=std::max(0.f,target.z+floor-mount.z);
    pos.z+=raise;mount.z+=raise;
    body_.move(pos);
    const auto axis=target-mount;
    lens_=Matrix::rotate(std::atan2(-axis.x,axis.y),0,std::atan2(axis.z,std::hypot(axis.x,axis.y)));
    lens_.move(mount);
}

Camera BroadcastAircraft::camera(Frame race,const View& view,float aspect,bool alongside) const {
    const auto& car=race.cars.at(view.focus);
    Camera cam;
    auto lens=lens_;
    float span=32+std::min(14.f,float(std::abs(car.speed)*.18))+std::min(12.f,float(race.cars.size()-1)*2);
    float distance=(last_+Vec{0,0,.54f}-lens.axis(3)).dot(lens.axis(1));
    if (alongside) {
        const auto heading=std::atan2(-body_.axis(1).x,body_.axis(1).y);
        auto target=body_.axis(3)-body_.axis(1)*.65f;
        lens=Matrix::rotate(heading+float(std::numbers::pi*.5+.50+.35*std::sin(.28*time_)),0,
                           float(-.20-.14*std::sin(.41*time_)));
        lens.move(target-lens.axis(1)*21);
        span=16.5f;distance=21;
    }
    cam.eye=lens.axis(3);cam.forward=lens.axis(1);
    const Vec heading{float(std::cos(car.heading)),float(std::sin(car.heading)),0};
    const auto lead=alongside?0.f:float(std::tanh(car.speed/30));
    const auto across=lens.axis(0)*-1;
    const auto horizontal=-.22f*across.dot(heading)*lead;
    const auto focal=2*view.zoom*distance/span;
    cam.project(across,lens.axis(2),focal,aspect,-.24f*lens.axis(2).dot(heading)*lead,1);
    for (int i=0;i<4;++i) {
        cam.matrix.m[0][i]+=horizontal*cam.matrix.m[3][i];
        cam.planes[0][i]=cam.matrix.m[3][i]+cam.matrix.m[0][i];
        cam.planes[1][i]=cam.matrix.m[3][i]-cam.matrix.m[0][i];
    }
    const auto skyOffset=across*(horizontal/focal);
    cam.rays[6]-=skyOffset.x;cam.rays[7]-=skyOffset.y;cam.rays[8]-=skyOffset.z;
    return cam;
}

void BroadcastAircraft::upload() {
    using coachwork::Part;
    Builder shell(Part::chassis),panes(Part::chassis),main(Part::chassis),tail(Part::chassis),lens(Part::chassis);
    fuselage(shell,panes);
    main.rod({0,0,-.26},{0,0,.10},.166,navy,12);
    main.ball({0,0,.10},{.21,.21,.064},white,.44,12,6);
    tail.rod({-.041,0,0},{.12,0,0},.083,metal,12);
    for (int i=0;i<3;++i) {
        const double a=tau*i/3;
        main.rod({.10*std::cos(a),.10*std::sin(a),0},{.64*std::cos(a),.64*std::sin(a),.02},.065,metal,10);
        main.rod({.28*std::cos(a),.28*std::sin(a),-.18},{.47*std::cos(a),.47*std::sin(a),.04},.027,navy,8);
        blade(main,a,true);
    }
    for (int i=0;i<2;++i) blade(tail,tau*i/2,false);
    lens.ball({0,0,0},{.273,.285,.267},navy,.58,24,14);
    lens.rod({0,.19,0},{0,.325,0},.177,ink,20,.59,true);
    lens.ball({0,.328,0},{.143,.018,.143},0x273f65,.9,16,10);
    for (int i:{-1,1}) {
        lens.rod({i*.09,0,.33},{i*.27,0,.24},.037,navy,10);
        lens.rod({i*.27,0,.24},{i*.32,0,0},.039,navy,10);
    }
    cabin_.upload(shell.finish().vertices);windows_.upload(panes.finish().vertices);mainRotor_.upload(main.finish().vertices);
    tailRotor_.upload(tail.finish().vertices);gimbal_.upload(lens.finish().vertices);
}

void BroadcastAircraft::draw(const Program& scene,const Camera& camera) {
    if (!camera.sphere(location(),8.4f)) return;
    if (!cabin_.vao) upload();
    auto main=Matrix::rotate(float(std::remainder(tau*time_*390/60,tau)),0);
    auto tail=Matrix::rotate(0,0,float(std::remainder(tau*time_*2010/60,tau)));
    main.move(mast);tail.move(tailHub);
    scene.set("articulated",0);scene.set("carFinish",0);
    scene.set("model",body_);cabin_.draw();
    scene.set("model",body_*main);mainRotor_.draw();
    scene.set("model",body_*tail);tailRotor_.draw();
    scene.set("model",lens_);gimbal_.draw();
    glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);
    scene.set("surface",6);scene.set("model",body_);windows_.draw();
    glDepthMask(GL_TRUE);glDisable(GL_BLEND);
    scene.set("surface",2);
}
}
