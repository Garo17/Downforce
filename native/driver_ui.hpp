#pragma once

#include <string_view>

namespace df::ui {
struct Front;

bool driverEnter(Front& front,std::string_view action);
bool driverPage(Front& front);
bool driverLive(Front& front,int key);
void driverWeekendLinks(Front& front);
}
