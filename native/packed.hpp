#pragma once

#include "arrays.hpp"

namespace df::packed {

npz::Bytes compress(std::span<const std::uint8_t> bytes);
npz::Bytes expand(std::span<const std::uint8_t> bytes,std::size_t expected);
std::string base64(std::span<const std::uint8_t> bytes);
npz::Bytes unbase64(std::string_view text);
std::string encode(std::span<const float> values);
std::vector<float> decode(std::string_view text,std::size_t count);

} // namespace df::packed
