#include "export_course.hpp"
#include "export_build.hpp"
#include "export_geometry.hpp"
#include "export_texture.hpp"

#include <algorithm>
#include <iomanip>
#include <iostream>
#include <map>

namespace {
using namespace df::asset_export;
namespace fs = std::filesystem;

void print(const std::string& name, const Difference& delta)
{
    std::cout << name << ' ' << delta.count << ' ' << delta.different << ' '
              << delta.maximum << ' ' << delta.rms << '\n';
}

class Reference {
    Index index_;
    std::ifstream file_;
    bool matching_ = true;
public:
    explicit Reference(const fs::path& path) : index_(inspect(path)), file_(path, std::ios::binary)
    {
        file_.exceptions(std::ios::failbit | std::ios::badbit);
    }
    template<class T, std::size_t N> void section(std::string_view name, std::span<T, N> data)
    {
        const auto item = std::ranges::find(index_, name, &Chunk::name);
        if (item == index_.end()) throw std::runtime_error("Unknown pack section " + std::string(name));
        const auto delta = compare(file_, *item, std::as_bytes(data));
        matching_ &= !delta.different;
        print(item->name, delta);
    }
    bool matches() const { return matching_; }
    void mesh(const std::string& name, const Mesh& mesh)
    {
        section(name + ".vertices", std::span(mesh.vertices));
        section(name + ".indices", std::span(mesh.indices));
        if (!mesh.starts.empty()) {
            section(name + ".starts", std::span(mesh.starts));
            section(name + ".bounds", std::span(mesh.bounds));
        }
    }
    void texture(const std::string& name, const Texture& tex)
    {
        const std::array format{tex.width, tex.height, tex.layers, tex.channels,
            unsigned(tex.depth), unsigned(tex.repeatX), unsigned(tex.repeatY), unsigned(tex.mips),
            static_cast<unsigned>(tex.pixels.size())};
        section(name + ".format", std::span(format));
        section(name, std::span(tex.pixels));
    }
};

int checkCourse(const fs::path& source, const fs::path& path)
{
    Reference reference(path);
    const Course data(source);
    std::cout << "section values different max_abs rms\n" << std::setprecision(8);
    reference.section("route", std::span(data.nodes));
    const std::array dimensions{data.columns, data.rows};
    reference.section("terrain.format", std::span(dimensions));
    reference.section("terrain", std::span(data.terrain));
    reference.section("extent", std::span(data.extent));
    reference.section("pit_frame", std::span(data.pitFrame));
    reference.section("pit_boxes", std::span(pitBoxes));
    reference.section("paving_layout", std::span(pavingLayout));
    reference.section("border_sun", std::span(data.borderSun));
    reference.section("static_light", std::span(data.sunMatrix));
    reference.section("probe_origins", std::span(data.probeOrigins));
    constexpr std::array names{"vertex", "lighting", "fullscreen", "sky", "distant",
                               "hills_lighting", "city_lighting", "shadow"};
    const auto shaders = sceneShaders();
    for (std::size_t i = 0; i < shaders.size(); ++i)
        reference.section("shader." + std::string(names[i]), std::span(shaders[i]));
    const auto cockpit = dashboardShaders();
    reference.section("dashboard.vertex", std::span(cockpit[0]));
    reference.section("dashboard.fragment", std::span(cockpit[1]));
    const auto coverage = data.coverage();
    reference.section("texture.coverage", std::span(coverage.pixels));
    reference.mesh("floor", data.floor());
    reference.mesh("hills", hills(source));
    return reference.matches() ? 0 : 1;
}

int checkArt(const fs::path& art, const fs::path& path, const fs::path& source)
{
    Reference reference(path);
    std::cout << "section values different max_abs rms\n" << std::setprecision(8);
    reference.texture("texture.noise", surfaceNoise());
    reference.texture("texture.detail", materialDetail());
    reference.texture("texture.tread", tyreTread());
    reference.texture("texture.deposits", carDeposits());
    reference.texture("texture.pit_ink", pitInk());
    const Course course(source);
    reference.mesh("city", scenery(art / "city.npz", nullptr).mesh);
    const auto district = scenery(art / "furniture.npz", &course);
    reference.mesh("furniture", district.mesh);
    reference.section("crowd.seats", std::span(district.audience));
    return 0;
}

int comparePacks(const fs::path& first, const fs::path& second)
{
    const auto reference = inspect(first), candidate = inspect(second);
    std::ifstream a(first, std::ios::binary), b(second, std::ios::binary);
    std::map<std::string_view, const Chunk*, std::less<>> index;
    for (const auto& chunk : candidate) index.emplace(chunk.name, &chunk);
    std::cout << "section values different max_abs rms\n" << std::setprecision(8);
    bool matching = true;
    for (const auto& expected : reference) {
        const auto item = index.find(expected.name);
        if (item == index.end()) {
            std::cout << expected.name << " missing\n";
            matching = false;
            continue;
        }
        const auto& actual = *item->second;
        if (expected.size == actual.size && expected.encoding == actual.encoding) {
            const auto delta = compare(a, expected, b, actual);
            print(expected.name, delta);
            matching &= !delta.different;
        } else {
            std::cout << expected.name << " layout " << expected.size << ' ' << actual.size << '\n';
            matching = false;
        }
        index.erase(item);
    }
    for (const auto& [name, _] : index) std::cout << name << " additional\n";
    return matching && index.empty() ? 0 : 1;
}
} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t* argv[])
#else
int main(int argc, char* argv[])
#endif
{
    try {
        const auto command = argc > 1 ? fs::path(argv[1]).string() : "";
        if (command == "--inspect" && argc == 3) {
            std::cout << "section offset bytes\n";
            for (const auto& chunk : inspect(argv[2]))
                std::cout << chunk.name << ' ' << chunk.offset << ' ' << chunk.size << '\n';
            return 0;
        }
        if (command == "--check-course" && argc == 4) return checkCourse(argv[2], argv[3]);
        if (command == "--check-art" && argc == 5) return checkArt(argv[2], argv[3], argv[4]);
        if (command == "--compare" && argc == 4) return comparePacks(argv[2], argv[3]);
        if (command == "--source" && (argc == 5 || argc == 7)) {
            const fs::path source = argv[2];
            fs::path art = source / "assets" / "adelaide-source";
            int out = 3;
            if (argc == 7) {
                if (fs::path(argv[3]) != "--art") throw std::runtime_error("Expected --art before the recipe path.");
                art = argv[4];
                out = 5;
            }
            if (fs::path(argv[out]) == "--out") {
                build(source, art, argv[out + 1]);
                return 0;
            }
        }
        if (command == "--help" || argc == 1) {
            std::cout << "DOWNFORCE-Export --source <source-root> [--art <art-root>] --out <file.dfpack>\n"
                         "DOWNFORCE-Export --inspect <file.dfpack>\n"
                         "DOWNFORCE-Export --check-course <source-root> <reference.dfpack>\n"
                         "DOWNFORCE-Export --check-art <art-root> <reference.dfpack> <source-root>\n"
                         "DOWNFORCE-Export --compare <reference.dfpack> <candidate.dfpack>\n";
            return 0;
        }
        throw std::runtime_error("Invalid arguments. Run with --help.");
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
