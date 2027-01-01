#pragma once

#include "export_image.hpp"

#include <memory>

namespace df::asset_export {

class FontSession {
    struct Data;
    std::unique_ptr<Data> data_;
public:
    explicit FontSession(const std::filesystem::path& folder);
    ~FontSession();
    FontSession(const FontSession&) = delete;
    FontSession& operator=(const FontSession&) = delete;

    Image glyphs(std::string_view label, std::wstring_view family, int height,
                 bool bold, bool italic, Ink ink) const;
    static const FontSession& current();
};

} // namespace df::asset_export
