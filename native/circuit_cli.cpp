#include "circuit.hpp"
#include "calendar_bake.hpp"

#include <charconv>
#include <iostream>
#include <set>

namespace {

namespace fs = std::filesystem;
using df::Circuit;
using df::CircuitPoint;
using df::Json;

struct Options {
    fs::path input, svg, geometry, nodes, trace, edits, saveEdits, paint, saveLayout;
    std::optional<CircuitPoint> start;
    std::optional<bool> reverse;
    std::optional<unsigned> works;
    bool inspect = false, builtInAdelaide = false;
};

std::string utf8(const fs::path& path)
{
    const auto encoded = path.u8string();
    return {encoded.begin(), encoded.end()};
}

template<class Number>
Number optionNumber(std::wstring_view argument)
{
    const auto text = utf8(fs::path(argument));
    Number number{};
    const auto [end, error] = std::from_chars(text.data(), text.data() + text.size(), number);
    if (error != std::errc{} || end != text.data() + text.size() || !std::isfinite(number)) {
        throw std::runtime_error("Invalid numeric argument: " + text);
    }
    return number;
}

Options parse(int argc, wchar_t** argv)
{
    Options options;
    options.input = argv[1];
    for (int i = 2; i < argc; ++i) {
        const auto option = std::wstring_view(argv[i]);
        const auto next = [&]() -> const wchar_t* {
            if (++i >= argc) throw std::runtime_error("Missing value for " + utf8(fs::path(option)));
            return argv[i];
        };
        if (option == L"--svg") options.svg = next();
        else if (option == L"--geometry") options.geometry = next();
        else if (option == L"--nodes") options.nodes = next();
        else if (option == L"--trace") options.trace = next();
        else if (option == L"--edits") options.edits = next();
        else if (option == L"--save-edits") options.saveEdits = next();
        else if (option == L"--paint") options.paint = next();
        else if (option == L"--save-layout") options.saveLayout = next();
        else if (option == L"--start") options.start = CircuitPoint{optionNumber<double>(next()), optionNumber<double>(next())};
        else if (option == L"--reverse") options.reverse = true;
        else if (option == L"--forward") options.reverse = false;
        else if (option == L"--works") options.works = optionNumber<unsigned>(next());
        else if (option == L"--inspect") options.inspect = true;
        else if (option == L"--adelaide-survey") options.builtInAdelaide = true;
        else throw std::runtime_error("Unknown circuit argument: " + utf8(fs::path(option)));
    }
    std::set<fs::path> paths;
    for (const auto& path : {options.input, options.svg, options.geometry, options.nodes, options.trace, options.edits,
                             options.saveEdits, options.paint, options.saveLayout}) {
        if (!path.empty() && !paths.insert(fs::weakly_canonical(path)).second) {
            throw std::runtime_error("Use different paths for the source and each output.");
        }
    }
    return options;
}

CircuitPoint point(const Json& item)
{
    if (!item.is_array() || item.size() != 2) throw std::runtime_error("A traced route needs a list of [x, y] points in metres.");
    return {item[0].as_number(), item[1].as_number()};
}

Json nodeData(const Circuit& circuit)
{
    auto nodes = Json::array();
    for (const auto& node : circuit.nodes()) nodes.push_back(Json::array({node.x, node.y, node.z, node.left, node.right}));
    return Json::object({{"version", 1}, {"name", circuit.name}, {"length_m", circuit.length},
        {"node_columns", Json::array({"x_m_east", "y_m_south", "z_m_up", "left_m", "right_m"})}, {"nodes", std::move(nodes)}});
}

Json gameplayData(const Circuit& circuit)
{
    auto result = Json::object({{"name", circuit.name}, {"columns", circuit.columns}, {"rows", circuit.rows},
        {"length_m", circuit.length}, {"route_samples", circuit.route.size()}, {"decks", circuit.decks.size()},
        {"timing_gates", circuit.gates.size()}, {"works_level", circuit.worksLevel}, {"kerbs", circuit.kerbs.size()}});
    if (circuit.spawn) {
        result["spawn"] = Json::array({circuit.spawn->center.x, circuit.spawn->center.y, circuit.spawn->heading});
        result["edits"] = circuit.edits();
        result["learning_key"] = circuit.learningKey();
    }
    return result;
}

Json run(const Options& options)
{
    auto extension = utf8(options.input.extension());
    for (auto& c : extension) if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
    const bool design = extension == ".json";
    const bool runtime = !design || options.inspect || options.start || options.reverse || options.works
        || options.builtInAdelaide || !options.trace.empty() || !options.edits.empty()
        || !options.saveEdits.empty() || !options.nodes.empty() || !options.paint.empty();
    if (!design && (!options.svg.empty() || !options.geometry.empty() || !options.saveLayout.empty())) {
        throw std::runtime_error("SVG and authored geometry exports require a Track Designer layout JSON.");
    }
    auto result = Json::object({{"valid", true}});
    df::CircuitDesignExport authored;
    Json specification;
    if (design) {
        specification = df::read_json(options.input, 4u << 20);
        authored = df::exportCircuitDesign(specification, !options.geometry.empty(), !options.svg.empty());
        result = authored.report;
    }
    if (runtime) {
        auto circuit = Circuit::load(options.input, options.builtInAdelaide);
        if (!options.edits.empty()) circuit.applyEdits(df::read_json(options.edits, 16u << 20));
        if (!options.trace.empty()) {
            const auto trace = df::read_json(options.trace, 16u << 20);
            std::vector<CircuitPoint> points;
            points.reserve(trace.as_array().size());
            for (const auto& item : trace.as_array()) points.push_back(point(item));
            circuit.setRoute(points);
        }
        if (options.start || options.reverse) {
            if (circuit.route.empty()) throw std::runtime_error("Trace the route first.");
            const auto start = options.start.value_or(circuit.route.front());
            circuit.setStart(start.x, start.y, options.reverse.value_or(circuit.reverse));
        }
        if (options.works) circuit.prepareVenue(*options.works);
        result["gameplay"] = gameplayData(circuit);
        if (circuit.route.empty() && (!options.saveEdits.empty() || !options.nodes.empty())) {
            throw std::runtime_error("Trace the route first.");
        }
        if (!options.saveEdits.empty()) df::write_json_atomic(options.saveEdits, circuit.edits());
        if (!options.nodes.empty()) df::write_json_atomic(options.nodes, nodeData(circuit));
        if (!options.paint.empty()) df::savePaintedCircuit(options.paint, circuit.columns, circuit.rows, circuit.cells);
    }
    if (!options.geometry.empty()) df::write_json_atomic(options.geometry, authored.geometry);
    if (!options.svg.empty()) df::write_file_atomic(options.svg, authored.svg);
    if (!options.saveLayout.empty()) df::saveCircuitDesign(options.saveLayout, specification);
    return result;
}

void usage()
{
    std::cout << "Usage: DOWNFORCE-Circuit.exe <layout.json|painted.png> [options]\n"
        "  --svg FILE --geometry FILE   Export the designer map or authored 3D centreline\n"
        "  --save-layout FILE           Save the validated Track Designer specification\n"
        "  --inspect --nodes FILE       Load the gameplay raster or export its race nodes\n"
        "  --trace FILE                 Mark a painted route from a JSON array of [x,y] metres\n"
        "  --start X Y --reverse        Move the start line and reverse its direction\n"
        "  --edits FILE --save-edits FILE  Load or save route, start and direction edits\n"
        "  --works LEVEL                Apply the GP1 runoff apron (1), chicane (2), or both (3)\n"
        "  --paint FILE                 Export the three-colour gameplay raster as a PNG\n"
        "  --adelaide-survey            Enable the bundled Adelaide elevation and street profile\n"
        "  --list DIRECTORY [CUSTOM]    List available calendar and custom circuits\n"
        "  --build-calendar NEW_DIR     Generate the 12 GP1 circuits and High Tor with its two layers\n"
        "  --compare-calendar DIR REF   Compare all 15 generated images with the originals pixel for pixel\n";
}

} // namespace

