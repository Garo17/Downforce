#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <bcrypt.h>

#include "helmet_mesh.hpp"
#include "json.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cwctype>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <locale>
#include <map>
#include <numbers>
#include <span>
#include <sstream>
#include <system_error>

namespace {

namespace fs = std::filesystem;
using df::Json;
using df::coachwork::Point;
using df::coachwork::Vertex;
using namespace df::helmet_export;

static_assert(std::endian::native == std::endian::little && sizeof(float) == 4 &&
              std::numeric_limits<float>::is_iec559);

Json floats(std::span<const float> values)
{
    Json result = Json::array();
    for (const auto value : values) result.push_back(double(value));
    return result;
}

template<class T>
void append(std::string& binary, std::span<const T> data)
{
    binary.append(reinterpret_cast<const char*>(data.data()), data.size_bytes());
}

std::uint32_t checkedUint(std::size_t size)
{
    if (size > std::numeric_limits<std::uint32_t>::max()) throw std::runtime_error("Helmet GLB exceeds the 32-bit file format.");
    return std::uint32_t(size);
}

class Gltf {
public:
    Json meshes = Json::array(), materials = Json::array();

    template<class T>
    std::size_t accessor(std::span<const T> data, int component, const char* type,
                         int target = 0, Json limits = Json::object())
    {
        while (binary.size()%4) binary.push_back('\0');
        Json view = Json::object({{"buffer",0},{"byteOffset",binary.size()},{"byteLength",data.size_bytes()}});
        if (target) view["target"] = target;
        append(binary,data);
        const std::size_t index = accessors.size();
        limits["bufferView"] = views.size();
        limits["componentType"] = component;
        limits["count"] = data.size();
        limits["type"] = type;
        accessors.push_back(std::move(limits));
        views.push_back(std::move(view));
        return index;
    }

