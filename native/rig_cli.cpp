#include "rig_glb.hpp"
#include <iostream>

namespace {
using namespace df;
using namespace df::rig;

void use() {
    std::cout<<"DOWNFORCE-Rig export CHARACTER.npz NEW.glb\n"
               "DOWNFORCE-Rig bake EDITED.glb NEW.npz\n"
               "DOWNFORCE-Rig check DATA_DIRECTORY [NEW_OUTPUT_DIRECTORY]\n"
               "DOWNFORCE-Rig crew OUTFIT NEW.glb [GAME_DIRECTORY]\n"
               "DOWNFORCE-Rig pit-stop OUTFIT NEW.glb [GAME_DIRECTORY]\n"
               "Outfits: standard, catgirls, schoolgirls, maids.\n"
               "Use a supplied grid or seated driver. Keep vertex attributes, material groups,\n"
               "joint order, rig extras and animation samples. All data is embedded locally.\n";
}
void newOutput(const fs::path& output,std::wstring_view suffix) {
    const auto path=fs::absolute(output);
    check(!fs::exists(path) && !fs::is_symlink(path) && path.extension()==suffix &&
          fs::is_directory(path.parent_path()),"Choose a new file with the right extension in an existing directory.");
}
}

int wmain(int argc,wchar_t** argv) try {
    if (argc==1 || std::wstring_view(argv[1])==L"--help") {use();return 0;}
    const std::wstring_view op=argv[1];
    if ((op==L"crew" || op==L"pit-stop") && (argc==4 || argc==5)) {
        constexpr std::array<std::wstring_view,4> outfits{L"standard",L"catgirls",L"schoolgirls",L"maids"};
        const auto outfit=std::ranges::find(outfits,std::wstring_view(argv[2]));
        check(outfit!=outfits.end(),"Choose standard, catgirls, schoolgirls or maids.");
        const fs::path file=argv[3];
        const auto game=argc==5?fs::absolute(argv[4]):fs::absolute(argv[0]).parent_path();
        newOutput(file,L".glb");
        const auto bytes=buildPitArtwork(game,int(outfit-outfits.begin()),op==L"pit-stop").encode();
        write_file_atomic(file,{reinterpret_cast<const char*>(bytes.data()),bytes.size()});
        std::wcout<<L"Exported "<<file.wstring()<<L'\n';
        return 0;
    }
    if (op==L"check" && (argc==3 || argc==4)) {
        exercise(argv[2],argc==4?fs::path(argv[3]):fs::path{});
        return 0;
    }
    if (argc!=4 || (op!=L"export" && op!=L"bake")) {use();return 1;}
    const fs::path source=argv[2],file=argv[3];
    const bool writeMesh=op==L"export";
    newOutput(file,writeMesh?L".glb":L".npz");
    const auto data=writeMesh?npz::read(source,maxAsset):bake(Container::open(source));
    const auto info=validate(data);
    if (writeMesh) {
        const auto bytes=build(data).encode();
        write_file_atomic(file,{reinterpret_cast<const char*>(bytes.data()),bytes.size()});
    } else npz::write(file,data);
    std::cout<<(info.seated?"Driver":"Grid")<<" rig, "<<info.points<<" vertices, "<<info.triangles
             <<" triangles, "<<info.joints<<" joints, "<<info.frames<<" frames.\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr<<"Rig conversion failed. "<<e.what()<<'\n';
    return 1;
}
