#include "pit_crew.hpp"
#include "random_stream.hpp"

#include <algorithm>
#include <cmath>
#include <span>

namespace df {
namespace {
constexpr double up=.104,loose=.235,exchange=.5,seated=.75,locked=.905,down=.934,deploy=3.6;
constexpr std::array phases{0.,up,loose,exchange,seated,locked,down,1.};
constexpr std::array chassis{0.,up,locked,down,1.};

double delay(unsigned k)
{
    if (k==12) return .64;
    return (k==13 || (k<12 && (k/3)%2) ? 1.32 : 0.)+(k<12 && k%3==0 ? .24 : 0.);
}

double readyTime(unsigned k,double speed)
{
    return delay(k)+(deploy-delay(k)-(k<12 && k%3==1 ? .22 : 0.))/speed;
}

double interpolate(double value,std::span<const double> source,std::span<const double> target)
{
    if (value<=source.front()) return target.front();
    if (value>=source.back()) return target.back();
    const auto i=std::upper_bound(source.begin(),source.end(),value)-source.begin();
    return std::lerp(target[i-1],target[i],(value-source[i-1])/(source[i]-source[i-1]));
}

Correction retry(int id)
{
    if (id==14) return {"Recheck wheel signals",0,.65,.977,.939};
    if (id>=12) return {"Reposition jack",0,.70,.046,.012};
    if (id%3==1) return {"Regrip old tyre",0,.95,.352,.303};
    if (id%3==2) return {"Realign new tyre",0,1.20,.685,.606};
    const auto impact=std::array{.790,.831,.845,.806}[id/3];
    return {"Reseat socket",0,.85,impact+.012,impact-.036};
}

int operatorFor(int index,int stage)
{
    return index*3+std::array{1,2,0}[stage-2];
}
} // namespace

PitCrew::PitCrew(unsigned raceSeed,int team) : carrierSpeed(100),seed(raceSeed)
{
    RandomStream rng("pit-crew/"+std::to_string(seed)+"/"+std::to_string(team));
    for (unsigned k=0;k<speed.size();++k) {
        speed[k]=rng.uniform(.8,1.2);
        ready=std::max(ready,readyTime(k,speed[k]));
        returnTime=std::max(returnTime,deploy/speed[k]);
        if (k<12 && k%3) carrierSpeed=std::min(carrierSpeed,speed[k]);
    }
}

double PitCrew::outbound(unsigned k,double elapsed) const
{
    return elapsed>=readyTime(k,speed.at(k)) ? deploy : delay(k)+std::max(0.,elapsed-delay(k))*speed[k];
}

double PitCrew::homeward(unsigned k,double elapsed) const
{
    return std::max(0.,deploy-elapsed*speed.at(k));
}

double PitCrew::deployed(unsigned k,double elapsed,bool returning) const
{
    if (returning) return homeward(k,elapsed)/deploy;
    // Outbound uses the choreography clock. Removers finish their run
    // before the last hold, and each job starts at its own cue.
    const double start=delay(k),end=deploy-(k<12 && k%3==1 ? .22 : 0.);
    return std::clamp((outbound(k,elapsed)-start)/(end-start),0.,1.);
}

ServiceSchedule PitCrew::schedule(int number,int visit,double baseline,double chance) const
{
    ServiceSchedule s;
    const std::string key="pit-mistake/"+std::to_string(seed)+"/"+std::to_string(number)+"/"+std::to_string(visit)+"/";
    if (!(baseline>0 && chance>=0 && chance<=1) || !std::ranges::all_of(speed,[](double d){return d>0;}))
        throw std::invalid_argument("Invalid pit crew work rate.");
    auto job=[&](int k,double start,double a,double b) {
        double end=start+baseline*(b-a)/speed[k];
        if (number && visit && RandomStream(key+std::string(crewJobs[k])).unit()<chance) {
            auto request=retry(k);
            const auto extra=request.end/speed[k];
            request.start=start+baseline*(request.point-a)/speed[k];
            request.end=request.start+extra;
            s.retries[k]=request;
            end+=extra;
        }
        return end;
    };
    for (int k=0;k<2;++k) s.jack[k]=job(12+k,0,0,up);
    s.raised=std::max(s.jack[0],s.jack[1]);
    for (int i=0;i<4;++i) {
        const int gun=i*3;
        const double offStart=s.raised+baseline*(loose-up)/speed[gun];
        const double off=s.finished[gun+1]=job(gun+1,offStart,loose,exchange);
        const double on=s.finished[gun+2]=job(gun+2,off,exchange,seated);
        const double tight=s.finished[gun]=job(gun,on,seated,locked);
        s.corner[i]={0.,s.raised,offStart,off,on,tight};
        s.secured=std::max(s.secured,tight);
    }
    for (int k=12;k<=13;++k) s.finished[k]=s.secured+baseline*(down-locked)/speed[k];
    s.lowered=std::max(s.finished[12],s.finished[13]);
    s.duration=s.finished[14]=job(14,s.lowered,down,1.);
    s.ticks=unsigned(std::ceil(s.duration*120-1e-9));
    return s;
}

double ServiceSchedule::motion(int job,double time,double start,double end,double first,double last) const
{
    if (const auto& correction=retries[job]) {
        const auto& c=*correction;
        const auto length=c.end-c.start;
        if (time>=c.start && time<=c.end) {
            const auto t=1-std::abs(2*(time-c.start)/length-1);
            return std::lerp(c.point,c.reset,t*t*(3-2*t));
        }
        if (time>c.end) time-=length;
        end-=length;
    }
    return std::lerp(first,last,std::clamp((time-start)/(end-start),0.,1.));
}

double ServiceSchedule::liftFraction(double phase)
{
    const auto ease=[phase](double from,double to) {
        const auto t=std::clamp((phase-from)/(to-from),0.,1.);
        return t*t*(3-2*t);
    };
    return ease(.052,up)-ease(locked,.929);
}

double ServiceSchedule::phase(double time) const
{
    if (time<raised) return std::min(motion(12,time,0,jack[0],0,up),motion(13,time,0,jack[1],0,up));
    return interpolate(time,std::array{0.,raised,secured,lowered,duration},chassis);
}

double ServiceSchedule::chiefPhase(double time) const
{
    return time<lowered ? phase(time) : motion(14,time,lowered,duration,down,1.);
}

double ServiceSchedule::cornerPhase(int index,double time) const
{
    if (time<raised || time>=secured) return phase(time);
    const auto& clock=corner.at(index);
    const auto stage=int(std::upper_bound(clock.begin(),clock.end(),time)-clock.begin())-1;
    if (stage>=5) return locked;
    if (stage<2) return interpolate(time,clock,std::span(phases).first(6));
    return motion(operatorFor(index,stage),time,clock[stage],clock[stage+1],phases[stage],phases[stage+1]);
}

double ServiceSchedule::cue(double value,std::optional<unsigned> index) const
{
    if (index && value<=locked) {
        const auto& clock=corner.at(*index);
        const int stage=int(std::upper_bound(phases.begin(),phases.end(),value)-phases.begin())-1;
        if (stage>=2 && stage<5) {
            if (const auto& c=retries[operatorFor(*index,stage)]) {
                const auto dt=c->end-c->start;
                return std::lerp(clock[stage],clock[stage+1]-dt,(value-phases[stage])/(phases[stage+1]-phases[stage]))
                    +(value>c->point ? dt : 0.);
            }
        }
        return interpolate(value,std::span(phases).first(6),clock);
    }
    return interpolate(value,chassis,std::array{0.,raised,secured,lowered,duration});
}

Json ServiceSchedule::jobs() const
{
    Json::Object data;
    for (std::size_t i=0;i<crewJobs.size();++i) data[std::string(crewJobs[i])]=finished[i];
    return data;
}

Json ServiceSchedule::corrections() const
{
    Json::Object data;
    for (std::size_t i=0;i<retries.size();++i) if (auto& c=retries[i])
        data[std::string(crewJobs[i])]=Json::object({{"action",c->action},{"start",c->start},{"end",c->end},
                                                   {"point",c->point},{"reset",c->reset}});
    return data;
}
} // namespace df
