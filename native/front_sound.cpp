#include "gl.hpp"
#include "broadcast.hpp"
#include "demo.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace df::ui {
namespace {
using T=SoundLabTab;
constexpr Colour signal=0x83edbf,rack=0x264749,mark=0x5a7672,lit=0xff693c;
constexpr std::string_view engines[]{"I4","I6","V6","V8","V10","V12","F12","H16"};
constexpr std::string_view tabs[]{"ENGINE","CHASSIS","DRIVETRAIN","AIRFLOW","CRASH","WEATHER","PITS",
    "CROWD","RADIO","ACOUSTICS","IGNITION","FAILURES","TYRES"};
constexpr std::string_view position[]{"COCKPIT","CHASE","TRACKSIDE","STAND"};
struct Scope {
    std::shared_ptr<AudioRenderer> analyser=std::make_shared<AudioRenderer>();
    AudioBlock block{};
    AudioFrame frame{};
    double phase=0,trim=0;
    bool tune=false;
};
void syncMixer(Front& app) {
    if (!app.output) return;
    auto device=app.mixer;
    device.muted=false;
    app.output->setPreferences(device);
}
std::string percent(double value) {return fixed(value*100,0)+"%";}
void instrument(Board& b,Box box) {
    b.rect(box,dark);b.border(box.inset(4),mark,2);
    for (float x:{box.x+20,box.right()-20}) for (float y:{box.y+20,box.bottom()-20}) {
        b.ellipse({x,y},5,5,line);
        b.rule({x-4,y+4},{x+4,y-4},dark,1.5f);
    }
}
void scope(Board& b,Box box,const Scope& view) {
    b.border(box,mark,2);
    box=box.inset(5);b.rect(box,0x062421);
    b.lattice(box,21,signal,.14f);
    b.rule({box.x,box.cy()},{box.right(),box.cy()},mark);
    Point previous{};
    for (int i=0;i<audioBlockFrames;++i) {
        float amp=float(view.block[2*i]+view.block[2*i+1])/65536.f;
        Point point{box.x+box.w*i/(audioBlockFrames-1),box.cy()-.46f*box.h*amp};
        if (i) b.rule(previous,point,signal,1.6f);
        previous=point;
    }
}
void boostTrace(Board& b,Box box,const SoundLab& lab) {
    b.rect(box,0x062421);b.border(box,mark,2);
    b.label(box.x+12,box.y+8,"THROTTLE  %",10,gold,Face::mono,126,Align::left,1);
    b.label(box.right()-12,box.y+8,"BOOST  BAR",10,signal,Face::mono,126,Align::right,1);
    const Box plot{box.x+36,box.y+27,box.w-71,box.h-50};
    const double target=std::max(.4,lab.targetBoostBar());
    const double headroom=1.12;
    for (int i=0;i<3;++i) {
        const float y=plot.bottom()-plot.h*float(i*.5/headroom);
        b.rule({plot.x,y},{plot.right(),y},mark);
        b.label(plot.x-5,y-5,std::to_string(i*50),9,gold,Face::mono,28,Align::right);
        b.label(plot.right()+5,y-5,fixed(target*i*.5,1),9,signal,Face::mono,28);
    }
    for (int i=0;i<=4;++i) {
        const float x=plot.x+plot.w*i/4;
        b.rule({x,plot.y},{x,plot.bottom()},mark);
        b.label(x,plot.bottom()+8,i==4?"NOW":std::to_string(i-4)+" s",9,card,Face::mono,39,Align::centre);
    }
    const auto& history=lab.boostHistory();
    if (history.empty()) return;
    const double now=history.back().seconds;
    std::array<Point,2> previous{};
    for (const auto& reading:history) {
        const auto x=plot.right()-plot.w*float((now-reading.seconds)/SoundLab::boostWindow);
        const auto y=[&](double value){return plot.bottom()-plot.h*float(std::clamp(value/headroom,0.,1.));};
        const std::array points{Point{x,y(reading.throttle)},Point{x,y(reading.boost/target)}};
        if (&reading!=&history.front()) {
            b.rule(previous[0],points[0],gold,1.45f);
            b.rule(previous[1],points[1],signal,1.75f);
        }
        previous=points;
    }
    b.ellipse(previous[0],2.7f,2.7f,gold);
    b.ellipse(previous[1],2.7f,2.7f,signal);
}
void meter(Board& b,const SoundLab& lab,const Scope& a) {
    auto& spec=lab.geometry();
    bool turbo=lab.turboView();
    Point centre{231,277};
    auto ray=[](double v) {
        double angle=std::numbers::pi*(.75+1.5*v);
        return Point{float(std::cos(angle)),float(std::sin(angle))};
    };
    auto polar=[&](double fraction,float radius){return centre+ray(fraction)*radius;};
    const int major=turbo?7:9;
    for (auto [radius,colour]:{std::pair{143.f,rack},{140.f,dim},{137.f,paper},{133.f,line},{130.f,dark}})
        b.ellipse(centre,radius,radius,colour,1,144);
    for (int j=0;j<=major*20;++j) {
        auto t=double(j)/(major*20);
        bool high=turbo ? t>2.4/3.5:t*18000>=spec.redlineRpm;
        bool tick=(j%20==0);
        b.rule(polar(t,128),polar(t,tick?106.f:(j%5?121.f:115.f)),high?lit:tick?card:line,
               tick?2.8f:high?3.7f:1.1f);
        if (tick) {
            auto point=polar(t,91);
            b.label(point.x,point.y-8,turbo?fixed(j/40.,j%40?1:0):std::to_string(j/10),15,card,
                    Face::mono,37,Align::centre);
        }
    }
    b.title(231,204,turbo?"BOOST":spec.code,23,card,111,Align::centre);
    b.label(231,240,turbo?"BAR":"RPM × 1000",10,line,Face::mono,137,Align::centre,1);
    double amount=turbo?lab.boostBar()/3.5:lab.rpm()/18000.;
    Point side=ray(amount+1./3);
    auto base=polar(amount,-26);
    b.triangle(base-side*5,base+side*5,polar(amount,121),lit);
    b.ellipse(centre,12,12,line);b.ellipse(centre,9,9,ink);
    b.rect({181,350,100,39},ink);b.border({181,350,100,39},dim);
    b.label(231,359,turbo?fixed(lab.boostBar(),2):fixed(lab.rpm(),0),20,gold,Face::mono,91,Align::centre);
    auto gear=a.frame.motors[0].gear;
    b.label(454,332,turbo?"SHAFT RPM":"GEAR",11,line,Face::mono,105,Align::centre,1);
    b.label(605,332,turbo?"ENGINE RPM":"FIRING RATE",11,line,Face::mono,143,Align::centre,1);
    b.label(454,363,turbo?fixed(lab.turbineRpm(),0):gear?std::to_string(gear):"N",23,card,Face::mono,136,Align::centre);
    b.label(605,363,turbo?fixed(lab.rpm(),0):fixed(lab.rpm()*spec.cylinders/120.,0)+" Hz",23,card,Face::mono,162,Align::centre);
    b.rule({88,430},{692,430},dim);
    if (turbo) {
        b.label(89,455,"WASTEGATE   "+percent(lab.wastegate()),12,card);
        b.meter({89,488,276,14},lab.wastegate(),gold,rack);
        b.label(402,455,"FLUTTER   "+percent(lab.flutter()),12,card);
        b.meter({402,488,283,14},lab.flutter(),signal,rack);
    } else {
        b.label(89,455,"FIRING ORDER",11,card,Face::mono,132,Align::left,1);
        b.label(89,488,"720°  /  SLOW",10,line);
        auto n=spec.cylinders;
        auto banks=spec.bankCount;
        int pulse=0;
        for (int j=1;j<n;++j) if (a.phase*720>=spec.firingAngles[j]) pulse=j;
        for (int k=0;k<banks;++k) {
            float y=479.f+std::min(32.f,65.f/banks)*(k-.5f*(banks-1));
            b.label(224,y-6,std::string(1,char('A'+k)),11,line);
            b.rule({247,y},{687,y},dim);
        }
        for (int j=0;j<n;++j) {
            int fire=spec.firingOrder[j];
            float x=258+413.f*float(spec.firingAngles[j]/720.);
            float y=479.f+std::min(32.f,65.f/banks)*(spec.banks.at(fire-1)-.5f*(banks-1));
            float r=banks>2?9.f:13.f;
            b.ellipse({x,y},r,r,j==pulse?gold:signal);
            if (j!=pulse) b.ellipse({x,y},r-1,r-1,dark);
            b.label(x,y-5,std::to_string(fire),10,j==pulse?ink:paper,Face::mono,17,Align::centre);
        }
    }
}

void bench(Board& b,const SoundLab& lab,const Scope& a) {
    const auto& frame=a.frame;
    const auto& data=frame.ambience;
    const auto tab=lab.tab();
    bool on=lab.running();
    b.label(90,150,upper(lab.title())+" TEST",12,card,Face::mono,174,Align::left,1);
    b.label(421,150,on?lab.presetName():"STANDBY",13,gold,Face::mono,148,Align::right);
    Box stage{89,183,334,201};
    b.rect(stage,0x123334);b.lattice(stage,20,signal,.11f);
    Plate car{7,teal};
    car.yaw=0;car.phase=float(lab.seconds()*data.speed);
    if (tab==T::airflow) {
        car.front=car.rear=data.aero>.01;
        for (int k=-7;k<=7;++k) {
            if (k==0) continue;
            Point last;
            for (int j=0;j<=48;++j) {
                float x=j/48.f,off=std::sin(3.14159f*x);
                float y=k*6+(k>0?1:-1)*(2+40*off*off+float(data.aero)*3*std::sin(13*x));
                y+=float(data.crosswind)*23*(x-.5f);
                Point p{stage.x+stage.w*x,stage.cy()+y};
                if (j) b.rule(last,p,j%12==int(std::fmod(11.*lab.seconds(),12.))?signal:mark,.85f);
                last=p;
            }
        }
    }
    if (tab==T::pits) {
        b.border(stage.inset(17),gold);
        if (on && lab.preset()==2) car.missing=15;
        for (int dx:{-1,1}) for (int dy:{-1,1}) {
            Point p{stage.cx()+dx*79,stage.cy()+dy*(79-float(data.wheelGun)*21)};
            b.ellipse(p,13,10,teal);b.ellipse(p,7,7,paper);
        }
    }
    if (tab==T::acoustics || tab==T::crash) {
        auto& room=data.room;
        if (room.left.gain>0 || tab==T::crash) b.rect({89,190,334,8},line);
        if (room.right.gain>0) b.rect({89,369,334,8},line);
        if (room.roof.gain>0) b.rect({89,202,334,164},dark,.45f);
    }
    if (tab==T::tyres && data.rim>.6) car.missing=data.tyrePan>0?2:1;
    if (tab==T::crowd || tab==T::radio) {
        for (int i=0;i<35;++i) {
            Point person{96.f+i*9.4f,207.f-7*float(data.cheers)*std::sin(i*63.f+float(lab.seconds())*17)};
            b.ellipse(person,3,5,liveries[(i*13)%6]);b.ellipse({person.x,person.y-3},2,2,paper);
        }
    }
    carPlan(b,{stage.cx()+float(data.crowdPan)*18,stage.cy()},54,car);
    if (tab==T::weather) {
        for (int i=0;i<int(140*data.rain);++i) {
            float x=stage.x+6+std::fmod(i*79.2f,stage.w-12);
            float y=stage.y+std::fmod(float(lab.seconds()*234)+i*37.f,stage.h-12);
            b.rule({x,y},{x-5,y+11},0x98b6ba,1.2f);
        }
    }
    scope(b,{451,215,249,148},a);
    auto metric=[&](int i,std::string label,std::string value) {
        float x=185.f+i*205;
        if (i) b.rect({x-102,401,1,63},dim);
        b.label(x,403,label,11,line,Face::mono,190,Align::centre,1);
        b.label(x,432,value,19,i==1?signal:card,Face::mono,186,Align::centre);
    };
    metric(0,"ROAD SPEED",fixed(data.speed*3.6,0)+" km/h");
    switch (tab) {
    case T::airflow: metric(1,"AERO LOAD",percent(data.aero));metric(2,"CROSSWIND",percent(data.crosswind));break;
    case T::weather: metric(1,"RAIN",percent(data.rain));metric(2,"SPRAY",percent(data.spray));break;
    case T::pits: metric(1,"WHEEL GUN",percent(data.wheelGun));metric(2,"SERVICE",percent(data.service));break;
    case T::chassis: metric(1,"TYRE SLIP",percent(frame.skid));metric(2,"BRAKES",percent(data.brake));break;
    case T::drivetrain: metric(1,"CLUTCH",percent(data.clutch));metric(2,"GEAR",std::to_string(frame.motors[0].gear));break;
    case T::crash: metric(1,"IMPACT",fixed(frame.impact)+" m/s");metric(2,"SCRAPE",percent(data.scrape));break;
    case T::crowd: metric(1,"SPECTATORS",percent(data.crowd));metric(2,"CHEERS",percent(data.cheers));break;
    case T::tyres: metric(1,"AIR LOSS",percent(data.airLoss));metric(2,"RIM",percent(data.rim));break;
    case T::acoustics: metric(1,"LEFT RETURN",percent(data.room.left.gain));metric(2,"RIGHT RETURN",percent(data.room.right.gain));break;
    case T::failures: metric(1,"INTERNALS",percent(data.internals));metric(2,"LEAKS",percent(data.leaks));break;
    case T::ignition: metric(1,"STARTER",percent(data.starter));metric(2,"RPM",fixed(lab.rpm(),0));break;
    default: metric(1,"CARRIER",frame.radio?"OPEN":"CLOSED");metric(2,"CHANNEL",frame.radio?digits(frame.radio->call.number):"–");break;
    }
    b.label(92,494,frame.radio?frame.radio->call.text:on?std::string(lab.presetName()):"SELECT A TEST",12,card,Face::mono,594,Align::left,1);
}
} // namespace

