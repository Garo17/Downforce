#include "memory.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>
#include <string>

namespace {

using namespace df::brain;
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

struct Golden {
    std::size_t tick;
    std::size_t driver;
    Outputs output;
    std::array<float, 5> state;
};

// Generated with downforce.grid_memory.Memory and the original NPZ pair.
constexpr Golden golden[] = {
    {0, 0, {0.11930536f, 0.43439245f, -0.12770280f, 0.10982335f, -0.18917760f, 0.13527203f,
            0.11703200f, 0.16422001f, 0, 0.09577876f, 0, 0.25227016f, 0.12352856f,
            0.56415653f, 0.49204364f, 0.16002560f},
           {-0.15181088f, 0.03479534f, -0.43323013f, -0.01428503f, 0.00499403f}},
    {0, 8, {0.03209868f, 0.54744899f, -0.22609866f, -0.10075264f, -0.01527875f, 0,
            0.09986996f, 0.13629690f, 0, 0.23280874f, 0, 0.21709198f, 0.15611228f,
            0.55084854f, 0.46619707f, 0.21847750f},
           {-0.32943609f, 0.07904500f, -0.41353247f, -0.03330612f, 0.00058875f}},
    {0, 25, {0.42246199f, 0.42178881f, 0.35715079f, -0.04565120f, -0.31112522f, 0.12628597f,
             0.08291228f, 0.28921396f, 0, 0.48686686f, 0.66896987f, 0.23638618f, 0.18878345f,
             0.42651269f, 0.50598335f, 0.29422140f},
            {-0.18766165f, 0.04686946f, 0.19118020f, -0.12428135f, 0.00394112f}},
    {4, 0, {0.80943233f, 0.30229491f, 0.22978416f, -0.05795565f, 0.31909600f, 0, 0,
            0.37534761f, 0.16789590f, 0.60559332f, 0.16787146f, 0.50109500f, 0.31182039f,
            0, 0.51466590f, 0.31064975f},
           {-0.42644793f, -0.29009366f, 0.91424102f, 0.03229541f, 0.29657048f}},
    {4, 8, {0.83870465f, 0.34580982f, 0.36404434f, -0.00744741f, 0.50221157f, 0, 0,
            0.29779938f, 0.02248141f, 0.84069866f, 0, 0.32531583f, 0.10231977f, 0,
            0.51193905f, 0.22034732f},
           {-0.75227261f, -0.24587995f, 0.67189729f, 0.22746706f, 0.17617619f}},
    {4, 25, {0, 0, 0.05702827f, 0.16315606f, 0.34886372f, 0.05404155f, 0.23037858f, 0,
             0.04747193f, 0, 0.84509742f, 0.09104088f, 0.19603342f, 0.76796174f,
             0.50308889f, 0.26861429f},
            {-0.37461025f, 0.81599247f, 0.42232311f, -0.24092114f, 0.00159431f}},
    {19, 0, {0.50941455f, 0.24049348f, -0.23164412f, -0.03979378f, -0.04575577f, 0,
             0.06296441f, 0.53532082f, 0, 0.62534368f, 0.31932279f, 0.47764087f, 0.07292478f,
             0.50139076f, 0.60042220f, 0.18828331f},
            {-0.35615337f, 0.84609962f, 0.78482801f, -0.60527194f, 0.49433219f}},
    {19, 8, {0.43569228f, 0.18752241f, -0.04752441f, 0.03417505f, -0.11233314f, 0.10009022f,
             0.10665120f, 0.48886687f, 0, 0.57004601f, 0.20625895f, 0.24819146f, 0.00908775f,
             0.55567867f, 0.48696414f, 0.09541786f},
            {-0.29921937f, 0.80605686f, 0.61223471f, 0.43050566f, -0.65435237f}},
    {19, 25, {0.65215009f, 0.32056254f, 0.00412082f, 0.03964717f, 0.37469596f, 0, 0,
              0.09819672f, 0, 1, 0, 0.26909947f, 0.04393680f, 0, 0.51335722f, 0.15878414f},
             {-0.68179739f, 0.02999306f, 0.77449262f, -0.50123346f, -0.01004797f}},
};
constexpr Outputs goldenBase{
    0.43308333f, 0.18629366f, -0.04797747f, 0.03406818f, -0.11223429f, 0.09294391f,
    0.10160812f, 0.48114821f, 0, 0.56671196f, 0.20424438f, 0.25572333f, 0.00756322f,
    0.55491996f, 0.49494445f, 0.09676287f,
};
constexpr std::array<std::size_t, 5> units{0, 31, 63, 95, 127};

void check(bool passed, std::string_view message) {
    if (!passed) throw std::runtime_error(std::string(message));
}

void closeEnough(float actual, float expected, std::string_view name) {
    if (!(std::abs(actual - expected) <= 0.000015f))
        throw std::runtime_error(std::string(name) + " differs from the reference: " +
                                 std::to_string(actual) + " vs " + std::to_string(expected));
}

Inputs telemetry(std::size_t driver, std::size_t tick) {
    Inputs inputs;
    for (std::size_t i = 0; i < nInputs; ++i)
        inputs[i] = static_cast<float>(static_cast<int>((driver * 13 + i * 7 + tick * 17) % 53) - 26) / 32.0f;
    return inputs;
}

void verifyReference(const Model& model) {
    std::array<State, nDrivers> states{};
    State baseState{};
    constexpr std::array<double, 3> fullGrid{10379.222085032612, 9785.627566230483, 9572.27228829544};
    std::size_t fullGridIndex = 0;
    for (std::size_t tick = 0; tick < 20; ++tick) {
        double grid = 0;
        for (std::size_t driver = 0; driver < nDrivers; ++driver) {
            const auto inputs = telemetry(driver, tick);
            const auto output = model.step(driver, inputs, states[driver]);
            for (std::size_t i = 0; i < output.size(); ++i) {
                const float lower = i >= 2 && i <= 4 ? -1.0f : 0.0f;
                check(output[i] >= lower && output[i] <= 1, "Driver output outside its range");
                grid += static_cast<double>((driver + 1) * (i + 1)) * output[i];
            }
            for (const auto& expected : golden) {
                if (expected.tick != tick || expected.driver != driver) continue;
                for (std::size_t i = 0; i < output.size(); ++i)
                    closeEnough(output[i], expected.output[i], outputNames[i]);
                for (std::size_t i = 0; i < units.size(); ++i)
                    closeEnough(states[driver][units[i]], expected.state[i], "Recurrent state");
            }
            if (driver == 8) {
                const auto base = model.stepBase(driver, inputs, baseState);
                check(baseState == states[driver], "Both readouts must use the same recurrent trunk");
                if (tick == 19) {
                    for (std::size_t i = 0; i < base.size(); ++i)
                        closeEnough(base[i], goldenBase[i], outputNames[i]);
                }
            }
        }
        if (tick == 0 || tick == 4 || tick == 19)
            check(std::abs(grid - fullGrid[fullGridIndex++]) < 0.025, "Full-field output differs from reference");
    }
    Inputs badInputs{};
    badInputs[0] = std::numeric_limits<float>::quiet_NaN();
    badInputs[1] = std::numeric_limits<float>::infinity();
    badInputs[2] = std::numeric_limits<float>::max();
    State badState{};
    badState[0] = std::numeric_limits<float>::infinity();
    badState[1] = std::numeric_limits<float>::lowest();
    const auto output = model.step(0, badInputs, badState);
    check(std::all_of(output.begin(), output.end(), [](float value) { return std::isfinite(value); }),
          "Nonfinite telemetry propagated into driver outputs");
}

struct Scratch {
    const fs::path directory = fs::temp_directory_path() /
        ("downforce-memory-tests-" + std::to_string(Clock::now().time_since_epoch().count()));
    const fs::path roundtrip = directory / "roundtrip.dfai";
    const fs::path invalid = directory / "invalid.dfai";

