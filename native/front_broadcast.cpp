#include "gl.hpp"
#include "broadcast.hpp"
#include "team_reports.hpp"
#include "driver_ui.hpp"
#include "office.hpp"
#include "exhibition.hpp"
#include "pit_desk.hpp"
#include "works_ui.hpp"
#include "tyre_review.hpp"
#include <algorithm>
#include <cmath>

namespace df::ui {
namespace {
constexpr Lens lenses[]={Lens::broadcast,Lens::chase,Lens::overhead,Lens::trackside,Lens::cockpit,Lens::helicopter};
constexpr std::string_view captions[]={"GRANDSTAND","CHASE","OVERHEAD","TRACKSIDE","COCKPIT","HELICOPTER"};
std::string surname(std::string name) {
    auto k=name.find_last_of(' ');
    return upper(k==name.npos?name:name.substr(k+1));
}
Colour paintOf(const career::GridDriver& d) {
    auto& a=d.paint;
    return Colour((a[0]<<16)|(a[1]<<8)|a[2]);
}
void rotateLens(Front& f) {
    auto& info=f.recording->view;
    auto& t=tv(f);
    t.lens=info.overview||!info.camera ? t.lens:t.lens%6+1;
    info.overview=false;
    info.camera=t.lens+(t.expanded?8:0);
}
void focusOn(Front& f,int target) {
    auto& v=f.recording->view;
    v.focus=target;tv(f).lastChange=f.seconds;
    f.raceAudio.reset();
}
void pause(Front& f) {f.paused=!f.paused;f.held.fill(false);f.accumulator=0;}
void seat(Front& f) {
    auto& w=f.recording->weekend();
    if (w.report().run==Run::qualifying || w.spec().kind!=career::SessionKind::Championship) {
        f.notify("The driver has the wheel for this session.");return;
    }
    bool take=!w.choice().seat;
    auto& v=f.recording->view;int selected=v.focus==1?1:0;
    f.recording->act(journal::Command::seat,0,take?Json(selected):Json());
    if (take) {v.focus=selected;v.rate=1;}
    f.notify(take?"Driving car "+digits(7+selected)+"   /   Arrows or WASD    G  Gearbox    P  Watch":"Driver back in control");
}
}

void exhibitionWeekend(Front& f,std::string id) {
    bool preview=id!="grand-prix";
    auto spec=exhibition(f.circuit,preview?1968:1967,preview?1968:1967,preview?3:f.founder.laps,
        id=="wet"?"rain":id=="dry"?"dry":f.founder.weather,preview?"normal":f.founder.reliability);
    worksExhibitionGrid(f,spec);
    const auto venueName=readable(spec.track);
    f.run("Preparing "+venueName,[&f,spec=std::move(spec),preview](std::stop_token cancel)->Action {
        auto venue=f.ground.train(Course::from(f.circuit),cancel);
        if (cancel.stop_requested() || !venue) return {};
        auto prepared=std::make_shared<journal::Recording>(spec,venue,f.ground.drivers());
        return [&f,prepared,preview]{
            f.recording=std::make_unique<journal::Recording>(std::move(*prepared));
            f.submitted=false;f.timedRain=false;f.lastCheckpoint=0;f.seat=0;
            f.plan=SessionChoice{};f.plan.run=preview?Run::race:Run::practice;
            f.plan.strategy.delegate=true;
            f.states.erase("pit wall");tv(f)=Broadcast{};
            if (preview) f.launchSession();else f.go("weekend");
        };
    });
}

bool cameraKeys(Front& f,int key) {
    if (!f.recording || !engine(f)) return false;
    auto& v=f.recording->view;auto& t=tv(f);auto& w=f.recording->weekend();
    if (auto control=w.federationControl();control && control->notice().pending && !w.pits().delegate) return false;
    if (key=='B' && w.report().run==Run::race && w.race().live()) {
        if (f.held[VK_SHIFT]) {
            bool accepted=f.recording->act(journal::Command::blackFlag,0,v.focus);
            f.notify(accepted?"Black flag   /   #"+digits(v.focus+7)+"   Return to the pits":"Choose a running car after lights out");
            return true;
        }
        if (auto seat=w.choice().seat;seat && w.race().live()->director.stewards[*seat].blackFlag) {
            f.notify(f.recording->act(journal::Command::acknowledgeFlag,*seat)?"Guided return requested":"Return already ordered");
            return true;
        }
    }
    if (key==VK_TAB || (key=='X' && !v.overview && v.camera)) {
        if (!v.camera) {v.camera=t.lens+(t.expanded?8:0);v.overview=false;}
        else v.overview=!v.overview;
        f.b.focus.clear();return true;
    }
    if (key=='V') {rotateLens(f);return true;}
    if (!v.camera || v.overview) return false;
    if (key=='0' && w.spec().year==1989 && (v.camera&7)==5) {
        auto& mode=f.state<int>("pedals");mode=(mode+1)%3;return true;
    }
    if (key>='1' && key<='6') {focusOn(f,key-'1');return true;}
    if (key=='Z') {t.expanded=!t.expanded;v.camera=t.lens+(t.expanded?8:0);return true;}
    if (key=='C') {t.trackUp=!t.trackUp;return true;}
    if ((key==VK_LEFT || key==VK_RIGHT) && !w.choice().seat) {
        v.rate=std::clamp(key==VK_RIGHT?v.rate*2:v.rate/2,1,16);return true;
    }
    if (key==VK_OEM_4 || key==VK_OEM_6 || key==VK_OEM_MINUS || key==VK_OEM_PLUS || key==VK_ADD || key==VK_SUBTRACT) {
        const bool in=key==VK_OEM_6 || key==VK_OEM_PLUS || key==VK_ADD;
        t.zoom=std::clamp(t.zoom*(in?1.2f:1.f/1.2f),.4f,2.2f);return true;
    }
    return false;
}
bool coverage(Front& f,int width,int height) {
    auto& feed=tv(f);feed.area={};feed.pitShot={};feed.listening.reset();
    auto* renderer=engine(f);
    if (!renderer || !f.recording) return false;
    auto& record=*f.recording;auto& state=record.view;
    const auto& w=record.weekend();auto& r=w.race();
    const auto* control=w.federationControl();
    if (state.overview || !state.camera || (control && control->notice().pending && !w.pits().delegate)) return false;
    feed.lens=std::clamp(state.camera&7,1,6);feed.expanded=(state.camera&8)!=0;
    Box a=feed.expanded?Box{0,0,1280,768}:Box{352,76,914,434};
    f.b.end();
    auto screen=Board::viewport(width,height);
    auto py=[&](float y){return int(std::lround(screen.y+screen.h*y/768));};
    auto px=[&](float x){return int(std::lround(screen.x+screen.w*x/1280));};
    df::View v;
    v.lens=lenses[feed.lens-1];v.left=px(a.x);v.bottom=py(768-a.bottom());
    if (w.spec().year==1989) v.pedals=f.state<int>("pedals");
    v.zoom=feed.zoom;v.wide=feed.wide;v.orbit=feed.trackUp?0.f:1.f;
    v.hud=false;v.focus=state.focus;v.laps=w.spec().laps;v.automatic=!w.choice().seat;
    const auto countdown=w.forming()?0u:w.countdown();
    v.phase=countdown?Phase::lights:f.paused?Phase::paused:Phase::running;
    v.lights=countdown?std::clamp((360-int(countdown))/120+1,1,3):0;
    if (w.report().run==Run::race) {
        const auto i=std::size_t(state.focus);
        const auto& lane=w.pits();
        const auto& visit=lane.visits.at(i);
        const auto& staging=lane.staging.at(i);
        const auto* transfer=staging?staging->current(r.elapsed):nullptr;
        const auto box=lane.boxPosition(i);
        if (visit || (box && transfer && w.choice().seat!=i)) {
            const auto& car=r.cars[i];
            const auto& circuit=*w.venue().course.physics->circuit;
            CircuitPoint forward{std::cos(car.heading),std::sin(car.heading)};
            auto target=CircuitPoint{car.x,car.y};
            if (box && (!visit || visit->phase==PitVisit::Phase::service)) {
                target=*box;
                forward=lane.boxDirection(i);
            }
            const bool jam=visit && visit->phase==PitVisit::Phase::service && visit->jam.pending;
            const auto scale=jam?.67:1.;
            const auto eye=target-forward*(4.8*scale)-forward.right()*(6.1*scale*lane.pitSide());
            const auto eyeZ=circuit.heightAt(eye.x,eye.y)+2.36*scale;
            const auto delta=target-eye;
            v.lens=Lens::freeCamera;
            v.freeCamera={eye.x,eye.y,eyeZ,std::atan2(delta.y,delta.x),
                std::atan2(circuit.heightAt(target.x,target.y)+.85-eyeZ,delta.length())};
            constexpr std::array shots{"PIT ENTRY","PIT QUEUE","IN SERVICE","PIT EXIT","WAITING TO MERGE"};
            feed.pitShot=jam?"WHEEL JAM":visit?shots.at(std::size_t(visit->phase)):
                transfer->returning?"RETURNING TYRES":"BRINGING TYRES";
        }
    }
    try {
        const bool home=f.book && f.book->mode()==career::Mode::GP1 &&
            w.spec().kind==career::SessionKind::Championship && !isExhibition(w.spec());
        const auto panels=home?office::sponsorPanels(*f.book):std::array<std::string,3>{};
        renderer->draw({r.cars,r.elapsed,&r,&w,home?&panels:nullptr},v,px(a.right())-v.left,py(768-a.y)-v.bottom);
        feed.area=a;
        if (feed.lens==4) feed.listening=renderer->microphone();
    } catch (const gl::Error&) {throw;}
    catch(const std::exception& e) {
        state.overview=true;
        f.paused=true;
        f.error="3D coverage paused. "+std::string(e.what());
        gl::BindFramebuffer(gl::framebuffer,0);glDisable(GL_SCISSOR_TEST);
        f.b.begin(width,height);return false;
    }
    f.b.begin(width,height,false);
    return true;
}

void production(Front& f) {
    auto& b=f.b;auto& t=tv(f);auto& rec=*f.recording;auto& v=rec.view;
    auto& w=rec.weekend();auto& r=w.race();auto& s=w.spec();
    auto& c=r.cars.at(v.focus);auto& entry=s.grid.at(v.focus);
    auto& rig=r.vehicle(v.focus);
    const bool full=t.expanded,main=w.report().run==Run::race;
    auto a=t.area;
    const auto x=a.x,y=a.y,right=a.right(),foot=a.bottom()-44;
    const int selected=v.focus==1?1:0;
    if (!full) teamDesk(f);
    if (t.pitShot.empty() && t.lens==5 && !rig.setup.df89 && (s.year!=1989 || f.state<int>("pedals")!=2))
        cockpitPanel(b,a,c,rig,paintOf(entry),engine(f)->rearImage());
    auto tag=[&](Box box,std::string_view text,Colour fg=card,int size=13) {
        size=std::max(9,int(std::round(.8f*size)));
        b.rect(box,dark);b.label(box.cx(),box.cy()-size*.51f,text,size,fg,Face::mono,box.w-9,Align::centre,.55f);
    };
    auto button=[&](std::string id,Box area,std::string text,int key,Action action) {
        bool hot=b.link(id,area,key);f.actions[id]=std::move(action);
        if (area.w>0) {
            b.rect(area,hot?teal:dark);b.border(area,hot?gold:dim);
            b.label(area.cx(),area.cy()-5.5f,text,11,hot?gold:card,Face::mono,area.w-9,Align::centre,.4f);
        }
    };
    auto quick=[&](std::string id,int key,Action call){button(id,{},"",key,std::move(call));};
    auto switchCamera=[&f]{rotateLens(f);};
    button("camera",{x+11,foot,178,32},t.pitShot.empty()?std::string(captions[t.lens-1])+"   V":std::string(t.pitShot),'V',switchCamera);
    button("expand",{x+194,foot,118,32},full?"PIT WALL Z":"EXPAND  Z",'Z',[&f]{cameraKeys(f,'Z');});
    button("overview",{x+318,foot,74,32},"2D  X",'X',[&f]{cameraKeys(f,'X');});
    if (w.pits().visits[v.focus] && w.pits().visits[v.focus]->jam.pending && !w.pits().delegate) {
        const auto target=std::size_t(v.focus);
        auto resolve=[&f,target](bool backup) {
            if (!f.recording->act(journal::Command::jam,target,backup)) {
                f.notify("The crew cannot safely release this car.");
                return;
            }
            f.paused=false;f.held.fill(false);
            f.commitEvent(false);
        };
        const auto panel=Box{x+18,foot-90,424,72};
        tag({panel.x,panel.y,panel.w,30},"WHEEL STILL JAMMED",gold);
        button("pit-backup",{panel.x,panel.y+34,182,35},"USE BACKUP GUN",0,[resolve]{resolve(true);});
        button("pit-keep-tyres",{panel.x+188,panel.y+34,236,35},"RELEASE ON CURRENT TYRES",0,[resolve]{resolve(false);});
    }
    auto telemetry=[&f,selected](int tab){f.openWall("wall-hardware");f.seat=selected;f.selection=tab;};
    if (full) {
        tag({200,11,300,34},upper(readable(s.track))+"   "+(main?"LAP "+digits(c.lap)+"/"+digits(s.laps):w.report().run==Run::practice?"PRACTICE":"QUALIFYING")+"   "+std::to_string(v.rate)+"x",gold);
        if (w.liveTelemetry()) {
            tag({473,721,334,33},"P"+std::to_string(c.position)+"   "+fixed(std::abs(c.speed)*3.6,0)+" KM/H   G"+std::to_string(c.gear)+"   "+fixed(c.rpm,0)+" RPM");
            b.meter({473,752,334,3},c.rpm/std::max(1,c.redline),pit::mint,dim);
        }
        button("pause",{1154,721,112,33},f.paused?"RESUME":"PAUSE",VK_SPACE,[&f]{pause(f);});
        quick("suspend",VK_ESCAPE,[&f]{f.suspend();});
    }
    if (tyreReviewAvailable(w)) {
        button("tyres",full?Box{}:Box{x+396,foot,99,32},"TYRES  Y",'Y',[&f]{openTyreReview(f);});
        button("condition",full?Box{}:Box{x+500,foot,134,32},"CONDITION  U",'U',[&f]{openTyreReview(f,TyrePage::condition);});
        button("pressure",full?Box{}:Box{x+639,foot,80,32},"PSI  O",'O',[&f]{openTyreReview(f,TyrePage::pressure);});
    } else if (!full) button("condition",{x+500,foot,134,32},"CONDITION  U",'U',[&f]{f.openWall("wall");});
    tag({x+11,y+11,177,34},digits(c.number)+"    "+surname(entry.name));
    if (w.teamRadio()) {
    button("radio",{x+11,y+58,177,32},"• RADIO  "+upper(f.raceAudio.radio().label())+"   R",'R',[&f]{f.channel();});
    button("report",{x+194,y+58,113,32},"POSITION I",'I',[&f]{
        auto& meeting=f.recording->weekend();f.raceAudio.positionReport(meeting.race(),size_t(f.recording->view.focus),&meeting);
    });
    }
    if (main) button("commentary",full?Box{745,58,190,32}:Box{x+194,y+11,167,33},
        t.commentary.enabled()?"COMMENTARY   J":"COMMENTARY OFF   J",'J',[&f]{tv(f).commentary.toggle();});
    if (auto* call=w.teamRadio() && !f.muted?f.raceAudio.radio().active():nullptr) {
        tag({a.cx()-218,foot-42,436,33},digits(call->number)+"   /   "+call->text,pit::mint,12);
    } else if (main && !f.paused && !t.commentary.text().empty())
        commentaryCaption(b,{x+14,foot-56,std::min(610.f,a.w-365),48},t.commentary);
    if (w.countdown() || w.forming()) {
        float mid=a.cx();
        b.rect({mid-97,y+11,194,42},dark);
        if (w.forming()) tag({mid-97,y+11,194,42},"FORMATION LAP",gold);
        else for (int n=0;n<3;n++) b.ellipse({mid-44+44*n,y+32},13,13,w.countdown()<=unsigned(360-n*120)?0xff562a:0x435654);
        auto& start=rig.engine.state.launch.plan;
        auto rpm=digits(int(std::lround(c.rpm)),1);
        if (rpm.size()>3) rpm.insert(rpm.size()-3,",");
        tag({mid-97,y+56,194,31},rpm+" RPM   "+std::to_string(start.bite)+"%");
    } else if (f.paused) tag({a.cx()-92,y+11,184,34},"PAUSED   SPACE",gold);
    if (r.live() && !w.countdown()) {
        auto flag=r.live()->director.phase;
        const auto& official=r.live()->director.stewards[v.focus];
        if (official.blackFlag && !c.retired) {
            const bool human=w.choice().seat==std::size_t(v.focus);
            tag({a.cx()-126,y+50,252,33},human && !official.boxRequested?"BLACK FLAG   B TO BOX":"BLACK FLAG   RETURN TO PITS",gold);
        } else if (flag!=Flag::racing) {
            std::string status=flag==Flag::red?"RED FLAG":flag==Flag::safety?"SAFETY CAR":"CAUTION";
            tag({a.cx()-92,y+50,184,33},status,flag==Flag::red?0xff7459:gold);
        }
    }
    auto& circuit=*w.venue().course.physics->circuit;
    Box mini{right-171,y+11,160,98};b.rect(mini,dark);
    Outline outline(circuit,mini.inset(16));outline.draw(b,circuit,2.2f,card,dark,false);
    for (int j=0;j<7;j++) {
        int k=j==6?v.focus:j;
        if ((k==v.focus && j<6) || r.waiting(k) || (r.live() && r.live()->entries[k].recovered)) continue;
        auto& car=r.cars[k];auto dot=outline.point({car.x,car.y});
        b.ellipse(dot,5,5,k==v.focus?gold:card);
        b.ellipse(dot,3,3,paintOf(s.grid[k]));
    }
    if (b.link("mini",mini,0,"TAB   Circuit overview")) b.border(mini,gold);
    f.actions["mini"]=[&f]{cameraKeys(f,VK_TAB);};
    if (t.numbers && (t.lens==1 || t.lens==3 || t.lens==6)) {
        for (int j=0;j<6;j++) {
            auto p=engine(f)->project(j,.95f);if (p[2]<=0) continue;
            float px=a.x+a.w*p[0],py=a.y+a.h*p[1];
            if (px<x+17 || px>right-17 || py<y+64 || py>foot || mini.contains({px,py})) continue;
            Box label{px-15,py-31,30,21};
            b.rule({px,py-11},{px,py+2},card);b.rect(label,paintOf(s.grid[j]));b.border(label,j==v.focus?gold:card,j==v.focus?2.f:1.f);
            b.label(px,py-26,digits(j+7),11,card,Face::mono,26,Align::centre);
            auto id="target"+std::to_string(j);b.link(id,label);f.actions[id]=[&f,j]{focusOn(f,j);};
        }
    }
    struct Switch {const char* title;int key,tab;};
    constexpr Switch tabs[]={{"BRAKES    F2",VK_F2,11},{"CLUTCH    F4",VK_F4,12},{"START     F5",VK_F5,-1},
        {"COOLING   F6",VK_F6,2},{"OIL       F7",VK_F7,3},{"ENGINE    F8",VK_F8,1},{"FUEL+SPARK F9",VK_F9,-4},
        {"IGNITION F12",VK_F12,-5},{"FUEL      F1",VK_F1,5},{"POWER    F10",VK_F10,7},{"HYD.     F11",VK_F11,6},
        {"STEER   HOME",VK_HOME,13},{"DRIVER   END",VK_END,-2},{"MIND     INS",VK_INSERT,-2},
        {"TEAM    PGUP",VK_PRIOR,-2},{"ENGINEERS  9",'9',4},{"PIT CREW   8",'8',10},{"STRATEGY   7",'7',-3}};
    float top=full?58.f:y+11;
    for (int j=0;j<int(std::size(tabs));j++) {
        auto op=tabs[j];
        if (!w.liveTelemetry() && op.tab>=0 && op.tab!=4 && op.tab!=10) continue;
        button("desk"+std::to_string(j),{right-(full?339.f:338.f),top+j*20.4f,145,20.2f},op.title,op.key,[&f,op,main,telemetry] {
            if (driverLive(f,op.key)) return;
            if (op.tab==-1 && main) {f.backPage="live";f.go("starts");}
            else if (op.tab==-2) f.openWall("wall-people");
            else if (op.tab==-3) f.openWall("race-plan");
            else if (op.tab==-4) openTeamReport(f,TeamReport::combustion);
            else if (op.tab==-5) openTeamReport(f,TeamReport::ignition);
            else telemetry(op.tab<0?9:op.tab);
        });
    }
    if (hasStrainGauges(w)) {
        const Box flex=full?Box{746,94,188,27}:Box{x+11,y+96,178,27};
        button("chassis-comparison",flex,chassisCaption(w,v.focus),VK_BACK,[&f]{openTeamReport(f,TeamReport::chassis);});
    }
    quick("manual",'P',[&f]{seat(f);});
    quick("next-driver",VK_OEM_PERIOD,[&f]{focusOn(f,(f.recording->view.focus+1)%6);});
    quick("pit-wall",VK_OEM_2,[&f]{f.openWall("wall");});
    quick("complete",VK_RETURN,[&f]{f.delegateRun(false);});
    quick("mute",'M',[&f]{f.toggleMute();});
    quick("gearbox",VK_F3,[telemetry]{telemetry(4);});
    quick("names",VK_OEM_COMMA,[&f]{auto& feed=tv(f);feed.numbers=!feed.numbers;});
    quick("follow-group",'0',[&f]{auto& feed=tv(f);feed.wide=!feed.wide;});
    if (full) {
        quick("toggle-alerts",'F',[&f]{tv(f).autoPause=!tv(f).autoPause;f.notify(tv(f).autoPause?"Auto pause on":"Auto pause off");});
        for (int j=0;j<3;++j) if(j!=1 || !w.choice().seat)
            quick("sky"+std::to_string(j),"TGK"[j],[&f,j]{f.openWall("wall-track");f.selection=j;});
    }
    if (full) for (int n=0;n<2;n++) quick(n?"other-box":"box",n?'N':'B',[&f,n] {
        f.openWall("race-plan");f.seat=n;
    });
    if (w.choice().seat) {
        quick("manual-up",'E',[&f]{f.automatic=false;f.shift=1;});
        quick("manual-down",'Q',[&f]{f.automatic=false;f.shift=-1;});
        quick("auto-shift",'G',[&f]{f.automatic=!f.automatic;});
        quick("drink",'H',[&f]{f.recording->act(journal::Command::drink,*f.recording->weekend().choice().seat);});
    }
    if (!full) b.border(a,dark,2);
}
} // namespace df::ui
