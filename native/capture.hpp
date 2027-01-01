#pragma once
#include <cstdint>
#include <filesystem>
#include <span>
namespace df::desktop {
void capturePng(const std::filesystem::path& path,int width,int height);
void capturePng(const std::filesystem::path& path,int width,int height,std::span<const std::uint32_t> pixels);
void convertPpm(const std::filesystem::path& source,const std::filesystem::path& destination);
}