    Scratch() { check(fs::create_directory(directory), "Cannot create memory test scratch directory"); }
    ~Scratch() {
        std::error_code ignored;
        fs::remove(roundtrip, ignored);
        fs::remove(invalid, ignored);
        fs::remove(directory, ignored);
    }
};

void verifyRoundtrip(const Model& original, const fs::path& path) {
    auto trained = original;
    trained.bias(0, 2) += 0.12f;
    trained.readout(0, 2, 0) += 0.125f;
    State originalState{}, trainedState{};
    const auto inputs = telemetry(0, 0);
    const auto old = original.step(0, inputs, originalState);
    const auto edited = trained.step(0, inputs, trainedState);
    closeEnough(old[2], golden[0].output[2], "Copied model changed its original");
    closeEnough(edited[2], old[2] + 0.12f + 0.125f * trainedState[0], "Readout update");
    check(originalState == trainedState, "Readout update changed recurrent state");

    trained.save(path);
    const auto loaded = Model::load(path);
    State loadedState{};
    check(loaded.step(0, inputs, loadedState) == edited && loadedState == trainedState,
          "Model save and load changed inference");
    State otherState{};
    check(original.step(0, inputs, otherState) == old, "Model copy shared editable weights");
}

void rejects(const fs::path& path, std::string_view reason) {
    try {
        (void)Model::load(path);
    } catch (const std::runtime_error& error) {
        check(std::string_view(error.what()).find(reason) != std::string_view::npos, error.what());
        return;
    }
    throw std::runtime_error("Accepted an invalid model: " + std::string(reason));
}

void verifyCorruption(const fs::path& original, const fs::path& path) {
    std::ifstream source(original, std::ios::binary);
    std::array<std::uint32_t, detail::header.size() + 1> header{};
    std::vector<float> payload(detail::offsets.back());
    detail::readLittle(source, std::span<std::uint32_t>(header));
    detail::readLittle(source, std::span<float>(payload));
    const auto cleanHeader = header;
    const float cleanMean = payload[0];
    const auto write = [&](std::size_t headerWords, std::size_t weights, bool trailing = false) {
        std::ofstream out(path, std::ios::binary | std::ios::trunc);
        detail::writeLittle(out, std::span<const std::uint32_t>(header.data(), headerWords));
        detail::writeLittle(out, std::span<const float>(payload.data(), weights));
        if (trailing) out.put('\0');
        out.close();
        check(static_cast<bool>(out), "Cannot write invalid model test file");
    };

    write(2, 0);
    rejects(path, "Truncated");
    write(header.size(), payload.size() - 1);
    rejects(path, "Truncated");
    write(header.size(), payload.size(), true);
    rejects(path, "length");
    header[1] = 2;
    write(header.size(), 0);
    rejects(path, "schema");
    header = cleanHeader;
    header[2] = 76;
    write(header.size(), 0);
    rejects(path, "schema");
    header = cleanHeader;
    --header[9];
    write(header.size(), 0);
    rejects(path, "schema");
    header = cleanHeader;
    payload[0] = cleanMean + 0.25f;
    write(header.size(), payload.size());
    rejects(path, "checksum");
    for (const float value : {std::numeric_limits<float>::quiet_NaN(), std::numeric_limits<float>::max()}) {
        payload[0] = value;
        header.back() = detail::payloadChecksum(payload);
        write(header.size(), payload.size());
        rejects(path, "weights");
    }
}

double benchmark(const Model& model) {
    constexpr std::size_t iterations = 150;
    std::array<State, nDrivers> states{};
    std::array<Inputs, nDrivers> rows;
    float sum = 0;
    for (std::size_t i = 0; i < nDrivers; ++i) {
        rows[i] = telemetry(i, 0);
        (void)model.step(i, rows[i], states[i]);
    }
    const auto start = Clock::now();
    for (std::size_t t = 0; t < iterations; ++t) {
        for (std::size_t i = 0; i < nDrivers; ++i)
            sum += model.step(i, rows[i], states[i])[t % nOutputs];
    }
    const auto finish = Clock::now();
    check(std::isfinite(sum) && sum > 0, "Invalid benchmark outputs");
    return std::chrono::duration<double, std::milli>(finish - start).count() / iterations;
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv) {
#else
int main(int argc, char** argv) {
#endif
    if (argc != 2) {
        std::cerr << "Usage: memory-tests.exe Adelaide.dfai\n";
        return 2;
    }
    try {
        const fs::path source(argv[1]);
        const auto original = Model::load(source);
        verifyReference(original);
        const Scratch scratch;
        verifyRoundtrip(original, scratch.roundtrip);
        verifyCorruption(source, scratch.invalid);
        std::cout << "Adelaide GRU reference, readout roundtrip and corruption checks passed.\n"
                  << std::fixed << std::setprecision(3) << benchmark(original)
                  << " ms per full-field decision (26 drivers).\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "Memory tests failed: " << error.what() << '\n';
        return 1;
    }
}