void Front::attach(Audio& audio) {
    output=&audio;
    if (!audio.loadRadio(root/"data"/"radio_clips.npz")) notify("Radio clips unavailable. Text calls are still enabled.");
    syncMixer(*this);
}
void Front::audioLevel(AudioLayer layer,float value) {
    mixer.set(layer,value);audioChanged=true;syncMixer(*this);
}
void Front::channel() {
    if (recording && !recording->weekend().teamRadio()) return;
    auto& radio=raceAudio.radio();radio.cycleChannel();
    mixer.channel=radio.channel();audioChanged=true;
}
void Front::toggleMute() {
    muted=!muted;mixer.muted=muted;audioChanged=true;
    if (muted) silence();
}
void Front::silence() {
    if (output) {AudioFrame pause;pause.flush=true;output->update(std::move(pause));}
}
void Front::updateSound(double dt) {
    if (busy() || !error.empty() || confirmAction) {silence();return;}
    if (page=="sound") {
        auto& a=state<Scope>("oscilloscope");
        a.frame=soundLab.sample(dt,held['W']||held[VK_UP],output?output->radioBank():nullptr);
        a.phase=std::fmod(a.phase+dt*soundLab.rpm()/14400.,1.);
        if (muted || a.frame.paused) a.block.fill(0);
        else if (output) a.block=output->lastBlock();
        else a.block=a.analyser->render(a.frame,mixer);
        if (output) {
            auto deviceFrame=a.frame;
            deviceFrame.paused|=muted;output->update(std::move(deviceFrame));
        }
    } else if (spectating()) {
        demoSound(*this,dt);
    } else if (finalRadio) {
        auto& radio=raceAudio.radio();
        AudioFrame frame;
        frame.trackGain=0;
        if (!muted) frame.radio=radio.transmission();
        frame.paused=!frame.radio;
        if (frame.paused) {
            radio.clear();
            finalRadio=false;
        } else radio.update(dt,output?output->radioBank():nullptr);
        if (output) output->update(std::move(frame));
    } else if (page=="live" && recording) {
        auto& w=recording->weekend();
        size_t focus=size_t(recording->view.focus);
        auto& c=w.race().cars.at(focus);
        const auto& view=recording->view;
        const auto& position=tv(*this).listening;
        const bool rail=(view.camera&7)==4 && !view.overview && position;
        const auto mic=rail ? Microphone::trackside
            : (view.camera&7)==5 && !view.overview ? Microphone::cockpit : Microphone::chase;
        RaceListener ear{c.x,c.y,c.z+.55,c.heading,mic,focus};
        if (rail) ear={(*position)[0],(*position)[1],(*position)[2],(*position)[3],mic,focus};
        auto frame=raceAudio.sample(w.race(),ear,paused,&w,output?output->radioBank():nullptr,dt);
        if (!w.teamRadio()) frame.radio.reset();
        frame.paused|=muted;
        if (output) output->update(std::move(frame));
    }
}
void Front::drag(int width,int height,int x,int y) {
    hover(width,height,x,y);
    if (busy() || !dragging || !error.empty() || confirmAction) return;
    try {auto move=dragging;move(b.cursor.x);}
    catch (const std::exception& e) {dragging={};error=e.what();}
}
void Front::slider(std::string id,Box box,double fraction,Action reset,std::function<void(float)> set,Colour colour) {
    float proportion=float(std::clamp(fraction,0.,1.));
    float y=box.cy(),x=box.x+box.w*proportion;
    bool hot=b.link(id,{box.x-6,box.y,box.w+12,box.h},0,reset?"Drag to adjust. Ctrl click to reset.":"Drag to adjust.");
    for (int k=0;k<=30;++k) b.rect({box.x+k*box.w/30,y-(k%5?8.f:13.f),1,12},line);
    b.meter({box.x,y-2,box.w,5},fraction,colour,line);
    b.rect({x-7,y-15,15,30},hot?red:colour);b.rect({x,y-10,1.5f,20},paper);
    actions[id]=[this,box,reset=std::move(reset),set=std::move(set),x] {
        if (held[VK_CONTROL] && reset) {reset();return;}
        dragging=[box,set](float px){set(std::clamp((px-box.x)/box.w,0.f,1.f));};
        dragging(box.contains(b.cursor)?b.cursor.x:(b.cursor.x<0?x:b.cursor.x));
    };
}

