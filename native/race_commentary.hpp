#pragma once
#include "career.hpp"
#include <set>

namespace df {class Race;class Weekend;}
namespace df::ui {
class Board;
struct Box;

class RaceCommentary {
    enum class Topic {start,lead,pass,pit,fast,contact,out,rain,flag,last,history,battle,reply,opinion,finish,count};
    struct Cue {
        Topic topic;
        std::string text;
        int priority;
        bool analyst;
        double expires;
        int driver=-1,other=-1;
    };
    struct Memory {
        int year;
        std::string track;
        std::array<int,3> podium;
        bool club;
    };
    const Race* race_=nullptr;
    std::array<std::string,career::gridSize> names_;
    std::vector<Memory> history_;
    std::array<double,std::size_t(Topic::count)> last_{};
    std::set<std::string> used_;
    std::optional<Cue> active_,pending_;
    std::optional<std::pair<int,double>> fastest_;
    std::uint64_t events_=0;
    int year_=1967,leader_=-1,newLeader_=-1,lap_=1,flag_=0;
    double clock_=0,leaderSince_=0,nextFeature_=8,remaining_=0;
    bool raining_=false,started_=false,enabled_=true;
    std::string verdict_;
    void offer(Topic,std::string,int priority,bool analyst=false,double cooldown=0,int driver=-1,int other=-1);
    void feature(const Weekend&);
    void saveHistory(const Weekend&,const career::Career&);
public:
    void prepare(const Weekend&,const career::Career*);
    void update(const Weekend&,double seconds,bool radio);
    void finish(const Weekend&);
    bool enabled() const {return enabled_;}
    void toggle();
    std::string_view text() const {return active_?active_->text:std::string_view{};}
    bool analyst() const {return active_ && active_->analyst;}
    std::string_view speaker(bool analyst=false) const;
    std::string_view verdict() const {return verdict_;}
};

void commentaryCaption(Board&,Box,const RaceCommentary&);
}
