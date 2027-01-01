#pragma once
#include "scene.hpp"

namespace df {
// Only the route prefix is needed when running without a graphics context.
inline std::vector<Node> readRoute(const std::filesystem::path& path)
{
    Reader in(path);
    static_assert(sizeof(Node)==20);
    auto nodes=in.array<Node>(in.count(100000));
    Reader::require(nodes.size()>=3);
    return nodes;
}
} // namespace df
