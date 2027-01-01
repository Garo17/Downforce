#include "export_build.hpp"

#include "export_baking.hpp"
#include "export_fonts.hpp"
#include "export_geometry.hpp"
#include "export_ground.hpp"
#include "export_print.hpp"
#include "export_texture.hpp"

#include <chrono>
#include <iostream>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#endif

namespace df::asset_export {
namespace {
namespace fs = std::filesystem;

struct PendingPack {
    fs::path path;
    explicit PendingPack(const fs::path& output) : path(output) {
        const auto n = std::chrono::steady_clock::now().time_since_epoch().count();
        path += "." + std::to_string(n) + ".pending";
    }
    ~PendingPack() {
        std::error_code ignored;
        fs::remove(path, ignored);
    }
    void finish(const fs::path& output) const {
#ifdef _WIN32
        if (!MoveFileExW(path.c_str(), output.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
            throw std::system_error(int(GetLastError()), std::system_category(), "Cannot install completed Adelaide asset pack");
#else
        fs::rename(path, output);
#endif
    }
};

void writeCourse(Writer& pack, const Course& course)
{
    pack.marker(signature);
    pack.count(course.nodes.size());
    pack.array(std::span(course.nodes));
    pack.count(course.columns);
    pack.count(course.rows);
    pack.array(std::span(course.terrain));
    pack.value(course.extent);
    pack.value(course.pitFrame);
    pack.value(pitBoxes);
    pack.value(pavingLayout);
    pack.value(course.borderSun);
    pack.value(course.sunMatrix);
    pack.count(course.probeOrigins.size());
    pack.array(std::span(course.probeOrigins));
    for (const auto shader : sceneShaders()) pack.text(shader);
}
} // namespace

void build(const fs::path& source, const fs::path& art, const fs::path& output)
{
    if (!fs::is_directory(art)) throw std::runtime_error("Missing original Adelaide art recipes at " + art.string());
    if (output.filename().empty() || output.extension() != ".dfpack")
        throw std::runtime_error("Adelaide asset pack needs a .dfpack output filename.");
    if (fs::exists(output) && !fs::is_regular_file(output))
        throw std::runtime_error("Adelaide asset pack output must be a regular file.");
    if (!output.parent_path().empty()) fs::create_directories(output.parent_path());
    const PendingPack pending(output);
    std::ofstream file(pending.path, std::ios::binary);
    file.exceptions(std::ios::badbit | std::ios::failbit);
    Writer pack(file);
    std::cout << "Reading Adelaide layout and elevation surveys" << std::endl;
    const Course course(source);
    writeCourse(pack, course);

    std::cout << "Tessellating city and trackside polygons" << std::endl;
    const FontSession fonts(art / "font-raster");
    const auto signs = posters(source, art);
    const auto scene = scenery(art / "furniture.npz", &course, signs.layers - 1);
    const auto foliage = leaves();
    const auto grain = surfaceNoise();
    std::cout << "Baking static shadows and reflection probes" << std::endl;
    const auto light = bakeLighting(course, scene.mesh, signs, foliage, grain);

    std::cout << "Painting road, district and surface detail" << std::endl;
    const auto district = surroundMap(art);
    pack.texture(groundMap(course, art, district));
    pack.texture(light.depth);
    pack.texture(course.coverage());
    pack.texture(signs);
    pack.texture(grain);
    pack.texture(district.texture(3, true, true));
    pack.texture(pavingAtlas(art));
    pack.texture(foliage);
    pack.texture(pitInk());
    pack.texture(light.canopy);
    pack.texture(fanFlags(source));
    pack.texture(materialDetail());
    pack.texture(driverTexture(source));
    pack.texture(light.reflections);
    pack.texture(tyreTread());
    pack.texture(carDeposits());
    pack.mesh(hills(source));
    pack.mesh(scenery(art / "city.npz", nullptr).mesh);
    pack.mesh(course.floor());
    pack.mesh(scene.mesh);

    std::cout << "Assembling fans, DF-89 cars, crews and cockpit instruments" << std::endl;
    writeCrowd(pack, ModelSource(art / "crowd.npz"), scene.audience);
    writeCars(pack, ModelSource(art / "cars.npz"), source);
    writeFonts(pack);
    writeTrackside(pack, ModelSource(art / "trackside.npz"));
    writeCockpit(pack, ModelSource(art / "cockpit.npz"), art);
    pack.marker(terminator);
    file.close();

    const auto chunks = inspect(pending.path);
    pending.finish(output);
    std::cout << "Baked " << course.nodes.size() << " stations, 26 cars and " << chunks.size()
              << " checked sections into " << output.string() << " (" << fs::file_size(output) << " bytes)\n";
}

} // namespace df::asset_export
