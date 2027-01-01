#include "learning.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace df::drivers {
namespace {
void check(bool condition)
{
    if (!condition) throw std::invalid_argument("Invalid saved driver experience or route policy.");
}

double value(const Features& head,const Features& x)
{
    return std::clamp(std::inner_product(head.begin(),head.end(),x.begin(),0.),-8.,8.);
}

template<class T> Json encode(const T& values)
{
    if constexpr (std::is_arithmetic_v<T>) return Json(values);
    else {
        Json::Array encoded;
        for (const auto& item:values) encoded.push_back(encode(item));
        return encoded;
    }
}

template<class T> void decode(const Json& document,T& values,double lo,double hi)
{
    if constexpr (std::is_arithmetic_v<T>) {
        values=document.get<T>();
        check(values>=lo && values<=hi);
    } else {
        const auto& array=document.as_array();
        check(array.size()==values.size());
        for (std::size_t i=0;i<values.size();++i) decode(array[i],values[i],lo,hi);
    }
}

} // namespace

Vision adapt(Vision x,int arm)
{
    if (!arm) return x;
    check(arm>0 && arm<arms);
    const double delta=(arm==1 ? -.12 : .075)*std::max(0.,1-std::abs(x[0])-.3*x[4]);
    x[0]=std::clamp(x[0]*(arm==1 ? .97 : 1.03),-2.,2.);
    x[2]=std::clamp(x[2]+delta,-1.,1.);
    x[5]=std::min(1.,x[5]*(arm==1 ? 1.24 : .85));
    return x;
}

double reward(double progress,int contacts,int offroad,int recoveries,int positionGain)
{
    return progress+12*positionGain-32*contacts-.2*offroad-42*recoveries;
}

std::array<float,6> floats(const Vision& x)
{
    std::array<float,6> out;
    std::transform(x.begin(),x.end(),out.begin(),[](double a){return float(a);});
    return out;
}

Features drivingFeatures(const Dense& network,const Vision& input)
{
    std::array<float,32> hidden{};
    check(network.c.size()==hidden.size());
    network.evaluate(floats(input),hidden);
    double norm=0;
    for (double h:hidden) norm+=h*h;
    norm=std::max(1e-6,std::sqrt(norm));
    Features x;
    for (unsigned i=0;i<x.size();++i) x[i]=hidden[i]/norm;
    return x;
}

int RoutePolicy::action(int index,int n,bool inTraffic) const
{
    check(n>0 && index>=0 && index<n);
    return (inTraffic ? traffic : clear)[index*sectors/n];
}

Json RoutePolicy::save() const
{
    return Json::Object{{"circuit",circuit},{"clear",encode(clear)},{"traffic",encode(traffic)}};
}

RoutePolicy RoutePolicy::load(const Json& document)
{
    RoutePolicy result;
    result.circuit=document["circuit"].as_string();
    decode(document["clear"],result.clear,0,arms-1);
    decode(document["traffic"],result.traffic,0,arms-1);
    return result;
}

void Learning::newSession()
{
    for (auto& pending:pending_) pending.touching=false;
}

unsigned long long Learning::windows() const
{
    unsigned long long n=0;
    for (const auto& row:visits_) n=std::accumulate(row.begin(),row.end(),n);
    return n;
}

int Learning::select(bool traffic,int preferred,std::optional<Features> features)
{
    check(preferred>=0 && preferred<arms);
    context_=int(traffic);
    auto& current=pending_[context_];
    if (current.ticks) return current.arm;
    current.features=features;
    const auto& visits=visits_[context_];
    const auto n=std::accumulate(visits.begin(),visits.end(),0ULL);
    int selected=preferred;
    if (n%4==3) {
        selected=int(std::min_element(visits.begin(),visits.end())-visits.begin());
    } else if (n) {
        double best=-std::numeric_limits<double>::infinity();
        for (int i=0;i<arms;++i) {
            const double score=(visits[i] ? scores_[context_][i] : 0.)+(i==preferred ? 2. : 0.)
                +(features ? value(heads_[context_][i],*features) : 0.);
            if (score>best || (score==best && i==preferred)) {
                best=score;
                selected=i;
            }
        }
    }
    return current.arm=selected;
}

void Learning::record(double progress,bool contact,bool offroad,bool recovery,int positionGain)
{
    auto& exp=pending_[context_];
    ++exp.ticks;
    exp.progress+=progress;
    exp.contacts+=contact && !exp.touching;
    exp.touching=contact;
    exp.offroad+=int(offroad);
    exp.recoveries+=int(recovery);
    exp.passes+=positionGain;
    if (exp.ticks<windowTicks) return;
    const int arm=exp.arm;
    auto& visits=visits_[context_][arm];
    check(visits<std::numeric_limits<unsigned>::max());
    ++visits;
    auto& score=scores_[context_][arm];
    const double outcome=reward(exp.progress,exp.contacts,exp.offroad,exp.recoveries,exp.passes);
    if (exp.features) {
        auto& head=heads_[context_][arm];
        const double error=outcome-(visits>1 ? score : exp.progress)-value(head,*exp.features);
        const double step=.14*std::clamp(error,-24.,24.);
        for (unsigned i=0;i<head.size();++i)
            head[i]=std::clamp(.995*head[i]+step*(*exp.features)[i],-8.,8.);
    }
    score+=(outcome-score)/std::min(8u,visits);
    exp={};
    exp.arm=arm;
    exp.touching=contact;
}

Json Learning::save() const
{
    Json::Array pending;
    for (auto& e:pending_) {
        Json::Array row{e.arm,e.ticks,e.progress,e.contacts,e.offroad,e.recoveries,e.passes,e.touching};
        if (e.features) row.push_back(encode(*e.features));
        pending.emplace_back(std::move(row));
    }
    Json::Object result{{"scores",encode(scores_)},{"visits",encode(visits_)},{"context",context_},
                        {"pending",std::move(pending)}};
    if (heads_!=Heads{}) result["heads"]=encode(heads_);
    return result;
}

Learning Learning::load(const Json& document)
{
    Learning result;
    if (document.is_null() || (document.is_object() && document.empty())) return result;
    for (const auto& [name,item]:document.as_object()) {
        check(name=="scores" || name=="visits" || name=="context" || name=="pending" || name=="heads");
    }
    const double max=std::numeric_limits<double>::max();
    decode(document["scores"],result.scores_,-max,max);
    decode(document["visits"],result.visits_,0,std::numeric_limits<unsigned>::max());
    decode(document["context"],result.context_,0,1);
    if (auto heads=document.find("heads")) decode(*heads,result.heads_,-8,8);
    const auto& pending=document["pending"].as_array();
    check(pending.size()==2);
    for (unsigned i=0;i<2;++i) {
        const auto& row=pending[i].as_array();
        check(row.size()==8 || row.size()==9);
        auto& e=result.pending_[i];
        decode(row[0],e.arm,0,arms-1);
        decode(row[1],e.ticks,0,windowTicks-1);
        decode(row[2],e.progress,-max,max);
        decode(row[3],e.contacts,0,e.ticks);
        decode(row[4],e.offroad,0,e.ticks);
        decode(row[5],e.recoveries,0,e.ticks);
        decode(row[6],e.passes,-5.*e.ticks,5.*e.ticks);
        e.touching=row[7].as_bool();
        if (row.size()==9 && !row[8].as_array().empty())
            decode(row[8],e.features.emplace(),0,1);
    }
    return result;
}

} // namespace df::drivers