void Front::audioDesk() {
    auto& lab=soundLab;
    auto& a=state<Scope>("oscilloscope");
    auto tab=lab.tab();
    bool engine=tab==T::engine;
    bool turbo=lab.turboView();
    auto setTab=[this,&a](T rig) {
        soundLab.selectTab(rig);a.tune=false;a.trim=0;a.block.fill(0);a.frame={};a.phase=0;
    };
    b.border({22,20,1236,728});
    b.rect({22,78,1236,1},ink);b.rect({22,698,1236,1},ink);b.rect({752,78,1,620},ink);
    for (int i=0;i<15;i+=2) b.rect({44.f+(i%5)*6.f,40.f+(i/5)*6.f,6,6},red);
    b.label(89,41,"SOUND LAB",14,red,Face::mono,144,Align::left,2);
    button({"next-tab","TAB",VK_TAB,Style::plain},{243,32,51,35},[setTab,tab]{setTab(T((int(tab)+1)%int(T::count)));});
    float x=305;
    for (int i=0;i<int(T::count);++i) {
        constexpr float widths[]{63,72,97,72,55,72,49,53,55,88,80,81,55};
        select("rig"+std::to_string(i),{x,30,widths[i],38},std::string(tabs[i]),0,i==int(tab),[setTab,i]{setTab(T(i));});
        x+=widths[i]+4;
    }
    instrument(b,{54,111,673,435});
    float sx=engine?419.f:465.f,sy=engine?149.f:176.f;
    b.ellipse({sx,sy},5,5,muted?gold:signal);
    b.label(sx+17,sy-6,muted?"MUTED":lab.running()?lab.looping()?"LOOP   "+fixed(lab.seconds())+" s":"RUN   "+fixed(lab.seconds())+" s":"MONITOR",
            12,muted?gold:signal,Face::mono,217,Align::left,1);
    if (engine) {
        auto& spec=lab.geometry();
        meter(b,lab,a);
        if (turbo) boostTrace(b,{405,177,291,129},lab);
        else scope(b,{405,177,291,129},a);
        b.title(785,109,turbo?"TURBO":spec.code,52,ink,201);
        auto info=turbo?std::string(spec.code):std::string(spec.crank);
        b.label(1220,113,fixed(spec.litres)+" L   /   "+info,14,dim,Face::mono,216,Align::right);
        b.label(1220,140,turbo?std::array{"NO BOOST","0.80 BAR   0.18 s","1.60 BAR   0.42 s","2.40 BAR   0.86 s"}[int(lab.turbo())]:
                fixed(spec.redlineRpm,0)+" RPM LIMIT",15,turbo?red:ink,Face::mono,225,Align::right);
    } else {
        bench(b,lab,a);
        b.title(784,107,upper(lab.title())+" TEST",48,ink,437);
    }
    auto hotkey=[&](std::string id,int key,Action call){b.link(id,{},key);actions[id]=std::move(call);};
    if (turbo) {
        const int keys[]{'0','Z','X','C'};
        for (int i=0;i<4;++i) select("boost"+std::to_string(i),Box{785,181,435,41}.column(i,4),
            std::array{"0  OFF","Z  SMALL","X  RACE","C  LARGE"}[i],keys[i],i==int(lab.turbo()),[this,i]{soundLab.setTurbo(SoundLabTurbo(i));});
        select("isolate",{1040,231,180,37},"I    TURBO ONLY",'I',lab.turboOnly(),[this]{soundLab.isolateTurbo();});
    } else {
        b.label(785,186,"LISTEN FROM",12,red,Face::mono,180,Align::left,2);
        if (engine) b.label(1220,186,lab.fitted()?"TEAM   /   "+std::string(lab.fitted()->code)+(lab.fittedTurbo()==SoundLabTurbo::off?"":" TURBO"):
            "TEAM   /   V12 STOCK",12,red,Face::mono,230,Align::right,1);
    }
    int count=tab==T::acoustics || tab==T::crowd?4:2;
    for (int i=0;i<count;++i) {
        int mic=i<=1?1-i:i;
        auto row=turbo?Box{785,231,246,37}:Box{785,217,435,43};
        select("mic"+std::to_string(mic),row.column(i,count),std::string(position[mic]),0,Microphone(mic)==lab.microphone(),
            [this,mic]{for(int k=0;k<4 && Microphone(mic)!=soundLab.microphone();++k) soundLab.cycleMicrophone();});
    }
    hotkey("next-mic",'V',[this]{soundLab.cycleMicrophone();});
    for (int i=0;i<8;++i) {
        Box r=engine?Box{54,560,673,38}.column(i,8,7):Box{54,563,673,114}.row(i/4,2).column(i%4,4);
        auto name=engine?engines[i]:lab.presets()[i];
        bool selected=engine?int(lab.geometry().family)==i:lab.running() && lab.preset()==i;
        select("chapter"+std::to_string(i),r,std::to_string(i+1)+"  "+std::string(name),'1'+i,selected,[this,i]{soundLab.choose(i);});
    }
    auto step=[this,&a,engine](int delta) {
        if (!engine) soundLab.stepPreset(delta);
        else {a.trim=std::clamp(a.trim+.05*delta,0.,1.);soundLab.setThrottle(a.trim);}
    };
    hotkey("step-back",VK_LEFT,[step]{step(-1);});hotkey("step-next",VK_RIGHT,[step]{step(1);});
    if (engine) {
        slider("throttle",{63,609,655,39},lab.throttle(),[this,&a]{a.trim=0;soundLab.setThrottle(0);},
            [this,&a](float value){a.trim=value;soundLab.setThrottle(value);},red);
        b.label(63,657,"THROTTLE",12,ink,Face::mono,180,Align::left,1);
        b.label(718,657,percent(lab.throttle()),14,red,Face::mono,118,Align::right);
        select("mix",{785,281,turbo?133.f:81.f,36},"MIX",0,!a.tune,[&a]{a.tune=false;});
        select("tune",{turbo?927.f:873.f,281,turbo?146.f:98.f,36},"TUNE   T",'T',a.tune,[&a]{a.tune=!a.tune;});
        if (!turbo) button({"turbo","TURBO   U",'U',Style::normal},{979,281,121,36},[this,&a]{soundLab.toggleTurbo();a.tune=false;});
    } else {
        b.label(785,294,"SOUND MIX",12,red,Face::mono,158,Align::left,2);
        if (tab==T::failures) select("clean",{907,281,157,36},"I   CLEAN",'I',lab.cleanReference(),[this]{soundLab.referenceFailure();});
    }
    float rw=engine&&!turbo?113.f:138.f;
    button({"reset-mix","RESET    R",'R'},{1220-rw,281,rw,36},[this,&a] {
        if (a.tune) soundLab.resetTuning();
        else {soundLab.resetLevels(mixer);syncMixer(*this);audioChanged=true;}
    });

    auto fader=[&](int n,int total,std::string caption,std::string display,double value,Action defaults,std::function<void(float)> set) {
        float y=total==3?339.f+80*n:328.f+58*n;
        b.label(793,y,caption,12,ink,Face::mono,267,Align::left,1);
        b.label(1212,y-1,display,14,teal,Face::mono,151,Align::right);
        slider("level"+std::to_string(n),{793,y+(total==3?24.f:15.f),419,35},value,defaults,set);
    };
    if (engine && a.tune) {
        const auto& spec=lab.geometry();
        auto original=engineGeometry(spec.family);
        double litres=spec.litres,length=spec.headers[0]/original.headers[0];
        int limit=spec.redlineRpm;
        fader(0,3,"DISPLACEMENT",fixed(litres)+" L",(litres-1.5)/3,
            [this,original,limit,length]{soundLab.tune(original.litres,limit,length);},
            [this,limit,length](float v){soundLab.tune(1.5+std::round(v*30.)/10.,limit,length);});
        fader(1,3,"REV LIMIT",std::to_string(limit)+" RPM",(limit-7000)/10000.,
            [this,original,litres,length]{soundLab.tune(litres,original.redlineRpm,length);},
            [this,litres,length](float v){soundLab.tune(litres,7000+100*int(std::round(v*100)),length);});
        fader(2,3,"HEADER LENGTH",percent(length),(length-.7)/.6,
            [this,litres,limit]{soundLab.tune(litres,limit,1);},
            [this,litres,limit](float v){soundLab.tune(litres,limit,(70+std::round(v*60.))/100.);});
    } else {
        int k=0;
        for (auto layer:lab.layers()) {
            auto value=mixer.level(layer);
            fader(k++,int(lab.layers().size()),upper(audioLayerName(layer)),percent(value),value/1.5,
                [this,layer]{audioLevel(layer,1);},[this,layer](float v){audioLevel(layer,std::round(v*150)/100.f);});
        }
    }
    if (engine) {
        if (turbo) {
            button({"turbo","U    ENGINE",'U'},{785,568,211,41},[this,&a]{soundLab.toggleTurbo();a.tune=false;});
            hotkey("hold",'H',[this]{soundLab.hold();});
        } else select("hold",{785,568,211,41},"H    HOLD 6,000",'H',lab.holding(),[this]{soundLab.hold();});
        auto& e=lab.geometry();
        auto ref=lab.fitted().value_or(engineGeometry(EngineFamily::v12));
        bool matches=e.family==ref.family && lab.turbo()==lab.fittedTurbo() && e.litres==ref.litres && e.redlineRpm==ref.redlineRpm && e.headers==ref.headers;
        select("fit",{1006,568,214,41},matches?(lab.fitted()?"F    REMOVE":"TEAM STOCK"):"F   FIT TO TEAM",'F',matches,[this]{
            auto& geometry=soundLab.geometry();
            auto stock=engineGeometry(EngineFamily::v12);
            if (geometry.family==stock.family && geometry.litres==stock.litres && geometry.redlineRpm==stock.redlineRpm &&
                geometry.headers==stock.headers && soundLab.turbo()==SoundLabTurbo::off) soundLab.open();
            else soundLab.fit();
        });
    }
    if (engine && !turbo) {
        button({"sweep",lab.running()?"SPACE   STOP":"SPACE   SWEEP 12 s",VK_SPACE},{785,622,211,55},[this]{soundLab.play();});
        button({"compare","C   COMPARE 32 s",'C',Style::hot},{1006,622,214,55},[this]{soundLab.compare();});
    } else {
        std::string duration=tab==T::ignition?"48 s":tab==T::failures || tab==T::tyres?"40 s":"24 s";
        if (!engine) b.label(785,581,duration+"    /    "+(lab.looping()?"LOOPING "+std::string(lab.presetName()):"8 TESTS"),12,dim,Face::mono,418);
        button({"sweep",lab.running()?"STOP     SPACE":turbo?"RUN TEST   "+duration+"       SPACE":"RUN SWEEP        SPACE",VK_SPACE,Style::hot},
               {785,622,435,55},[this]{soundLab.play();});
    }
    button({"garage","ESC   GARAGE",VK_ESCAPE},{54,706,152,34});
    b.label(230,717,engine?"1–8  Engine      W  Full      ← / →  Set throttle      V  Position      H  Hold 6,000":
        "1–8  Loop test       ← / →  Change test       V  Position        SPACE  Sweep",12,ink,Face::mono,837);
    button({"mute",muted?"M   MUTED":"M   SOUND",'M'},{1080,706,140,34});
}
} // namespace df::ui
