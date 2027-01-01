#pragma once
#include "research_senses.hpp"
#include "research_adaptive.hpp"

namespace df::research::sensing {

// Use the same delayed observations as the driver. Keep the selected side
// while passing, but recheck clearance on every decision.
struct Recovery {
    int side = 0, obstacle = -1;
    unsigned backingUntil = 0, retryAfter = 0;
    double startX = 0., startY = 0., reverseLimit = 0.;
    unsigned lastMotion = 0;
    double anchorX = 0., anchorY = 0.;
    bool repositioned = false;
    int blockedBy = -1;

    // A metre of actual movement earns up to four more seconds. Only the
    // race's forward progress marker can reset the 20-second hard limit.
    void trackMotion(unsigned tick,double x,double y) {
        if (!tick || std::hypot(x-anchorX,y-anchorY)>=1.) {
            anchorX=x;
            anchorY=y;
            lastMotion=tick;
        }
    }
    bool stranded(unsigned tick,unsigned moved) const {
        return tick-moved>=1200 && (tick-moved>=2400 || tick-lastMotion>=480);
    }

    bool reverse(unsigned source,const Course& course,const Frame& frame,int index,int stationarySince,
                 int gear,std::span<const float> memory,std::span<const float> weights,Input& input) {
        const auto& self=frame.cars[index];
        const auto& car=self.motion;
        const double speed=std::hypot(car.vx,car.vy);
        const bool backing=backingUntil!=0;
        if (!backing && gear>0 && (source<retryAfter || speed>.45 || stationarySince<0 ||
                                   int(source)-stationarySince<60)) return false;
        const double dx=std::cos(car.heading),dy=std::sin(car.heading);
        double gap=10.,offset=0.;
        int nearest=-1;
        for (int j=0;j<driversCount;++j) {
            if (j==index || frame.cars[j].removed) continue;
            const auto& other=frame.cars[j].motion;
            const double x=other.x-car.x,y=other.y-car.y;
            const double ahead=x*dx+y*dy,lateral=y*dx-x*dy;
            if (ahead>0. && ahead<gap && std::abs(lateral)<2. &&
                std::hypot(other.vx,other.vy)<1.5) {
                gap=ahead;
                offset=lateral;
                nearest=j;
            }
        }
        const bool wallAhead=self.lastWallTick>=0 && int(source)-self.lastWallTick<=24;
        const bool blocked=gap<7.5;
        const double travel=backing ? std::hypot(car.x-startX,car.y-startY) : 0.;
        const double stopped=stationarySince<0 ? 0. : std::min(3.,(int(source)-stationarySince)*tickSeconds);
        const std::array<float,8> cues{1.f,float(stopped),float(wallAhead),float(blocked),float(backing),
                                      float(travel/10.),float(speed/2.5),float(offset/2.)};
        std::array<float,3> out{};
        for (int row=0;row<3;++row) {
            const auto w=weights.subspan(row*reverseWidth,reverseWidth);
            for (size_t j=0;j<cues.size();++j) out[row]+=w[j]*cues[j];
            for (size_t j=0;j<memory.size();++j) out[row]+=w[cues.size()+j]*memory[j];
        }
        if (!backing && gear>0) {
            if ((!wallAhead && !blocked) || out[0]<=0 || !rearClear(course,frame,index)) return false;
            startX=car.x;
            startY=car.y;
            // A car directly in front needs turning room for the passing
            // line. A wall only needs a short pull-back to free the nose.
            reverseLimit=blocked ? std::clamp(14.5-gap,2.5,10.) : 2.5;
            blockedBy=blocked ? nearest : -1;
            backingUntil=source+(blocked ? 840 : 240);
            retryAfter=backingUntil+360;
        }
        const bool cleared=blockedBy>=0 && (frame.cars[blockedBy].removed ||
            std::hypot(frame.cars[blockedBy].motion.vx,frame.cars[blockedBy].motion.vy)>=1.5);
        if (out[0]<=0 || source>=backingUntil || cleared || travel>=reverseLimit || speed>2.5 ||
            !rearClear(course,frame,index)) {
            backingUntil=0;
            input={0.,.65,0.,0,false,{}};
            if (speed<.35) input.requestedGear=1;
        } else {
            const double gas=std::clamp(double(out[1]),0.,.45)*unit((1.85-speed)/1.4);
            input={gear==-1 ? gas : 0.,
                   0.,std::clamp(double(out[2]),-.65,.65),0,false,-1};
            if (gear==-1) repositioned=true;
        }
        return true;
    }

    bool rearClear(const Course& course, const Frame& frame, int index) const {
        const auto& self = frame.cars[index];
        const auto& car = self.motion;
        const double dx = std::cos(car.heading), dy = std::sin(car.heading);
        for (int j=0; j<driversCount; ++j) {
            if (j==index || frame.cars[j].removed) continue;
            const auto& other = frame.cars[j].motion;
            const double x = other.x-car.x, y = other.y-car.y;
            const double rear = -dx*x-dy*y;
            const double closing = std::max(0.,dx*other.vx+dy*other.vy);
            if (rear > -1. && rear < 9.+closing && std::abs(dx*y-dy*x) < 3.+std::abs(dx*other.vy-dy*other.vx))
                return false;
        }
        for (double back=2.4; back<=5.5; back+=.4)
            for (double lateral : {-1.1,0.,1.1})
                if (course.barrier(car.x-dx*back-dy*lateral,car.y-dy*back+dx*lateral,self.roadHeight))
                    return false;
        return true;
    }

