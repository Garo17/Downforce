#include "exhibition.hpp"
#include "circuit.hpp"

namespace df {
namespace {
career::SessionSpec onCircuit(const career::Career& book,const std::filesystem::path& path) {
    auto s=*book.nextSession();
    s.track=path.stem().string();s.path=path;
    s.setup["exhibition"]=true;
    return s;
}
}
career::SessionSpec exhibition(const Circuit& circuit,int year,unsigned seed,int laps,
                                std::string weather,std::string reliability) {
    auto options=career::defaultsFor(career::Mode::Championship);
    options.seed=seed;options.laps=laps;
    options.weather=weather;options.reliability=reliability;
    auto s=onCircuit(career::Career::create(options),circuit.path);
    s.year=year;s.rules=career::periodRules(year);s.seed=seed;
    if (year==1968 || year==1969) {
        // The experimental grid carries one bare control car, two rival
        // aero packages and the two baseline cars from Ecurie Nord.
        auto wing=[](int stage,int front,int rear,int quality=100) {
            return Json::object({{"stage",stage},{"front",front},{"rear",rear},{"quality",quality}});
        };
        int stage=year==1968 ? 2:3;
        s.setup["wings"]=Json::array({wing(stage,2,2),wing(stage,0,0),
            wing(stage,2,2,94),wing(stage,2,1,94),wing(0,0,0),wing(0,0,0)});
    }
    return s;
}
} // namespace df
