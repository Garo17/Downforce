#pragma once
#include "weekend.hpp"
#include <functional>

namespace df::journal {
inline constexpr int schema=1;
inline constexpr std::string_view legacySimulation="gp1-120.1";
inline constexpr std::string_view simulation="gp1-120.2";
inline constexpr std::uint64_t tickLimit=120ull*60*60*24;
struct Frame {
    std::uint64_t length;
    Input input;
};
class Tape {
    std::uint64_t length_=0;
    std::vector<Frame> frames_;
public:
    void push(Input in,std::uint64_t repetitions=1);
    std::uint64_t size() const {return length_;}
    const auto& frames() const {return frames_;}
    Json save() const;
    static Tape load(const Json& data,std::uint64_t length);
};
enum class Command {
    start,practiceEnd,seat,order,pitPlan,reserve,bottle,drink,radio,talk,meet,
    accept,jam,mismatch,delegate,engine,mixture,ignition,mode,bite,shift,
    pump,hydraulic,electrical,object,release,withdraw,crewAuto,launch,setupPair,steering,crewMode,hierarchy,privateMeeting,
    engineerSwap,blackFlag,acknowledgeFlag,combustionTrim,faultTrial,ignitionWorkshop,retireTeamCar,equipment
};
struct Action {
    std::uint64_t time;
    Command command;
    std::size_t seat;
    Json value;
    bool accepted;
};
struct View {
    int focus=0,rate=1,camera=0;
    bool overview=false;
    Json save() const;
    static View load(const Json& data);
};
Json choice(const SessionChoice& setup);
SessionChoice choice(const Json& json);
Json stops(const Strategy& plan);
Strategy stops(const Json& data);
Json orders(const DriverOrder& command,bool loan=false);
inline Json orderChange(OrderField field,int value,bool loan=false) {
    return Json::array({int(field),value,loan});
}
std::string describe(const career::SessionSpec& spec);
std::string identity(const Weekend& run);
std::string runState(const Weekend& run);
bool native(const Json& checkpoint);
void check(const career::SessionSpec& spec);
void restart(career::Career& career);
void store(career::Career& career,const Json& checkpoint);

class Recording {
    std::unique_ptr<Weekend> run_;
    std::string session_,course_,network_;
    Json origin_;
    Tape inputs_;
    std::vector<Action> commands_;
    bool execute(Command what,std::size_t seat,const Json& argument);
    void replay(const Tape& input,const std::vector<Action>& actions,std::stop_token stop);
public:
    View view;
    struct Draft {
        SessionChoice selection;
        bool timedRain=false;
    };
    std::optional<Draft> draft;
    // A converted weekend can carry separate practice and qualifying
    // choices in dry and wet conditions. Normal journals need no extra data.
    using Presets=std::array<SessionChoice,4>;
    std::unique_ptr<Presets> timedPresets;
    void selectRun(SessionChoice& selected,bool oldRain,Run stage,bool rain);
    Recording(career::SessionSpec spec,Venue venue,DriverModel model,const Json& origin={});
    Recording(career::SessionSpec spec,Venue venue,DriverModel model,const Json& origin,bool carryEquipment,DriverRng rng=DriverRng::lehmer);
    const Weekend& weekend() const {return *run_;}
    const Tape& inputs() const {return inputs_;}
    const auto& commands() const {return commands_;}
    void step(Input in={});
    bool act(Command command,std::size_t seat=0,Json value={});
    bool order(std::size_t seat,OrderField field,int value,bool loan=false) {
        return act(Command::order,seat,orderChange(field,value,loan));
    }
    void start(const SessionChoice& next) {act(Command::start,0,choice(next));}
    void drive(std::stop_token stop={});
    void delegate(std::stop_token stop={});
    Json snapshot() const;
    void checkpoint(career::Career& career) const;
    static Recording resume(career::SessionSpec spec,Venue track,DriverModel model,std::stop_token stop={});
    static Recording restore(career::SessionSpec spec,Venue track,DriverModel model,const Json& data,
                             std::stop_token stop={});
};

// The championship permits changing the scoring pair through practice. The
// recorded inputs, orders and physical checksum still describe the same run.
bool nominationOpen(const career::SessionSpec& spec);
void amendNomination(career::Career& career,int omitted);
} // namespace df::journal
