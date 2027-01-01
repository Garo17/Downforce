#include "creator_ui_internal.hpp"
#include "gp_driver.hpp"

#include <algorithm>
#include <chrono>
#include <fstream>
#include <set>

namespace df::ui::creator {
namespace {
constexpr std::array layers{".height.png", ".surface.png", ".bumps.png", ".drainage.png"};
constexpr auto routeSuffix=".route.json";

void require(bool condition, std::string message) {
    if (!condition) throw std::runtime_error(std::move(message));
}

class Stage {
public:
    explicit Stage(const fs::path& parent) {
        fs::create_directories(parent);
        const auto stamp=std::chrono::steady_clock::now().time_since_epoch().count();
        for (int i=0;i<32;++i) {
            auto candidate=parent/(".creator-"+std::to_string(stamp)+"-"+std::to_string(i));
            if (fs::create_directory(candidate)) { path=std::move(candidate);return; }
        }
        throw std::runtime_error("Could not create a temporary creator folder.");
    }
    ~Stage() {
        std::error_code error;
        if (!path.empty()) fs::remove_all(path,error);
    }
    Stage(const Stage&)=delete;
    Stage& operator=(const Stage&)=delete;
    fs::path path;
};

bool sameFile(const fs::path& first, const fs::path& second) {
    if (fs::equivalent(first,second)) return true;
    if (fs::file_size(first)!=fs::file_size(second)) return false;
    std::ifstream a(first,std::ios::binary),b(second,std::ios::binary);
    std::array<char,32768> left{},right{};
    while (a.read(left.data(),left.size()) || a.gcount()) {
        const auto size=a.gcount();
        if (!b.read(right.data(),size) || !std::equal(left.data(),left.data()+size,right.data())) return false;
    }
    return a.eof() && b.peek()==std::char_traits<char>::eof();
}

// Asset uploads are additive. A failing copy or configuration write rolls back
// the files created by this operation and leaves existing assets available.
class Copies {
public:
    ~Copies() {
        if (committed) return;
        for (const auto& path:added) {
            std::error_code error;
            fs::remove(path,error);
        }
    }
    void add(const fs::path& source,const fs::path& destination,bool allowSame=false) {
        if (fs::exists(destination)) {
            require(allowSame && fs::is_regular_file(destination) && sameFile(source,destination),
                    "A different file already exists at "+pathText(destination)+".");
            return;
        }
        fs::create_directories(destination.parent_path());
        if (!fs::copy_file(source,destination)) throw std::runtime_error("Could not copy "+pathText(source)+".");
        added.push_back(destination);
    }
    bool committed=false;
private:
    std::vector<fs::path> added;
};

void copyLayers(Copies& copies,const fs::path& source,const fs::path& target,bool allowSame=false) {
    if (source.empty()) return;
    for (auto suffix:layers) {
        const auto layer=sibling(source,suffix);
        if (fs::is_regular_file(layer)) copies.add(layer,sibling(target,suffix),allowSame);
    }
}

void checkStem(const fs::path& path) {
    auto stem=pathText(path.stem());
    const auto valid=[](unsigned char c){
        return (c>='A' && c<='Z') || (c>='a' && c<='z') || (c>='0' && c<='9');
    };
    require(!stem.empty() && stem.size()<=36 && valid(stem.front()) && stem.back()!=' ' &&
            std::ranges::all_of(stem,[&](char c){return valid(c) || c==' ' || c=='_' || c=='-';}),
            "Use 1 to 36 letters, digits, spaces, underscores or hyphens for the circuit name.");
}

fs::path localFile(const fs::path& folder,const fs::path& name) {
    if (folder.empty() || !fs::is_regular_file(folder/name)) return {};
    const auto path=fs::canonical(folder/name);
    require(path.parent_path()==fs::canonical(folder),"Pack asset leaves its folder: "+pathText(name)+".");
    return path;
}

fs::path packCircuit(const Pack& pack,const fs::path& bundled,const fs::path& home,std::string_view stem) {
    for (const auto& folder:{pack.source.empty()?fs::path{}:pack.source.parent_path()/"circuits",home/"circuits"}) {
        for (const auto* extension:{".png",".json"})
            if (auto path=localFile(folder,std::string(stem)+extension);!path.empty()) return path;
    }
    return fs::canonical(resolveCircuit(bundled,stem));
}

struct PackFiles {
    std::map<fs::path,fs::path> assets;
    std::size_t custom=0;
};

PackFiles inspectPack(const Pack& pack,const fs::path& bundled,const fs::path& home) {
    PackFiles result;
    const auto official=fs::weakly_canonical(bundled);
    for (const auto& [stem,host]:pack.settings.document()["venues"].as_object()) {
        const auto path=packCircuit(pack,bundled,home,stem);
        const bool fromGame=path.parent_path()==official;
        auto course=Circuit::load(path,fromGame && stem=="Adelaide_1995");
        require(!course.route.empty(),"Trace and save the route for "+stem+" before using it in GP1.");
        if (fromGame) continue;
        try {
            const auto length=course.length;
            auto layout=Course::from(std::move(course));
            (void)drivers::startingGrid(layout.nodes,layout.physics.get(),career::gridSize,length,false);
        } catch (const std::invalid_argument& error) {
            throw std::runtime_error(stem+": "+error.what()+" Move the start line to a straight with room for six cars.");
        }
        ++result.custom;
        result.assets.emplace("circuits"/path.filename(),path);
        const auto add=[&](std::string_view suffix) {
            const auto filename=sibling(path,suffix).filename();
            if (auto asset=localFile(path.parent_path(),filename);!asset.empty())
                result.assets.emplace("circuits"/filename,std::move(asset));
        };
        if (path.extension()==".png") for (auto layer:layers) add(layer);
        add(routeSuffix);
    }
    for (const auto& [driver,entry]:pack.settings.document()["portraits"].as_object()) {
        const fs::path filename=entry.as_string();
        const auto folder=pack.source.empty()?fs::path{}:pack.source.parent_path()/"portraits";
        auto portrait=localFile(folder,filename);
        if (portrait.empty()) portrait=localFile(home/"portraits",filename);
        if (portrait.empty()) continue; // A missing optional portrait uses generated art.
        result.assets.emplace("portraits"/filename,std::move(portrait));
    }
    return result;
}

void checkInstall(const PackFiles& files,const fs::path& destination) {
    for (const auto& [relative,source]:files.assets) {
        const auto target=destination/relative;
        if (relative.parent_path()!="circuits" || relative.stem().has_extension()) continue;
        if (relative.extension()==".png" || relative.extension()==".json") {
            for (auto suffix:layers) {
                const auto layer=sibling(relative,suffix);
                require(!fs::exists(destination/layer) || files.assets.contains(layer),
                        "Existing circuit layer conflicts with this pack: "+pathText(layer.filename())+".");
            }
            auto edits=sibling(relative,routeSuffix);
            auto other=sibling(relative,relative.extension()==".png"?".json":".png");
            require(!fs::exists(destination/edits) || files.assets.contains(edits),
                    "Existing circuit route conflicts with this pack: "+pathText(edits.filename())+".");
            require(!fs::exists(destination/other),"Existing circuit layout conflicts with this pack: "+pathText(other.filename())+".");
        }
    }
}
}

std::string pathText(const fs::path& path) {
    const auto value=path.u8string();
    return {value.begin(),value.end()};
}

fs::path sibling(const fs::path& base,std::string_view suffix) {
    auto filename=base.stem();
    filename+=suffix;
    return base.parent_path()/filename;
}

Circuit readPaint(const Input& input,const fs::path& home) {
    Stage stage(home/"Native");
    const auto path=stage.path/(input.source.empty()?fs::path("New Circuit.png"):sibling(input.source,".png").filename());
    savePaintedCircuit(path,input.columns,input.rows,input.paint);
    Copies layersCopy;
    copyLayers(layersCopy,input.source,path);
    auto result=Circuit::load(path);
    result.path=input.source;
    return result;
}

Circuit saveLayout(const Input& input,const Circuit& route,const fs::path& destination) {
    checkStem(destination);
    const auto output=fs::absolute(destination).lexically_normal();
    const bool designed=route.designHalfWidth.has_value();
    require(output.extension()==(designed?".json":".png"),designed?"Use a .json filename for this layout.":"Use a .png filename for this layout.");
    require(!fs::exists(sibling(output,".png")) && !fs::exists(sibling(output,".json")) &&
            !fs::exists(sibling(output,routeSuffix)),"Choose a new filename. This circuit already exists.");
    for (auto suffix:layers)
        require(!fs::exists(sibling(output,suffix)),"Choose a new filename. A circuit layer already uses this name.");
    Stage stage(output.parent_path());
    const auto temporary=stage.path/output.filename();
    Copies staging;
    if (input.paint.empty()) staging.add(input.source,temporary);
    else savePaintedCircuit(temporary,input.columns,input.rows,input.paint);
    if (!designed) copyLayers(staging,input.source,temporary);
    auto reloaded=Circuit::load(temporary);
    reloaded.applyEdits(route.edits());
    write_json_atomic(sibling(temporary,routeSuffix),route.edits());
    Copies outputFiles;
    // Publish the base last so the circuit picker never sees an incomplete bundle.
    if (!designed) copyLayers(outputFiles,temporary,output);
    outputFiles.add(sibling(temporary,routeSuffix),sibling(output,routeSuffix));
    outputFiles.add(temporary,output);
    outputFiles.committed=true;
    reloaded.path=fs::canonical(output);
    return reloaded;
}

void saveDesignViews(const fs::path& source,const fs::path& destination) {
    require(destination.extension()==".svg","Use a .svg filename for the design map.");
    const auto output=fs::absolute(destination).lexically_normal();
    const auto geometry=sibling(output,".geometry.json");
    const auto report=sibling(output,".report.json");
    require(!fs::exists(output) && !fs::exists(geometry) && !fs::exists(report),"Choose a new name for the designer exports.");
    const auto design=exportCircuitDesign(read_json(source,4u<<20),true,true);
    Stage stage(output.parent_path());
    write_file_atomic(stage.path/output.filename(),design.svg);
    write_json_atomic(stage.path/geometry.filename(),design.geometry);
    write_json_atomic(stage.path/report.filename(),design.report);
    Copies files;
    for (const auto& path:{geometry,report,output}) files.add(stage.path/path.filename(),path);
    files.committed=true;
}

Pack readPack(const fs::path& path) {
    require(path.extension()==".json","Choose a GP1 data pack JSON file.");
    auto data=career::Config{}.document();
    const auto source=fs::canonical(path);
    const auto overrides=read_json(source,511999);
    for (const auto& [key,value]:overrides.as_object()) {
        if (key=="rules" || key=="engines" || key=="components") {
            for (const auto& [setting,parameter]:value.as_object()) data[key][setting]=parameter;
        } else data[key]=value;
    }
    return {career::Config(std::move(data)),source};
}

std::size_t checkPack(const Pack& pack,const fs::path& circuits,const fs::path& home) {
    return inspectPack(pack,circuits,home).custom;
}

void exportPack(const Pack& pack,const fs::path& circuits,const fs::path& home,const fs::path& destination) {
    const auto output=fs::absolute(destination).lexically_normal();
    require(!fs::exists(output),"Choose a new folder for the data pack.");
    const auto files=inspectPack(pack,circuits,home);
    Stage stage(output.parent_path());
    Copies copies;
    for (const auto& [target,source]:files.assets) copies.add(source,stage.path/target);
    write_json_atomic(stage.path/"gp1.json",pack.settings.document());
    fs::rename(stage.path,output);
    copies.committed=true;
}

void installPack(const Pack& pack,const fs::path& circuits,const fs::path& home) {
    const auto files=inspectPack(pack,circuits,home);
    checkInstall(files,home);
    Copies copies;
    for (const auto& [target,source]:files.assets) copies.add(source,home/target,true);
    write_json_atomic(home/"gp1.json",pack.settings.document());
    copies.committed=true;
}
}
