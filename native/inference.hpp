#pragma once

#include <span>

namespace df::inference {

// Callers check tensor shapes and model weights before inference. The output
// must be separate from the inputs. Only these arithmetic loops use fast math.
void product(std::span<const float> input, std::span<const float> weights,
             std::span<const float> bias, float* output, bool relu);
void matrix(std::span<const float> weights, std::span<const float> input,
            std::span<const float> bias, std::span<float> output, bool relu = false);
void addInputs(std::span<const float> weights, std::span<const float> input,
               std::span<float> output);

} // namespace df::inference
