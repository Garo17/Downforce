#pragma once
#include "race.hpp"
#include <filesystem>
namespace df {class Renderer;}
namespace df::desktop {
class Window;
void reviewAdelaide(Window& window,df::Renderer& renderer,const std::filesystem::path& root,
                    const std::filesystem::path& directory,DriverModel model,bool capture);
void review(Window& window,const std::filesystem::path& root,const std::filesystem::path& directory,
            DriverModel model,const std::filesystem::path& reference={});
}
