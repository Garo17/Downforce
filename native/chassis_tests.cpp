#include "chassis.hpp"
#include <iostream>

namespace {
using namespace df;
void require(bool ok, const char* name)
{
    if (!ok) throw std::runtime_error(name);
}
void near(double value, double expected, const char* name)
{
    if (!(std::abs(value-expected)<=1e-10*std::max(1.,std::abs(expected)))) {
        std::cerr << name << " got " << value << " expected " << expected << '\n';
        throw std::runtime_error("Legacy comparison failed.");
    }
}
template<class F> void rejected(F f) {
    try { f(); } catch(const std::invalid_argument&) { return; }
    throw std::runtime_error("Illegal part passed inspection.");
}

// Reference outputs measured with identical setups in the original simulation.
void aero()
{
    const Wings wing{3,2,3,112};
    const auto load=wing.forces(61);
    near(load.front,816.000416,"wing front N");
    near(load.rear,1893.304336,"wing rear N");
    near(load.drag,666.4814094387756,"wing drag N");
    near(wing.cornerSpeed(52,600,78),59.31854660753059,"balanced corner");
    rejected([]{ Wings{1,1,1}.validate(); });
    rejected([]{ Floor{1983,true}.validate(); });
    rejected([]{ Floor{1969,false,2}.validate(); });
    const double expected[]={828.7964131078124,1753.59269142,2333.0466755268744,
                             2863.3982436,2068.4545973437503,3015.53217390375};
    for (int y=1977; y<=1982; ++y) {
        const Floor floor{y,true};
        const auto pass=floor.sample(51,.008,-.011,.12,.04);
        near(pass.load,expected[y-1977],"active floor");
        near(pass.gap,y==1981 ? 12.2694 : 10.2694,"platform");
        const auto scrape=floor.sample(51,0,0,1,0,10.);
        require(scrape.bottomed && !scrape.load && scrape.drag>pass.drag,"Floor stall must cost drag.");
        require(floor.sample(-45).load==0 && floor.sample(-45).drag==0,"Negative speed must stall the tunnel.");
    }
    require(Floor{1981,true,0}.height()==60,"1981 scrutineering");
    require(Floor{1983,false}.sample(80).load==0,"flat bottom");
}

void flex()
{
    Flex f{Shell::fromBuild(7,95,815)};
    near(f.shell.nominal,4947,"nominal stiffness");
    const auto forecast=f.shell.bench(5100,5000);
    require(forecast.projected<815 && f.remaining()==815,"Test rig consumed the fitted part.");
    for (int i=0; i<120; ++i) {
        const double previous=f.torque;
        for (int j=0;j<2;++j) f.integrate(1./240,i<87 ? 1370 : -400);
        f.observe(1./120,-.8,1.15,2400,previous);
    }
    near(f.angle,-.001515951165109611,"torsion");
    near(f.side,1.7830618892466268,"lateral movement");
    near(f.fatigue,.012810253022323815,"load cycles");
    near(f.peak,.3433428854868134,"peak");
    near(f.maxima[0],.5256023171412618,"front mount");
    const double initial=f.stiffness();
    f.strike(1,.94);
    require(f.stiffness()<initial && f.shock>0 && f.maxima[1]>.8,"Shell impact had no effect.");
}

void rack()
{
    rejected([]{ Steering({1988,1,1}); });
    Steering s({1992,0,2,.4,.1,-.19});
    SteeringInput in;
    in.pressure=106; in.hydraulicTemperature=109; in.mass=578;
    in.speed=34; in.longG=-.72; in.latG=1.02; in.caster=3.5;
    in.frontLift=Wings{3,2,3,112}.forces(34).front;
    in.failures=true;
    for (int t=0;t<240;++t) {
        in.command=t<90 ? .8 : t<160 ? -.56 : .47;
        s.advance(in);
    }
    near(s.left,.03648677398498224,"left linkage");
    near(s.right,.040864752591352915,"right linkage");
    near(s.effort,6.064903311668618,"effort");
    near(s.servo,.10050923267438334,"servo wear");
    near(s.draw(2),.5061955013751671,"oil flow");
    near(s.draw(2),0,"oil sample reset");
    in.pressure=0; s.advance(in);
    require(s.fault()=="Lost assistance","Broken boost not diagnosed.");
    s.strike(true,1.1);
    require(s.failed(),"Heavy strike left rack working.");
    s.service(true,true); s.select(0);
    require(!s.failed() && s.fault().empty() && s.bent==0 && s.wear==0 && s.servo==0,"Rack repair");
    Steering vintage({1989});
    in={}; in.command=1; in.slew=2;
    for (int i=0;i<25;++i) vintage.advance(in);
    near(vintage.rim,270,"DF-89 540 degree wheel");
    require(vintage.right>vintage.left,"Ackermann split reversed.");
}
}

int main()
{
    try {
        aero(); flex(); rack();
        std::cout << "Wings, 1977-82 floors, torsion, steering, service and reference checks passed.\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
