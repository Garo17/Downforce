#pragma once

#include <cstddef>
#include <string_view>
#include <string>

namespace df {class Race;}
namespace df::ui {
struct Front;
struct Box;

bool driveEnter(Front& front,std::string_view action);
bool drivePage(Front& front);
void driveUpdate(Front& front,double dt);
bool driveKey(Front& front,int code);
bool driveRender(Front& front,int width,int height);
void drawSoftwareRace(Front&,const Race&,Box area,std::size_t focus);
void driveBlur(Front& front);
std::string driveRecordKey(Front& front);
}
