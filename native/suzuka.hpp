#pragma once

#include "track_probe.hpp"
#include "live.hpp"

#include <algorithm>

namespace df::suzuka {

std::shared_ptr<research::Exhibition> demonstration(const Course& course,DriverModel drivers);

// Keep the exhibition DF-89s, their car numbers and the player's seat. The
// learned Adelaide replay is indexed by station and cannot drive this layout.
inline RaceSettings field(const std::vector<Node>& nodes,const std::shared_ptr<const TrackProbe>& track,int count)
{
    RaceSettings settings;
    settings.track=track;
    auto pack=std::make_shared<drivers::PackSettings>();
    pack->duel=count==2;
    // Leave braking room in a crowded field. A single car can use all
    // the road on exit, and carry more speed into the fast corners.
    const auto pace=count>2?drivers::Plan::Pace{80.,10.7,6.5,true}:
                    count==2?drivers::Plan::Pace{80.,12.,7.5}:drivers::Plan::Pace{82.,13.,8.};
    pack->plan=std::make_shared<drivers::Plan>(nodes,track.get(),pace);
    if (count==26)
        settings.grid={9,16,14,8,12,15,18,21,10,17,22,23,11,7,24,13,26,20,19,28,29,25,30,31,27,32};
    for (int i=0;i<count;++i) {
        const int number=i+7;
        const auto place=std::find(settings.grid.begin(),settings.grid.end(),number)-settings.grid.begin();
        drivers::Assignment driver;
        driver.pace=1.-.002*double(place);
        pack->assignments.push_back(driver);
        settings.entries.push_back(VehicleSetup::adelaide(number,count>2));
    }
    settings.pack=std::move(pack);
    if (count>1) {
        auto live=std::make_shared<LiveSettings>();
        live->marshalRecovery=true;
        settings.live=std::move(live);
    }
    return settings;
}
} // namespace df::suzuka
