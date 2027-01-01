#pragma once
#include "vehicle.hpp"
#include <string_view>

namespace df::career {struct SessionSpec;}

namespace df::ui {
struct Front;

bool worksEnter(Front& f, std::string_view page);
bool worksPage(Front& f);
void worksUpdate(Front& f);
void weekendEngineering(Front& f,bool briefing);
VehicleSetup worksExhibition(Front& f, int seat);
void worksExhibitionGrid(Front& f, career::SessionSpec& spec);
}
