#include "journal.hpp"
#include <algorithm>
#include <cmath>

namespace df::journal {
namespace {
void require(bool ok) {if (!ok) throw std::invalid_argument("Invalid driving input or session setup.");}
bool same(const Input& a,const Input& b) {
    return a.gas==b.gas && a.brake==b.brake && a.steer==b.steer && a.shift==b.shift &&
           a.automatic==b.automatic && a.requestedGear==b.requestedGear;
}
Json seats(const std::array<int,2>& row) {return Json::array({row[0],row[1]});}
std::array<int,2> seats(const Json& data,int low,int high) {
    require(data.is_array() && data.size()==2);
    auto a=data.at(0).get<int>(),b=data.at(1).get<int>();
    require(a>=low && a<=high && b>=low && b<=high);
    return {a,b};
}
}
void Tape::push(Input in,std::uint64_t count) {
    require(in.gas>=0 && in.gas<=1 && in.brake>=0 && in.brake<=1 && in.steer>=-1 && in.steer<=1 &&
            in.shift>=-1 && in.shift<=1 && (!in.requestedGear || (*in.requestedGear>=-1 && *in.requestedGear<=6)));
    require(count>0 && count<=tickLimit-length_);
    if (!frames_.empty() && same(frames_.back().input,in)) frames_.back().length+=count;
    else frames_.push_back({count,in});
    length_+=count;
}
Json Tape::save() const {
    auto out=Json::array();out.as_array().reserve(frames_.size());
    for (const auto& span:frames_) {
        const auto& in=span.input;
        out.push_back(Json::array({span.length,in.gas,in.brake,in.steer,in.shift,in.automatic,
            in.requestedGear ? Json(*in.requestedGear) : Json{}}));
    }
    return out;
}
Tape Tape::load(const Json& rows,std::uint64_t length) {
    require(length<=tickLimit && rows.is_array() && rows.size()<=length);
    Tape result;
    for (const auto& row:rows.as_array()) {
        require(row.is_array() && row.size()==7);
        Input input{row.at(1).as_number(),row.at(2).as_number(),row.at(3).as_number(),row.at(4).get<int>(),row.at(5).as_bool()};
        if (!row.at(6).is_null()) input.requestedGear=row.at(6).get<int>();
        result.push(input,row.at(0).as_unsigned());
    }
    require(result.length_==length);return result;
}

Json View::save() const {
    require(focus>=0 && focus<6 && (rate==1 || rate==2 || rate==4 || rate==8 || rate==16) && camera>=0 && camera<=63);
    return Json::object({{"focus",focus},{"rate",rate},{"camera",camera},{"overview",overview}});
}
View View::load(const Json& data) {
    View result{data["focus"].get<int>(),data["rate"].get<int>(),data["camera"].get<int>(),data["overview"].as_bool()};
    require(result.save()==data);
    return result;
}
Json stops(const Strategy& plan) {
    auto rows=Json::array();
    for (auto& stop:plan) rows.push_back(stop.save());
    return rows;
}
Strategy stops(const Json& data) {
    require(data.is_array() && data.size()<=5);
    Strategy plan;
    for (const auto& row:data.as_array()) plan.push_back(PitStop::load(row));
    return plan;
}
Json orders(const DriverOrder& plan,bool loan) {
    return Json::array({plan.pace,plan.mixture,int(plan.tactic),plan.saveOil,loan});
}
Json choice(const SessionChoice& s) {
    auto& plan=s.strategy;
    auto data=Json::object({{"run",int(s.run)},{"laps",s.laps},{"hour",s.hour},{"seat",s.seat ? Json(*s.seat) : Json()},
        {"sky",s.sky ? Json(int(*s.sky)) : Json()},{"release",seats(s.release)},{"tyre",seats(s.tyre)},
        {"set",seats(s.set)},{"pace",seats(s.pace)},{"crew",plan.crew ? plan.crew->save() : Json{}},
        {"pressure",Json::array({savePressure(s.pressure[0]),savePressure(s.pressure[1])})},
        {"plans",Json::array({stops(plan.plans[0]),stops(plan.plans[1])})},{"mixtures",seats(plan.mixtures)},
        {"delegate",plan.delegate},{"safety_car",s.safetyCar}});
    if (s.periodTiming) data["period_timing"]=s.forwardBoardCrossings?Json(2):Json(true);
    if (s.marshalRecovery) data["marshal_recovery"]=true;
    if (s.gridSequence) {
        auto rows=Json::array();
        for (auto& p:s.launch) rows.push_back(p?Json::array({p->style,p->rpm,p->bite}):Json{});
        data["start"]=Json::array({s.formation,std::move(rows)});
    }
    return data;
}
SessionChoice choice(const Json& data) {
    SessionChoice result;
    auto run=data["run"].get<unsigned>();
    require(run<=2);result.run=Run(run);
    result.laps=data["laps"].get<int>();result.hour=data["hour"].get<int>();
    require(result.laps>0 && result.laps<=50 && result.hour>=-1 && result.hour<=23);
    if (!data["seat"].is_null()) {
        result.seat=data["seat"].get<std::size_t>();
        require(*result.seat<2 && result.run!=Run::qualifying);
    }
    if (!data["sky"].is_null()) {
        auto sky=data["sky"].get<unsigned>();require(sky<weatherNames.size());result.sky=Sky(sky);
    }
    result.release=seats(data["release"],0,2);result.tyre=seats(data["tyre"],-1,3);
    result.set=seats(data["set"],-1,12);result.pace=seats(data["pace"],-1,2);
    result.strategy.mixtures=seats(data["mixtures"],0,2);
    require(data["pressure"].size()==2 && data["plans"].size()==2);
    for (int i=0;i<2;++i) {
        result.pressure[i]=readPressure(data["pressure"].at(i));
        result.strategy.plans[i]=stops(data["plans"].at(i));
    }
    if (!data["crew"].is_null()) result.strategy.crew=Mechanics::load(data["crew"]);
    result.strategy.delegate=data["delegate"].as_bool();
    result.safetyCar=data["safety_car"].as_bool();
    result.marshalRecovery=data.value("marshal_recovery",false);
    if (const auto* period=data.find("period_timing")) {
        result.forwardBoardCrossings=!period->is_bool();
        if (result.forwardBoardCrossings) require(period->get<int>()==2);
        result.periodTiming=result.forwardBoardCrossings || period->as_bool();
    } else result.periodTiming=result.forwardBoardCrossings=false;
    result.gridSequence=data.contains("start");
    if (result.gridSequence) {
        const auto& start=data["start"];
        require(start.is_array() && start.size()==2 && start.at(1).is_array() && start.at(1).size()==2);
        result.formation=start.at(0).as_bool();
        for (int i=0;i<2;++i) {
            auto& row=start.at(1).at(i);
            if (row.is_null()) continue;
            require(row.is_array() && row.size()==3);
            LaunchPlan p{row.at(0).get<int>(),row.at(1).get<int>(),row.at(2).get<int>()};
            require(p.style>=0 && p.style<=2 && p.rpm>=3000 && p.rpm<=8500 && p.rpm%250==0 &&
                    p.bite>=30 && p.bite<=70 && p.bite%5==0);
            result.launch[i]=p;
        }
    }
    require(data.size()==(result.gridSequence?16u:15u)+std::size_t(data.contains("period_timing"))+
                         std::size_t(data.contains("marshal_recovery")));
    return result;
}
} // namespace df::journal
