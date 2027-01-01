#pragma once
#include <string_view>

namespace df::ui {
struct Front;
bool paddockPage(Front& f);
bool paddockEnter(Front& f,std::string_view route);
}
