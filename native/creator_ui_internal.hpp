#pragma once

#include "front.hpp"

namespace df::ui::creator {

struct Input {
    fs::path source;
    int columns=0, rows=0;
    std::vector<std::uint8_t> paint;
};

struct Routes {
    std::map<fs::path,Json> session;
};

std::string pathText(const fs::path& path);
fs::path sibling(const fs::path& base, std::string_view suffix);
Circuit readPaint(const Input& input, const fs::path& home);
Circuit saveLayout(const Input& input, const Circuit& route, const fs::path& destination);
void saveDesignViews(const fs::path& source, const fs::path& destination);

struct Pack {
    career::Config settings;
    fs::path source;
};

Pack readPack(const fs::path& path);
std::size_t checkPack(const Pack& pack, const fs::path& circuits, const fs::path& home);
void exportPack(const Pack& pack, const fs::path& circuits, const fs::path& home, const fs::path& destination);
void installPack(const Pack& pack, const fs::path& circuits, const fs::path& home);

}
