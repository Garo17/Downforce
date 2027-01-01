#include "allocation.hpp"
#include "race.hpp"
#include <algorithm>
#include <cmath>
#include <tuple>

namespace df {
namespace {
void require(bool test) {if (!test) throw std::invalid_argument("Invalid weekend tyre allocation.");}
double reading(const Json& row,std::size_t i,double max) {
    double v=row.at(i).as_number(); require(v>=0 && v<=max); return v;
}
Run session(std::string_view name) {
    auto it=std::ranges::find(runNames,name);
    require(it!=runNames.end()); return Run(it-runNames.begin());
}
bool sameCondition(const StoredSet& a,const StoredSet& b) {
    if (a.age!=b.age || a.km!=b.km) return false;
    for (int k=0;k<4;++k) {
        auto& x=a.tyres[k];auto& y=b.tyres[k];
        if (x.risk!=y.risk || x.spot!=y.spot) return false;
        for (int l=0;l<3;++l) {
            auto& p=x.tread[l];auto& q=y.tread[l];
            if (p.wear!=q.wear || p.grain!=q.grain || p.blister!=q.blister) return false;
        }
    }
    return true;
}
}

bool validPressure(const Pressure& p) {
    return std::ranges::all_of(p,[](double psi) {return psi>=13 && psi<=24 && std::floor(psi*2)==psi*2;});
}
Pressure readPressure(const Json& value) {
    if (value.is_integer()) return pressurePresets.at(value.get<unsigned>());
    require(value.is_array() && value.size()==4);
    Pressure p{};
    for (int k=0;k<4;++k) p[k]=value.at(k).as_number();
    require(validPressure(p)); return p;
}
Json savePressure(const Pressure& p) {
    require(validPressure(p));
    for (int k=0;k<3;++k) if (p==pressurePresets[k]) return k;
    return Json::array({p[0],p[1],p[2],p[3]});
}
int setIndex(std::string_view code) {
    auto it=std::ranges::find(setCodes,code);
    return it==setCodes.end() ? -1 : int(it-setCodes.begin());
}
TyreCompound compoundOf(int id) {
    require(id>=0 && id<13);
    return TyreCompound((id>=3)+(id>=7)+(id>=10));
}
StoredSet::StoredSet() {
    for (int k=0;k<4;++k) tyres[k].pressure=tyres[k].cold=pressure[k];
}
double StoredSet::life() const {
    double peak=0;
    for (auto& t:tyres) for (auto& s:t.tread) peak=std::max(peak,s.wear);
    return 1-peak;
}
double StoredSet::risk() const {
    double worst=0;
    for (auto& t:tyres) {
        worst=std::max({worst,t.risk,t.spot});
        for (auto& s:t.tread) worst=std::max(worst,s.blister);
    }
    return worst;
}
std::string_view StoredSet::damage() const {
    for (auto& t:tyres) if (!t.pressure || t.punctured) return "Puncture";
    for (auto& t:tyres) if (t.leak) return "Air leak";
    if (life()<=0) return "Worn out";
    for (auto& t:tyres) if (t.risk>=1) return "Casing";
    return {};
}
std::string_view StoredSet::status() const {
    if (const auto d=damage(); !d.empty()) return d;
    if (cycles==1 && age<=3.5) return "Scrubbed";
    return age || life()<1 || cycles ? "Used" : "New";
}
Json StoredSet::save() const {
    Json historyLog=Json::array();
    for (auto role:history) historyLog.push_back(runNames.at(unsigned(role)));
    Json temp=Json::array(),wear=temp,grain=temp,blister=temp,spots=temp,riskMap=temp,lock=temp,
         psi=temp,casing=temp,air=temp,leak=temp;
    for (auto& tyre:tyres) {
        for (auto& band:tyre.tread) {
            temp.push_back(band.temperature);wear.push_back(band.wear);
            grain.push_back(band.grain);blister.push_back(band.blister);
        }
        spots.push_back(tyre.spot);riskMap.push_back(tyre.risk);lock.push_back(tyre.sustainedLock);
        psi.push_back(tyre.punctured ? 0. : tyre.pressure);casing.push_back(tyre.carcass);
        air.push_back(tyre.air);leak.push_back(tyre.punctured ? 0. : tyre.leak);
    }
    return Json::object({{"reserve",reserve==Run::practice ? "" : runNames.at(unsigned(reserve))},
        {"history",historyLog},{"cycles",cycles},{"heated",heated},{"age",age},{"km",km},{"setup",savePressure(pressure)},
        {"tread",Json::object({{"temps",temp},{"wear",wear}})},
        {"rubber",Json::object({{"grain",grain},{"blister",blister},{"spots",spots},{"risk",riskMap},{"lock",lock}})},
        {"pressure",Json::object({{"psi",psi},{"carcass",casing},{"air",air},{"leak",leak}})}});
}
StoredSet StoredSet::load(const Json& v) {
    StoredSet s;
    require(v.size()==10 && v["reserve"].as_string()!="practice");
    if (v["reserve"].as_string()!="") s.reserve=session(v["reserve"].as_string());
    for (auto& item:v["history"].as_array()) s.history.push_back(session(item.as_string()));
    s.cycles=v["cycles"].get<unsigned>();s.heated=v["heated"].as_bool();
    s.age=v["age"].as_number();s.km=v["km"].as_number();
    require(s.cycles<1000000000 && s.age>=0 && s.age<1e9 && s.km>=0 && s.km<1e9);
    s.pressure=readPressure(v["setup"]);
    auto& t=v["tread"];auto& r=v["rubber"];auto& p=v["pressure"];
    require(t.size()==2 && r.size()==5 && p.size()==4);
    for (auto& fields:{&t,&r,&p}) for (auto& [k,array]:fields->as_object())
        require(array.is_array() && array.size()==(fields==&t || k=="grain" || k=="blister" ? 12 : 4));
    for (int k=0;k<4;++k) {
        auto& tyre=s.tyres[k];
        for (int j=0;j<3;++j) {
            auto n=k*3+j;
            tyre.tread[j]={reading(t["temps"],n,250),reading(t["wear"],n,1),reading(r["grain"],n,1),reading(r["blister"],n,1)};
        }
        tyre.spot=reading(r["spots"],k,1);tyre.risk=reading(r["risk"],k,1);
        tyre.sustainedLock=reading(r["lock"],k,1);
        tyre.cold=s.pressure[k];tyre.pressure=reading(p["psi"],k,60);
        tyre.punctured=!tyre.pressure;
        tyre.carcass=reading(p["carcass"],k,250);tyre.air=reading(p["air"],k,250);tyre.leak=reading(p["leak"],k,2);
        require(tyre.pressure<=(tyre.cold+14.7)*(tyre.air+273.15)/293.15-14.7+1e-6 && !(tyre.punctured && tyre.leak));
    }
    return s;
}

int Allocation::choose(std::size_t i,TyreCompound compound,Run run,int id,Used exclude,int laps) const {
    const auto& row=sets.at(i);
    using Rank=std::tuple<bool,bool,bool,double,int,double>;
    std::optional<Rank> best;
    int result=-1;
    for (int k=0;k<int(row.size());++k) {
        if ((id!=-1 && id!=k) || k==fitted[i] || compoundOf(k)!=compound || exclude[k]) continue;
        const auto& s=row[k];
        if (!s.available(run)) continue;
        const double life=s.life(),risk=s.risk();
        const bool sound=risk<.65 && life*tyreLife.at(unsigned(compound))>=laps;
        const Rank rank{sound,run!=Run::practice && s.reserve==run,run==Run::practice && sound && s.age>0,
                        life-risk,-int(s.cycles),-s.age};
        if (!best || rank>*best) {best=rank;result=k;}
    }
    return result;
}
void Allocation::reserve(std::size_t i,int id,Run run) {
    require(id!=fitted.at(i) && unsigned(run)<3);
    auto& s=sets.at(i).at(id);
    require(s.damage().empty() || run==Run::practice);
    s.reserve=run;
}
void Allocation::fit(std::size_t i,WheelSystem& wheels,int id,Run run,const Pressure& pressure) {
    auto spec=wheels.setup.tyres;
    spec.mode=TyreMode::stint;
    spec.compound=compoundOf(id); spec.coldPressure=pressure;
    require(validPressure(pressure) && fitted.at(i)<0 && choose(i,spec.compound,run,id)==id);
    auto& item=sets[i][id];
    item.history.push_back(run);
    wheels.fitTyres(spec);
    auto& current=wheels.state;
    current.tyreAge=item.age; current.tyreDistance=item.km*1000;
    current.heatCycles=item.cycles;
    for (int k=0;k<4;++k) {
        auto& t=current.tyres[k];
        const auto& source=item.tyres[k];
        t.spot=source.spot;t.risk=source.risk;
        for (int j=0;j<3;++j) {
            auto temp=t.tread[j].temperature;
            t.tread[j]=source.tread[j];t.tread[j].temperature=temp;
        }
    }
    fitted[i]=id;
}
StoredSet Allocation::current(std::size_t i,const WheelSystem& wheels) const {
    auto id=fitted.at(i);require(compoundOf(id)==wheels.setup.tyres.compound);
    StoredSet item;
    auto& s=wheels.state;
    item.history=sets[i][id].history;
    item.age=s.tyreAge;item.km=s.tyreDistance/1000;
    item.cycles=s.heatCycles;item.heated=s.heated;
    item.pressure=wheels.setup.tyres.coldPressure;
    item.tyres=s.tyres;
    return item;
}
void Allocation::store(std::size_t i,const WheelSystem& wheels,Run run) {
    auto item=current(i,wheels);
    require(!item.history.empty() && item.history.back()==run);
    const int id=fitted[i];
    auto& old=sets[i][id];
    if (run==Run::practice && item.damage().empty() && sameCondition(old,item)) {
        old.history.pop_back();
    } else {
        double mean=0;
        for (auto& t:item.tyres) mean+=t.carcass*.25;
        if (item.heated || mean>=(compoundOf(id)==TyreCompound::wet ? 50 : 65)) ++item.cycles;
        item.heated=false;
        old=std::move(item);
    }
    fitted[i]=-1;
}
Json Allocation::save(const Race* race) const {
    Json rows=Json::array(),active=Json::array();
    for (std::size_t i=0;i<6;++i) {
        Json row=Json::object();
        auto id=fitted[i];
        for (int k=0;k<13;++k) {
            row[setCodes[k]]=k==id && race ? current(i,race->vehicle(i).wheels).save() : sets[i][k].save();
            if (k==id) row[setCodes[k]]["reserve"]="";
        }
        rows.push_back(std::move(row));
        active.push_back(id<0 ? Json{} : Json(setCodes.at(id)));
    }
    return Json::object({{"fitted",active},{"sets",rows}});
}
Allocation Allocation::load(const Json& v) {
    Allocation result;
    require(v.size()==2 && v["sets"].size()==6 && v["fitted"].size()==6);
    for (int i=0;i<6;++i) {
        auto& row=v["sets"].at(i);
        auto& value=v["fitted"].at(i);
        require(row.is_object() && row.size()==13);
        if (!value.is_null()) {result.fitted[i]=setIndex(value.as_string());require(result.fitted[i]>=0);}
        for (int k=0;k<13;++k) {
            auto& item=result.sets[i][k];
            item=StoredSet::load(row[setCodes[k]]);
            if (k==result.fitted[i]) require(item.reserve==Run::practice && !item.history.empty());
            else require(!item.heated);
        }
    }
    return result;
}
} // namespace df
