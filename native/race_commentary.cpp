#include "race_commentary.hpp"
#include "board.hpp"
#include "career_internal.hpp"
#include "live.hpp"
#include "weekend.hpp"
#include <algorithm>
#include <cmath>

namespace df::ui {
namespace {
struct Presenter {
    std::string_view name,opening,lead,finish,move,opinion;
    double timing;
};
constexpr Presenter booths[][2]={
    {{"Bert Vale","Off they go!","Good heavens, {a} takes the lead!","Hats off to {a}! Victory!",
      "I prefer the inside line.","Give me a driver with the nerve to go first.",.89},
     {"Jo Finch","Watch the inside line.","Neatly done by {a}.","Well driven, {a}.",
      "I prefer the inside line.","I like a patient driver. Let the other car wear out its tyres.",1.01}},
    {{"Nell Reed","Stand by for thunder!","What a turn up! {a} leads!","Ring the bell! {a} wins!",
      "I love a late move.","I love a late move. Give them no time to think.",.84},
     {"Len Pike","Watch the tyres.","That will do for {a}.","Well judged, {a}.",
      "I would shut the door.","I would take track position over fresh tyres.",.98}},
    {{"Max Rowe","Full noise!","Blink and you miss it! {a} goes top!","Put that in the book! {a} wins!",
      "Let the drivers fight.","I want to see a race. Let the drivers fight.",.81},
     {"Eva Kent","Watch the clock.","A good move by {a}.","A good drive by {a}.",
      "I would leave room.","I would pit early. Put the fresh rubber to work.",.91}},
};
const Presenter& presenter(int year,bool analyst=false) {return booths[int(year>=1978)+int(year>=1989)][analyst];}
std::string call(std::string_view pattern,std::string_view name) {
    auto text=std::string(pattern);
    if (auto at=text.find("{a}");at!=text.npos) text.replace(at,3,name);
    return text;
}
bool running(const Race& r,std::size_t i) {
    const auto& car=r.cars[i];
    return !car.finished && !car.retired && !r.waiting(i) && !r.visiting(i);
}
std::optional<std::pair<int,double>> fastestLap(const Weekend& w) {
    std::optional<std::pair<int,double>> best;
    for (int i=0;i<career::gridSize;++i)
        if (auto time=w.report().timing[i].best;time && (!best || *time<best->second)) best=std::pair{i,*time};
    return best;
}
std::string flagCall(Flag flag) {
    switch (flag) {
    case Flag::red:return "Red flag. The race has been stopped.";
    case Flag::yellow:
    case Flag::doubleYellow:return "Yellow flags. The drivers must hold position.";
    case Flag::safety:return "The safety car is out.";
    case Flag::in:return "The safety car is coming in.";
    case Flag::green:return "Green flag. Back to racing.";
    default:return {};
    }
}
}

void RaceCommentary::saveHistory(const Weekend& w,const career::Career& book) {
    const auto& grid=w.spec().grid;
    auto seat=[&](std::string_view name) {
        const auto found=std::ranges::find(grid,name,&career::GridDriver::name);
        return found==grid.end()?-1:int(found-grid.begin());
    };
    const int first=book.mode()==career::Mode::Championship?book.year():career::firstYear;
    for (int year=std::min(book.year(),w.spec().year);year>=first;--year) {
        const auto names=book.names(year);
        const auto& records=book.season(year)["records"].as_array();
        int rounds=int(records.size());
        if (year==w.spec().year) rounds=std::min(rounds,w.spec().round);
        for (int round=rounds;round>0;--round) {
            const auto record=career::detail::RaceRecord::load(records[round-1]);
            Memory memory{year,record.track,{-1,-1,-1},false};
            int place=0;
            for (auto i:record.result.order) {
                if (!record.result.finish[i]) continue;
                const int driver=record.entry.is_null()?i:record.entry["people"].at(i).get<int>();
                memory.podium[place++]=seat(names.at(driver));
                if (place==3) break;
            }
            history_.push_back(std::move(memory));
        }
    }
    if (const auto* past=book.campaign().find("past")) {
        const auto& races=(*past)["races"].as_array();
        for (auto it=races.rbegin();it!=races.rend();++it) {
            const auto& row=*it;
            Memory memory{row["year"].get<int>(),row["track"].as_string(),{-1,-1,-1},true};
            int place=0;
            for (const auto& value:row["order"].as_array()) {
                const auto i=value.get<int>();
                if (row["times"].at(i).is_null()) continue;
                memory.podium[place++]=seat(row["names"].at(i).as_string());
                if (place==3) break;
            }
            history_.push_back(std::move(memory));
        }
    }
}
void RaceCommentary::prepare(const Weekend& w,const career::Career* book) {
    if (race_==&w.race()) return;
    const bool enabled=enabled_;
    *this=RaceCommentary{};
    enabled_=enabled;
    race_=&w.race();
    year_=w.spec().year;
    last_.fill(-1000);
    for (std::size_t i=0;i<names_.size();++i) {
        const auto& driver=w.spec().grid[i];
        const auto at=driver.name.find_last_of(' ');
        names_[i]=driver.name.substr(at==driver.name.npos?0:at+1);
        if (names_[i].empty()) names_[i]="car "+std::to_string(race_->cars[i].number);
    }
    for (std::size_t i=0;i<names_.size();++i) for (std::size_t j=i+1;j<names_.size();++j) {
        if (names_[i]!=names_[j]) continue;
        names_[i]=w.spec().grid[i].name;
        names_[j]=w.spec().grid[j].name;
    }
    leader_=w.report().order.front();
    lap_=race_->cars[leader_].lap;
    if (const auto* live=race_->live()) {
        flag_=int(live->director.phase);
        events_=live->eventsPosted();
    }
    fastest_=fastestLap(w);
    raining_=race_->environment() && race_->environment()->rain>=.065;
    started_=race_->elapsed>0;
    if (book) saveHistory(w,*book);
}
std::string_view RaceCommentary::speaker(bool analyst) const {return presenter(year_,analyst).name;}
void RaceCommentary::toggle() {
    enabled_=!enabled_;
    active_.reset();pending_.reset();verdict_.clear();
}
void RaceCommentary::offer(Topic topic,std::string text,int priority,bool analyst,double cooldown,int driver,int other) {
    if (clock_-last_[std::size_t(topic)]<cooldown || (pending_ && pending_->priority>priority)) return;
    pending_=Cue{topic,std::move(text),priority,analyst,clock_+3.5,driver,other};
}
void RaceCommentary::feature(const Weekend& w) {
    const auto& r=w.race();
    std::vector<int> field;
    for (auto i:w.report().order) if (running(r,i)) field.push_back(i);
    if (field.empty()) return;
    auto pair=[&](const Memory& past,int i,int j) {
        const auto a=std::ranges::find(past.podium,i),b=std::ranges::find(past.podium,j);
        return a==past.podium.end() || b==past.podium.end()?0:a<b?1:-1;
    };
    auto place=[&](const Memory& past) {
        return past.track==w.spec().track?std::string("here"):"at "+readable(past.track);
    };
    for (std::size_t k=1;k<field.size();++k) {
        const int i=field[k-1],j=field[k];
        const Memory* recent=nullptr;
        for (const auto& past:history_) if (const int order=pair(past,i,j)) {
            if (!recent) {recent=&past;continue;}
            const int a=pair(*recent,i,j)>0?i:j,b=a==i?j:i;
            const auto text=(pair(*recent,i,j)!=order?names_[b]+" beat "+names_[a]+" "+place(past)+". Then ":
                             "Old rivals! ")+names_[a]+" beat "+names_[b]+" "+place(*recent)+".";
            if (!used_.contains(text)) {offer(Topic::history,text,2,true);return;}
            break;
        }
    }
    for (const auto& past:history_) {
        const int winner=past.podium[0];
        if (winner<0 || std::ranges::find(field,winner)==field.end()) continue;
        std::string text;
        if (past.track==w.spec().track)
            text=(past.club?"Remember the old race? ":past.year==year_-1?"Remember last year? ":"")+names_[winner]+" has won here before.";
        else if (&past==&history_.front() && !past.club)
            text=names_[winner]+" won the last race "+place(past)+".";
        if (!text.empty() && !used_.contains(text)) {offer(Topic::history,std::move(text),2,true);return;}
    }
    const auto& analyst=presenter(year_,true);
    for (std::size_t k=1;k<field.size();++k) {
        const int i=field[k-1],j=field[k];
        const double distance=r.progress(i)-r.progress(j);
        if (distance<0 || distance>=22) continue;
        auto text=names_[j]+" is right behind "+names_[i]+". "+std::string(analyst.move);
        double wear=0;
        for (std::size_t corner=0;corner<4;++corner) {
            const auto& worn=r.vehicle(i).wheels.state.tyres[corner];
            const auto& fresh=r.vehicle(j).wheels.state.tyres[corner];
            for (std::size_t strip=0;strip<3;++strip) wear+=worn.tread[strip].wear-fresh.tread[strip].wear;
        }
        if (wear/12.>.2)
            text=names_[j]+" has the fresher tyres. I would go now.";
        if (!used_.contains(text)) {offer(Topic::battle,std::move(text),1,true,12,i,j);return;}
    }
    if (fastest_ && fastest_->first!=field.front() && running(r,fastest_->first)) {
        auto text=names_[fastest_->first]+" has the fastest lap. I would keep an eye on that car.";
        if (!used_.contains(text)) {offer(Topic::fast,std::move(text),1,true);return;}
    }
    for (bool second:{true,false}) {
        const auto line=presenter(year_,second).opinion;
        if (!used_.contains(std::string(line))) {offer(Topic::opinion,std::string(line),1,second);return;}
    }
    const auto text=names_[field.front()]+" still leads the race.";
    if (field.front()==w.report().order.front() && !used_.contains(text)) offer(Topic::lead,text,1,false,3,field.front());
}
void RaceCommentary::update(const Weekend& w,double seconds,bool radio) {
    if (!race_ || w.forming() || w.countdown()) return;
    const auto& r=*race_;
    const auto& lead=presenter(year_);
    const auto step=std::clamp(seconds,0.,.2);
    clock_+=step;
    remaining_-=step;
    if (radio || remaining_<=0) active_.reset();
    const int current=w.report().order.front();
    const int leaderLap=r.cars[current].lap;
    const auto fastest=fastestLap(w);
    const bool rain=r.environment() && r.environment()->rain>=.065;
    const auto* live=r.live();
    const auto phase=live?live->director.phase:Flag::racing;
    if (pending_) {
        const auto& cue=*pending_;
        if (cue.expires<clock_ || (cue.topic==Topic::lead && cue.driver!=current) ||
            (cue.topic==Topic::pass && r.cars[cue.driver].position>=r.cars[cue.other].position) ||
            (cue.topic==Topic::pit && !r.visiting(cue.driver)) ||
            (cue.topic==Topic::battle && (!running(r,cue.driver) || !running(r,cue.other) ||
                 std::abs(r.progress(cue.driver)-r.progress(cue.other))>=30)) ||
            (cue.topic==Topic::fast && fastest!=fastest_) || (cue.topic==Topic::rain && rain!=raining_) ||
            (cue.topic==Topic::flag && int(phase)!=flag_) || (cue.topic==Topic::start && r.elapsed>4))
            pending_.reset();
    }
    if (enabled_) {
        if (!started_ && r.elapsed>0 && r.elapsed<4) offer(Topic::start,std::string(lead.opening),6);
        if (r.elapsed>=3 && current!=leader_) {
            if (current!=newLeader_) {newLeader_=current;leaderSince_=r.elapsed;}
            if (r.elapsed-leaderSince_>=.45) {
                auto text=call(lead.lead,names_[current]);
                if (used_.contains(text)) text=names_[current]+" is back in front!";
                if (running(r,current)) offer(Topic::lead,std::move(text),7,false,3,current);
                leader_=current;
            }
        } else {newLeader_=-1;leader_=current;}
        if (leaderLap==w.spec().laps && lap_<leaderLap) offer(Topic::last,"The final lap!",6);
        if (rain!=raining_) offer(Topic::rain,rain?"Rain on the circuit!":"The rain has stopped. I would wait before going to slicks.",5,!rain);
        if (fastest && fastest!=fastest_) offer(Topic::fast,"Fastest lap goes to "+names_[fastest->first]+"!",4,false,10);
        if (int(phase)!=flag_) if (auto text=flagCall(phase);!text.empty()) offer(Topic::flag,std::move(text),8);
        if (live) {
            using Kind=LiveEvent::Kind;
            const auto count=std::min<std::uint64_t>(live->eventsPosted()-events_,live->events.size());
            for (auto it=live->events.end()-std::ptrdiff_t(count);it!=live->events.end();++it) {
                const auto& event=*it;
                if (event.driver>=names_.size() || r.elapsed-event.tick*tickSeconds>5) continue;
                const auto i=int(event.driver);
                const auto& name=names_[i];
                if (event.kind==Kind::pit && event.text.starts_with("In pits on lap") && r.visiting(i))
                    offer(Topic::pit,name+" heads for the pits.",4,false,6,i);
                if (event.kind==Kind::pass && event.other>=0 && event.other<int(names_.size()) &&
                    r.elapsed>3 && running(r,i) && running(r,event.other) &&
                    r.cars[i].position<r.cars[event.other].position)
                    offer(Topic::pass,name+" moves ahead of "+names_[event.other]+"!",4,false,8,i,event.other);
                if (event.kind==Kind::impact && event.value>=2)
                    offer(Topic::contact,name+(event.text=="Barrier contact"?" hits the barrier!":" has made contact!"),6,false,6);
                if (event.kind==Kind::retired) offer(Topic::out,name+" is out of the race!",8);
            }
        }
        if (!verdict_.empty() && pending_ && pending_->topic!=Topic::finish) pending_.reset();
        if (w.report().winner && verdict_.empty()) {
            const int winner=*w.report().winner;
            verdict_=call(lead.finish,names_[winner]);
            offer(Topic::finish,verdict_,10);
        }
        if (!radio && !active_ && !pending_ && verdict_.empty() && started_) {
            const auto& analyst=presenter(year_,true);
            if (clock_-last_[std::size_t(Topic::lead)]<6 && current==leader_ && running(r,current)) {
                auto text=call(analyst.lead,names_[current]);
                if (!used_.contains(text)) offer(Topic::reply,std::move(text),1,true);
            }
            if (!pending_ && r.elapsed<5 && !used_.contains(std::string(analyst.opening)))
                offer(Topic::start,std::string(analyst.opening),1,true);
            if (!pending_ && clock_>=nextFeature_) {
                feature(w);
                nextFeature_=clock_+12;
            }
        }
    } else {leader_=current;newLeader_=-1;}
    started_|=r.elapsed>0;lap_=leaderLap;fastest_=fastest;raining_=rain;flag_=int(phase);
    if (live) events_=live->eventsPosted();
    if (radio || !pending_ || (active_ && (pending_->priority<7 || pending_->priority<=active_->priority))) return;
    active_=std::move(pending_);
    pending_.reset();
    auto& shown=*active_;
    remaining_=std::max(2.2,.6+shown.text.size()*presenter(year_,shown.analyst).timing/16.);
    last_[std::size_t(shown.topic)]=clock_;
    used_.insert(shown.text);
    nextFeature_=std::max(nextFeature_,clock_+remaining_+2);
}
void RaceCommentary::finish(const Weekend& w) {
    if (!enabled_ || !w.complete()) return;
    year_=w.spec().year;
    const auto& result=w.result();
    for (auto i:result.order) if (result.finish[i]) {
        const auto& name=race_==&w.race()?names_[i]:w.spec().grid[i].name;
        verdict_=call(presenter(year_).finish,name);
        return;
    }
    verdict_="No finishers. What a race.";
}
void commentaryCaption(Board& b,Box box,const RaceCommentary& commentary) {
    const auto name=upper(commentary.speaker(commentary.analyst()));
    b.rect(box,dark,.96f);
    b.rect({box.x,box.y,3,box.h},commentary.analyst()?0x8cdebb:gold);
    b.label(box.x+12,box.y+7,name,10,commentary.analyst()?0x8cdebb:gold,Face::mono,box.w-24,Align::left,1);
    b.label(box.x+12,box.y+22,commentary.text(),14,card,Face::body,box.w-24);
}
}
