#pragma once
#include <cstdint>
#include <filesystem>
#include <vector>

namespace df {
struct PngImage {
    int columns=0,rows=0;
    std::vector<std::uint8_t> rgba;
};
PngImage loadPng(const std::filesystem::path& path, unsigned maxColumns=0);
}