int wmain(int argc, wchar_t** argv)
try {
    if (argc == 1 || std::wstring_view(argv[1]) == L"--help") {
        usage();
        return argc == 1 ? 2 : 0;
    }
    auto result = Json::array();
    if (std::wstring_view(argv[1]) == L"--build-calendar") {
        if (argc!=3) throw std::runtime_error("Specify a new directory for the calendar.");
        df::calendar::build(argv[2]);
        result=Json::object({{"generated",15},{"directory",utf8(argv[2])}});
    } else if (std::wstring_view(argv[1]) == L"--compare-calendar") {
        if (argc!=4) throw std::runtime_error("Specify generated and reference directories.");
        df::calendar::compare(argv[2],argv[3]);
        result=Json::object({{"matched",15},{"changed_pixels",0}});
    } else if (std::wstring_view(argv[1]) == L"--list") {
        if (argc < 3 || argc > 4) throw std::runtime_error("Provide a circuit directory and an optional custom directory.");
        const auto custom = argc == 4 ? fs::path(argv[3]) : fs::path{};
        for (const auto& path : df::listCircuits(argv[2], custom)) result.push_back(utf8(path));
    } else result = run(parse(argc, argv));
    std::cout << result.dump(2) << '\n';
    return 0;
} catch (const std::exception& error) {
    std::cout << Json::object({{"valid", false}, {"error", error.what()}}).dump() << '\n';
    return 1;
}
