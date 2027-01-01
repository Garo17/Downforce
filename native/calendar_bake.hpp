#pragma once

#include <filesystem>

namespace df::calendar {

void build(const std::filesystem::path& newDirectory);
void compare(const std::filesystem::path& generated, const std::filesystem::path& reference);

} // namespace df::calendar
