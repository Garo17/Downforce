#pragma once

#include <filesystem>
#include <string_view>

namespace df { class Circuit; }

namespace df::ui {
struct Front;

bool creatorEnter(Front& front, std::string_view action);
bool creatorPage(Front& front);
bool creatorKey(Front& front, int key, bool repeat);
bool creatorCharacter(Front& front, wchar_t symbol);
void creatorImport(Front& front, const std::filesystem::path& path);
void creatorApplyEdits(Front& front, Circuit& circuit);
}
