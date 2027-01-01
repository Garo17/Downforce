#pragma once
#include "wheels.hpp"
#include "json.hpp"
#include <bitset>

namespace df {

enum class Run { practice, qualifying, race };
inline constexpr std::array<std::string_view,3> runNames{"practice","qualifying","race"};
inline constexpr std::array<std::string_view,4> compoundNames{"Hard","Soft","Super soft","Wet"};
inline constexpr std::array<std::string_view,13> setCodes{
    "H01","H02","H03","S01","S02","S03","S04","SS01","SS02","SS03","W01","W02","W03"
};
inline constexpr std::array tyreLife{25,20,10,22};
inline constexpr std::array pressurePresets{lowTyrePressure,standardTyrePressure,highTyrePressure};
using Pressure=std::array<double,4>;

Pressure readPressure(const Json& value);
Json savePressure(const Pressure& pressure);
bool validPressure(const Pressure& pressure);
int setIndex(std::string_view code);
TyreCompound compoundOf(int id);

struct StoredSet {
    Run reserve=Run::practice; // practice means freely available
    std::vector<Run> history;
    unsigned cycles=0;
    bool heated=false;
    double age=0,km=0;
    Pressure pressure=standardTyrePressure;
    std::array<WheelTyreState,4> tyres;
    StoredSet();
    double life() const;
    double risk() const;
    std::string_view damage() const;
    std::string_view status() const;
    bool available(Run run) const {return reserve<=run && damage().empty();}
    Json save() const;
    static StoredSet load(const Json&);
};

struct Allocation {
    using Used=std::bitset<setCodes.size()>;
    std::array<std::array<StoredSet,setCodes.size()>,6> sets;
    std::array<int,6> fitted{-1,-1,-1,-1,-1,-1};
    int choose(std::size_t i,TyreCompound compound,Run run,int id=-1,Used exclude={},int laps=0) const;
    void reserve(std::size_t i,int id,Run run);
    void fit(std::size_t i,WheelSystem& wheels,int id,Run run,const Pressure& pressure);
    StoredSet current(std::size_t i,const WheelSystem& wheels) const;
    void store(std::size_t i,const WheelSystem& wheels,Run run);
    Json save(const class Race* race=nullptr) const;
    static Allocation load(const Json&);
};

} // namespace df
