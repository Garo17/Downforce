#pragma once

#include "memory.hpp"

namespace df::advice {
// Use schema names so the trainer and the race agree on every column.
consteval std::size_t output(std::string_view name)
{
    for (std::size_t i=0; i<brain::nOutputs; ++i)
        if (brain::outputNames[i]==name) return i;
    throw "Unknown model output";
}
constexpr auto gas = output("gas"), brake = output("brake"), steer = output("steering");
constexpr auto line = output("line"), brakeLead = output("brake_lead"), commit = output("commit");
constexpr auto risk = output("risk"), gap = output("gap"), abandon = output("abandon");
constexpr auto emergency = output("emergency");
constexpr auto shift=output("shift"), correction=output("correction"), defend=output("defend");
constexpr auto aggression=output("steering_aggression"), recovery=output("throttle_recovery");
constexpr auto entry=output("entry_speed");
constexpr std::array trainable{gas,brake,steer,shift,line,brakeLead,correction,commit,defend,risk,gap,
                               abandon,emergency,aggression,recovery,entry};
static_assert(trainable.size()==brain::nOutputs);
} // namespace df::advice