    bool wall(unsigned source, const Course& course, const Frame& frame, int index,
              int stationarySince, int gear, Input& input) {
        const auto& self = frame.cars[index];
        const auto& car = self.motion;
        const double speed = std::hypot(car.vx,car.vy);
        if (!backingUntil && gear>0) {
            if (source < retryAfter || speed>.45 || stationarySince<0 || int(source)-stationarySince<120 ||
                self.lastWallTick<0 || int(source)-self.lastWallTick>24 || !rearClear(course,frame,index)) return false;
            startX = car.x;
            startY = car.y;
            backingUntil = source+180;
            retryAfter = source+600;
        }
        // Stop before reselecting first. Never allow the normal shift network
        // to shift through neutral during a recovery.
        if (source >= backingUntil || std::hypot(car.x-startX,car.y-startY)>=1.65 ||
            speed>2.5 || !rearClear(course,frame,index)) {
            backingUntil = 0;
            input = {0.,.65,0.,0,false,{}};
            if (speed<.35) input.requestedGear=1;
        } else {
            input = {gear==-1 && speed<1.9 ? .30 : 0.,0.,0.,0,false,-1};
        }
        return true;
    }

    void manoeuvre(const Course& course, const Frame& frame, int index,
                   const Targets& craft, double& check, double& target) {
        const auto& self = frame.cars[index];
        const double speed = self.motion.speed;
        if (speed>=10.) repositioned=false;
        if (speed<(repositioned ? -.35 : 0.) || speed>=22.) { side=0; return; }
        const auto ego = course.motion(self);
        double gap = 37., centre = 0.;
        int next = -1;
        for (int j=0; j<driversCount; ++j) {
            if (j==index || frame.cars[j].removed) continue;
            const auto& other = frame.cars[j];
            const double d = std::remainder(other.progress-self.progress,double(courseMetres));
            const bool alongside = side && obstacle==j && d>=-5.;
            if (d<gap && (alongside || d>=0.) && std::hypot(other.motion.vx,other.motion.vy)<1.5 &&
                (alongside || std::abs(course.motion(other).offset-ego.offset)<2.6)) {
                next=j;
                gap=d;
                centre=course.motion(other).offset;
            }
        }
        if (next<0 || (gap<6. && (!side || obstacle!=next))) { side=0; return; }
        // A full blockage must still command a stop. A route must fit the
        // car past the obstacle and leave room to steer into it.
        auto clear = [&](double lane) {
            for (int s=0; s<=int(gap)+6; ++s) {
                const auto& p=course.road.points[course.wrap(self.progress+s)];
                if (lane < 1.45-p.left || lane > p.right-1.45) return false;
            }
            for (int j=0; j<driversCount; ++j) {
                if (j==index || frame.cars[j].removed) continue;
                const auto& other=frame.cars[j];
                const auto rel=course.motion(other);
                const double d=std::remainder(other.progress-self.progress,double(courseMetres));
                if (d < -6.-std::max(0.,rel.forward-speed) || d>gap+19.) continue;
                const auto& p=course.road.points[course.wrap(other.progress)];
                const double width=2.35+1.35*std::abs(p.dx*std::sin(other.motion.heading)-p.dy*std::cos(other.motion.heading));
                const double path=ego.offset+(lane-ego.offset)*unit((d-1.)/std::max(1.,gap-5.));
                if (std::abs(rel.offset-lane)<width ||
                    (d>gap+.5 && std::abs(rel.offset-path)<width)) return false;
                if (j!=next && d<gap && std::abs(rel.offset-path)<width) return false;
            }
            return true;
        };
        const int preferred = side ? side : (std::abs(ego.offset-centre)>.45 ?
            (ego.offset>centre ? 1 : -1) : (craft.lateral<0. ? -1 : 1));
        const bool committed=side && obstacle==next && gap<8.;
        const auto& wreck=frame.cars[next].motion;
        const auto& road=course.road.points[course.wrap(self.progress+gap)];
        const double cross=std::abs(road.dx*std::sin(wreck.heading)-road.dy*std::cos(wreck.heading));
        side=0;
        for (int sign : {preferred,-preferred}) {
            if (committed && sign!=preferred) break;
            const double lane=centre+sign*(3.55+1.05*cross);
            if (!clear(lane)) continue;
            side=sign;
            obstacle=next;
            const double blend=unit((22.-speed)/8.);
            target=std::lerp(target,lane,blend);
            // Preserve braking if too close to turn. Below walking speed,
            // admit a controlled crawl only with a reachable gap.
            const double room=gap-bodyLength;
            const bool pastNose=repositioned && sign*(ego.offset-centre)>2.4+1.35*cross;
            if (pastNose || room>2.2*std::abs(lane-ego.offset)+.8)
                check*=1.-.91*unit((4.-speed)/2.);
            break;
        }
    }
};

} // namespace df::research::sensing