    std::string finish(Json document)
    {
        document["asset"] = Json::object({{"version","2.0"},{"generator","DOWNFORCE native helmet exporter"}});
        document["accessors"] = std::move(accessors);
        document["bufferViews"] = std::move(views);
        document["buffers"] = Json::array({Json::object({{"byteLength",binary.size()}})});
        document["materials"] = std::move(materials);
        document["meshes"] = std::move(meshes);
        auto description = document.dump();
        while (description.size()%4) description += ' ';
        while (binary.size()%4) binary.push_back('\0');

        const std::array<std::uint32_t,5> header{
            0x46546C67, 2, checkedUint(28 + description.size() + binary.size()),
            checkedUint(description.size()), 0x4E4F534A
        };
        const std::array<std::uint32_t,2> body{checkedUint(binary.size()), 0x004E4942};
        std::string glb;
        glb.reserve(header[2]);
        append(glb,std::span<const std::uint32_t>(header));
        glb += description;
        append(glb,std::span<const std::uint32_t>(body));
        glb += binary;
        return glb;
    }

private:
    Json accessors = Json::array(), views = Json::array();
    std::string binary;
};

Point position(const Vertex& vertex, bool hinged)
{
    const auto [x,y,z] = vertex.position;
    // Blender changes handedness and the glTF exporter changes the up axis.
    if (hinged) return {x-float(hinge[0]),z-float(hinge[2]),y-float(hinge[1])};
    return {x,z,y};
}

Point normal(const Vertex& vertex)
{
    const auto [x,y,z] = vertex.normal;
    const float size = std::hypot(x,y,z);
    if (!(size > 0)) throw std::runtime_error("Helmet mesh contains an invalid normal.");
    return {x/size,z/size,y/size};
}

float linear(float value)
{
    return value <= .04045f ? value/12.92f : std::pow((value+.055f)/1.055f,2.4f);
}

float roughness(float shine)
{
    return .88f-.75f*std::clamp(shine,0.f,1.f);
}

Json material(std::string_view name, float finish, bool glass)
{
    Json pbr = Json::object({{"metallicFactor",0},{"roughnessFactor",double(finish)}});
    Json result = Json::object({{"doubleSided",true}});
    if (glass) {
        result["name"] = "SIGMA | Clear polycarbonate";
        result["alphaMode"] = "BLEND";
        pbr["baseColorFactor"] = Json::array({.69,.86,.96,.10});
        // Keep the core glTF fit while carrying the original thin-sheet optical data.
        result["extras"] = Json::object({{"indexOfRefraction",1.58},
            {"thinSheetTransmittance",Json::array({.93,.97,.99})}});
    } else {
        std::ostringstream label;
        label.imbue(std::locale::classic());
        label << name << " | Roughness " << std::fixed << std::setprecision(3) << finish;
        result["name"] = label.str();
    }
    result["pbrMetallicRoughness"] = std::move(pbr);
    return result;
}

Json primitive(Gltf& file, std::span<const Vertex* const> corners, bool hinged, bool glass, std::size_t materialIndex)
{
    constexpr int floating = 5126, unsignedShort = 5123, unsignedInt = 5125;
    constexpr int vertexData = 34962, indexData = 34963;
    using Key = std::array<float,9>;
    std::map<Key,std::uint32_t> vertices;
    std::vector<Point> positions, normals, colours;
    std::vector<std::uint32_t> indices;
    indices.reserve(corners.size());
    Point low{}, high{};
    for (const Vertex* corner : corners) {
        const auto p = position(*corner,hinged);
        const auto n = normal(*corner);
        const auto c = glass ? Point{} : corner->colour;
        const Key key{p[0],p[1],p[2],n[0],n[1],n[2],c[0],c[1],c[2]};
        const auto [found, fresh] = vertices.try_emplace(key,checkedUint(positions.size()));
        indices.push_back(found->second);
        if (!fresh) continue;
        if (positions.empty()) low = high = p;
        for (std::size_t axis = 0; axis < p.size(); ++axis) {
            low[axis] = std::min(low[axis],p[axis]);
            high[axis] = std::max(high[axis],p[axis]);
        }
        positions.push_back(p);
        normals.push_back(n);
        if (!glass) colours.push_back({linear(c[0]),linear(c[1]),linear(c[2])});
    }
    const auto coords = file.accessor(std::span<const Point>(positions),floating,"VEC3",vertexData,
        Json::object({{"min",floats(low)},{"max",floats(high)}}));
    const auto directions = file.accessor(std::span<const Point>(normals),floating,"VEC3",vertexData);
    Json attributes = Json::object({{"POSITION",coords},{"NORMAL",directions}});
    if (!glass) attributes["COLOR_0"] = file.accessor(std::span<const Point>(colours),floating,"VEC3",vertexData);
    const auto storeIndices = [&] {
        if (positions.size() > 65535) return file.accessor(std::span<const std::uint32_t>(indices),unsignedInt,"SCALAR",indexData);
        std::vector<std::uint16_t> compact;
        compact.reserve(indices.size());
        for (const auto index : indices) compact.push_back(std::uint16_t(index));
        return file.accessor(std::span<const std::uint16_t>(compact),unsignedShort,"SCALAR",indexData);
    };
    return Json::object({{"attributes",std::move(attributes)},{"indices",storeIndices()},{"material",materialIndex}});
}

void mesh(Gltf& file, std::string_view name, const std::vector<Vertex>& vertices, bool hinged, bool glass = false)
{
    std::map<float,std::vector<const Vertex*>> paintGroups;
    for (std::size_t i = 0; i < vertices.size(); i += 3) {
        auto& group = paintGroups[glass ? .07f : roughness(vertices[i].shine)];
        // The axis change is a reflection, so reverse each triangle's winding.
        group.insert(group.end(),{&vertices[i+2],&vertices[i+1],&vertices[i]});
    }
    Json primitives = Json::array();
    for (const auto& [finish, group] : paintGroups) {
        primitives.push_back(primitive(file,group,hinged,glass,file.materials.size()));
        file.materials.push_back(material(name,finish,glass));
    }
    file.meshes.push_back(Json::object({{"name",name},{"primitives",std::move(primitives)}}));
}

std::string makeGlb()
{
    const Helmet model = makeHelmet();
    Gltf file;
    mesh(file,"Clear visor",model.visor,true,true);
    mesh(file,"Visor rim",model.rim,true);
    mesh(file,"Helmet shell",model.shell,false);

    std::array<float,animationFrames> times{};
    std::array<std::array<float,4>,animationFrames> rotations{};
    for (std::size_t i = 0; i < rotations.size(); ++i) {
        times[i] = float(i)/animationFps;
        const double halfAngle = raisedDegrees * std::numbers::pi / 360 * double(i)/double(rotations.size()-1);
        rotations[i] = {0,0,float(std::sin(halfAngle)),float(std::cos(halfAngle))};
    }
    const auto input = file.accessor(std::span<const float>(times),5126,"SCALAR",0,
        Json::object({{"min",Json::array({0})},{"max",Json::array({double(times.back())})}}));
    const auto output = file.accessor(std::span<const std::array<float,4>>(rotations),5126,"VEC4");
    const auto sampler = Json::object({{"input",input},{"output",output},{"interpolation","LINEAR"}});
    const auto channel = Json::object({{"sampler",0},{"target",Json::object({{"node",2},{"path","rotation"}})}});
    const auto clip = Json::object({{"name","Visor | Closed to raised"},
        {"samplers",Json::array({sampler})},{"channels",Json::array({channel})}});
    const auto scene = Json::object({{"name","SIGMA | Wren 07 helmet"},{"nodes",Json::array({3})}});
    const auto nodes = Json::array({
        Json::object({{"name","Clear visor"},{"mesh",0}}),
        Json::object({{"name","Visor rim"},{"mesh",1}}),
        Json::object({{"name","Visor hinge"},{"children",Json::array({0,1})},
            {"translation",Json::array({hinge[0],hinge[2],hinge[1]})}}),
        Json::object({{"name","Helmet shell"},{"mesh",2},{"children",Json::array({2})}})
    });
    return file.finish(Json::object({{"scene",0},{"scenes",Json::array({scene})},
        {"nodes",nodes},{"animations",Json::array({clip})}}));
}

std::string validatedTemplate(const fs::path& source)
{
    // This optional artifact is the authored Blender scene with its original optics
    // and timeline. Identify the exact scene so a stale or unrelated file cannot be
    // exported in place of the generated GLB's corresponding Blender asset.
    constexpr std::size_t size = 2976666;
    constexpr std::array<unsigned char,32> expected{
        0xdd,0x51,0x3c,0x5f,0x50,0x78,0xd4,0x78,0x1e,0xa8,0xef,0x70,0x75,0x9b,0xf5,0xf0,
        0xe5,0xcb,0x6e,0xfa,0xc7,0xd9,0x3e,0x7d,0xe3,0x4c,0x2f,0x22,0x57,0xca,0x52,0x73
    };
    std::ifstream stream(source,std::ios::binary);
    std::string scene(size,'\0');
    if (!stream.read(scene.data(),scene.size()) || stream.peek() != std::char_traits<char>::eof())
        throw std::runtime_error("The Blender template must be the original standalone Wren 07 scene.");
    BCRYPT_ALG_HANDLE algorithm = nullptr;
    if (BCryptOpenAlgorithmProvider(&algorithm,BCRYPT_SHA256_ALGORITHM,nullptr,0) < 0)
        throw std::runtime_error("Cannot open the Windows SHA-256 provider.");
    std::array<unsigned char,32> digest{};
    const auto status = BCryptHash(algorithm,nullptr,0,reinterpret_cast<unsigned char*>(scene.data()),
        ULONG(scene.size()),digest.data(),ULONG(digest.size()));
    BCryptCloseAlgorithmProvider(algorithm,0);
    if (status < 0) throw std::runtime_error("Cannot verify the Blender template.");
    if (digest != expected) throw std::runtime_error("The Blender template differs from the original Wren 07 scene.");
    return scene;
}

class NewFile {
public:
    NewFile(const fs::path& path, std::string_view bytes) : destination(path)
    {
        const auto size = checkedUint(bytes.size());
        if (!destination.parent_path().empty()) fs::create_directories(destination.parent_path());
        temporary = destination;
        temporary += L"." + std::to_wstring(GetCurrentProcessId()) + L".tmp";
        const HANDLE handle = CreateFileW(temporary.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (handle == INVALID_HANDLE_VALUE) fail(GetLastError(),"Creating staged helmet file");
        DWORD written = 0;
        const auto wrote = WriteFile(handle,bytes.data(),size,&written,nullptr);
        if (!wrote || written != size || !FlushFileBuffers(handle)) {
            const auto error = wrote && written != size ? ERROR_WRITE_FAULT : GetLastError();
            CloseHandle(handle);
            DeleteFileW(temporary.c_str());
            fail(error,"Writing staged helmet file");
        }
        CloseHandle(handle);
    }

    NewFile(const NewFile&) = delete;
    NewFile& operator=(const NewFile&) = delete;

    ~NewFile() { if (!temporary.empty()) DeleteFileW(temporary.c_str()); }

    void publish()
    {
        if (!MoveFileExW(temporary.c_str(),destination.c_str(),MOVEFILE_WRITE_THROUGH))
            fail(GetLastError(),"Publishing new helmet asset");
        temporary.clear();
    }

private:
    fs::path destination, temporary;

    [[noreturn]] static void fail(DWORD error, const char* message)
    {
        throw std::system_error(int(error),std::system_category(),message);
    }
};

void usage(std::ostream& out)
{
    out << "Usage: DOWNFORCE-Helmet.exe --output <new.glb>\n"
        << "       DOWNFORCE-Helmet.exe --output <new.blend> --blend-template <original Wren 07.blend>\n"
        << "Build the standalone, animated Wren 07 helmet as binary glTF. With .blend output,\n"
        << "also preserve the verified original Blender scene beside the generated GLB.\n";
}

} // namespace

int wmain(int argc, wchar_t** argv)
{
    if (argc == 2 && (std::wstring_view(argv[1]) == L"--help" || std::wstring_view(argv[1]) == L"-h")) {
        usage(std::cout);
        return 0;
    }
    try {
        fs::path output, source;
        for (int i = 1; i < argc; ++i) {
            const std::wstring_view flag = argv[i];
            auto* option = flag == L"--output" ? &output : flag == L"--blend-template" ? &source : nullptr;
            if (!option || !option->empty() || ++i >= argc || !argv[i][0] || std::wstring_view(argv[i]).starts_with(L"--"))
                throw std::invalid_argument("Expected one output path and an optional Blender template path.");
            *option = argv[i];
        }
        auto suffix = output.extension().wstring();
        std::ranges::transform(suffix,suffix.begin(),[](wchar_t ch) { return wchar_t(std::towlower(ch)); });
        const bool blend = suffix == L".blend";
        if ((suffix != L".glb" && !blend) || blend != !source.empty())
            throw std::invalid_argument("Use .glb output or .blend output with --blend-template.");
        auto glb = output;
        if (blend) glb.replace_extension(L".glb");
        if (fs::exists(glb) || (blend && fs::exists(output)))
            throw std::runtime_error("The requested output already exists. Choose a new path.");

        if (blend) {
            const auto templateBytes = validatedTemplate(source);
            NewFile blender(output,templateBytes);
            NewFile generated(glb,makeGlb());
            generated.publish();
            std::wcout << L"Exported " << glb.wstring() << L'\n';
            blender.publish();
            std::wcout << L"Preserved Blender scene " << output.wstring() << L'\n';
        } else {
            NewFile generated(glb,makeGlb());
            generated.publish();
            std::wcout << L"Exported " << glb.wstring() << L'\n';
        }
        return 0;
    } catch (const std::invalid_argument& error) {
        std::cerr << error.what() << '\n';
        usage(std::cerr);
        return 2;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
