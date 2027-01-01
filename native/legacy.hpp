#pragma once

#include "journal.hpp"

namespace df::legacy {
enum class Kind { none, practice, qualifying, race, desk, unsupported };
enum class SupportContinuation { office, enterRound, one, all };
Kind kind(const career::SessionSpec& entry);
std::optional<SupportContinuation> supportContinuation(const career::SessionSpec& entry);
void check(const career::SessionSpec& entry);

namespace detail {
SessionChoice deskPlan(const Json& source,int laps);
RunReport deskGrid(const Json& grid,unsigned seed,const Allocation& stock);
}

struct Anchor {
    static void apply(Weekend& weekend,const Json& origin);
private:
    static void race(Weekend& weekend,const Json& checkpoint);
    static void restoreDesk(Weekend& weekend,const Json& checkpoint);
};

// Conversion to native physics must be confirmed before calling this function.
// It does not write to either save directory. Save the returned journal through
// the ordinary native save transaction after accepting the migrated state.
journal::Recording resume(career::SessionSpec entry,Venue venue,DriverModel model,
                          std::stop_token stop={});
} // namespace df::legacy
