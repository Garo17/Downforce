#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <shobjidl.h>
#include <wrl/client.h>

#include "memory.hpp"
#include "grid_networks.hpp"
#include "route.hpp"

#include <array>
#include <filesystem>
#include <format>
#include <fstream>
#include <functional>
#include <future>
#include <iomanip>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <locale>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

namespace {
namespace fs = std::filesystem;
using Microsoft::WRL::ComPtr;

constexpr wchar_t gameName[] = L"DOWNFORCE-GL.exe";
constexpr wchar_t packName[] = L"Adelaide.dfpack";
constexpr wchar_t modelName[] = L"Adelaide.dfai";
constexpr wchar_t trainerName[] = L"DOWNFORCE-Train.exe";
constexpr std::array releaseFiles{gameName,packName,modelName,trainerName,L"DOWNFORCE-Circuit.exe",
    L"DOWNFORCE-FiveLap.exe",L"DOWNFORCE-Avoidance.exe",L"DOWNFORCE-Academy.exe",L"DOWNFORCE-Season.exe",
    L"DOWNFORCE-Compare.exe",L"DOWNFORCE-Export.exe",L"DOWNFORCE-Pilot.exe",
    L"DOWNFORCE-Grid.exe",L"DOWNFORCE-Corners.exe",
    L"DOWNFORCE-Rig.exe",L"DOWNFORCE-Helmet.exe",
    L"DOWNFORCE-Trace.exe",L"import-memory.exe",L"DOWNFORCE-Replay.exe",L"Read me.md"};
constexpr wchar_t radioFile[]=L"radio_clips.npz";
constexpr wchar_t hotLapFile[]=L"adelaide_v10.npz";
constexpr wchar_t crewFile[]=L"pit_crews.png";
constexpr wchar_t driverFile[]=L"sigma_1989.npz";
constexpr wchar_t demoFile[]=L"demo_1989.npz";
constexpr wchar_t garageFile[]=L"garage_1989.npz";
constexpr wchar_t menuLogoFile[]=L"garosoft-menu.png";
constexpr std::array publicFiles{L"grandstand-motion.json",L"public-footpaths.json",L"public-performers.npz"};
constexpr std::array cornerFiles{L"adelaide_1989.npz",L"adelaide_attack.npz",L"grid_07.npz",
                                 L"grid_red.npz",L"grid_blue.npz",L"grid_pearl.npz",L"grid_amber.npz"};

[[noreturn]] void windowsError(const char* message, DWORD code = GetLastError())
{
    throw std::system_error(static_cast<int>(code), std::system_category(), message);
}

struct CloseHandleOnExit {
    void operator()(HANDLE handle) const { CloseHandle(handle); }
};
using Handle = std::unique_ptr<void, CloseHandleOnExit>;

// The MSVC command line parser doubles backslashes before a closing quote.
std::wstring quote(std::wstring_view arg)
{
    std::wstring result = L"\"";
    size_t slashes = 0;
    for (wchar_t ch : arg) {
        if (ch == L'\\') {
            ++slashes;
            continue;
        }
        result.append(ch == L'"' ? 2 * slashes + 1 : slashes, L'\\');
        result += ch;
        slashes = 0;
    }
    result.append(2 * slashes, L'\\');
    result += L'"';
    return result;
}

DWORD run(const fs::path& directory, const std::vector<std::wstring>& args, DWORD timeout = INFINITE)
{
    std::wstring command;
    for (const auto& arg : args) {
        if (!command.empty()) command += L' ';
        command += quote(arg);
    }
    STARTUPINFOW start{};
    start.cb = sizeof(start);
    PROCESS_INFORMATION child{};
    std::cout << std::flush;
    if (!CreateProcessW(nullptr, command.data(), nullptr, nullptr, TRUE, 0, nullptr,
                        directory.c_str(), &start, &child))
        windowsError("Starting build command");
    CloseHandle(child.hThread);
    Handle process(child.hProcess);
    DWORD wait = WaitForSingleObject(process.get(), timeout);
    if (wait == WAIT_TIMEOUT) {
        if (TerminateProcess(process.get(), 1)) WaitForSingleObject(process.get(), 5000);
        throw std::runtime_error("Game smoke test timed out.");
    }
    if (wait != WAIT_OBJECT_0) windowsError("Waiting for build command");
    DWORD status = 0;
    if (!GetExitCodeProcess(process.get(), &status)) windowsError("Reading build command exit code");
    return status;
}

void checkedRun(const fs::path& directory, const std::vector<std::wstring>& args)
{
    if (auto status = run(directory, args); status != 0)
        throw std::runtime_error(fs::path(args.front()).filename().string() +
                                 " exited with status " + std::to_string(status) + ".");
}

void replaceFile(const fs::path& source, const fs::path& target)
{
    if (!MoveFileExW(source.c_str(), target.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH))
        windowsError("Replacing a build file");
}

void copyAsset(const fs::path& source, const fs::path& target)
{
    if (!fs::is_regular_file(source) || fs::file_size(source) == 0)
        throw std::runtime_error("Missing or empty build input: " + source.string());
    auto pending = target;
    pending += L".pending";
    try {
        fs::copy_file(source, pending, fs::copy_options::overwrite_existing);
        replaceFile(pending, target);
    } catch (...) {
        std::error_code ignored;
        fs::remove(pending, ignored);
        throw;
    }
}

void checkPack(const fs::path& path)
{
    std::array<char, 4> marker{};
    std::ifstream in(path, std::ios::binary);
    if (!in.seekg(-4, std::ios::end).read(marker.data(), marker.size()) ||
        marker != std::array{'E','N','D','!'})
        throw std::runtime_error("Missing or truncated Adelaide.dfpack: " + path.string());
}

void prepareAssets(const fs::path& assets, const fs::path& build)
{
    df::brain::Model::load(assets / modelName);
    copyAsset(assets / modelName, build / modelName);
    copyAsset(assets / "flag.ico", build / "flag.ico");
    copyAsset(assets.parent_path() / "docs" / "native.md", build / "Read me.md");
    fs::create_directories(build/"data");
    copyAsset(assets / menuLogoFile, build / "data" / menuLogoFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/radioFile,build/"data"/radioFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/hotLapFile,build/"data"/hotLapFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/crewFile,build/"data"/crewFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/driverFile,build/"data"/driverFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/demoFile,build/"data"/demoFile);
    copyAsset(assets.parent_path()/"downforce"/"data"/garageFile,build/"data"/garageFile);
    for (auto name:publicFiles) copyAsset(assets/"adelaide-source"/name,build/"data"/name);
    for (auto name:cornerFiles)
        copyAsset(assets.parent_path()/"downforce"/"data"/name,build/"data"/name);
    for (auto name:df::drivers::networkFiles)
        copyAsset(assets.parent_path()/"downforce"/"data"/name,build/"data"/name);
    fs::create_directories(build/"circuits");
    for (auto notes:{"1989.md","Adelaide_1995.md"})
        copyAsset(assets.parent_path()/"circuits"/notes,build/"circuits"/notes);
    for (const auto& f:fs::directory_iterator(assets.parent_path()/"circuits"))
        if (f.is_regular_file() && (f.path().filename().wstring().ends_with(L"_1989.md")
                              || f.path().extension()==".png" || f.path().extension()==".csv"
                              || f.path().extension()==".npz" || f.path().extension()==".json"))
            copyAsset(f.path(),build/"circuits"/f.path().filename());

    std::ofstream resource(build / "downforce.rc");
    resource.exceptions(std::ios::badbit | std::ios::failbit);
    resource << "1 ICON \"flag.ico\"\n";
    resource.close();
}

void bakePack(const fs::path& root,const fs::path& build)
{
    checkedRun(build,{(build/"DOWNFORCE-Export.exe").native(),L"--source",root.native(),L"--out",(build/packName).native()});
    checkPack(build/packName);
    const auto nodes = df::readRoute(build / packName);
    if (nodes.size() != 3780) throw std::runtime_error("Unexpected Adelaide course length.");
    std::ofstream route(build / "nodes.csv");
    route.exceptions(std::ios::badbit | std::ios::failbit);
    route.imbue(std::locale::classic());
    route << std::setprecision(std::numeric_limits<float>::max_digits10);
    for (const auto& n : nodes)
        route << n.x << ',' << n.y << ',' << n.z << ',' << n.left << ',' << n.right << '\n';
    route.close();
}

void compile(const fs::path& source, const fs::path& build, const std::wstring& clang)
{
    const std::vector<std::wstring> flags{clang, L"--driver-mode=cl", L"--target=x86_64-pc-windows-msvc",
        L"/c", L"/nologo", L"/std:c++20", L"/EHsc", L"/utf-8",
        L"/clang:-O3", L"-flto", L"/MT", L"/W4", L"/DUNICODE", L"/D_UNICODE"};
    auto inference=flags;
    wchar_t mode[2]{};
    const auto length=GetEnvironmentVariableW(L"DOWNFORCE_FAST_MATH",mode,2);
    if (length>1 || (length && mode[0]!=L'0' && mode[0]!=L'1'))
        throw std::runtime_error("DOWNFORCE_FAST_MATH must be 0 or 1.");
    const bool fast=!length || mode[0]==L'1';
    if (fast) inference.push_back(L"/clang:-ffast-math");
    inference.push_back((source/"inference.cpp").native());
    std::cout << "Driver inference fast math: " << (fast ? "on" : "off") << '\n';
    checkedRun(build,inference);

    checkedRun(build,{L"rc.exe",L"/nologo",L"downforce.rc"});
    const std::vector<std::string> simulation{
        "race","vehicle","chassis","wheels","powertrain","arrays","grid_networks","random_stream",
        "grid_driver","learning","json","gp_driver","track_probe","circuit","circuit_adelaide","circuit_png",
        "circuit_identity","circuit_kerbs","circuit_design","circuit_venue","circuit_suzuka","circuit_period","packed","weather","collision",
        "pit_crew","five_race","suzuka_demo","research_actor","research_senses","research_model","research_evolution",
        "research_score","research_train","research_judge","hazards","damage","live","rescue","director",
        "career","career_config","career_results","career_market","career_cups","career_world","career_eras",
        "career_congress","career_validate","career_archive","academy_data","academy_gru","academy_fit",
        "academy_race","academy_series","allocation","mechanics","strategy","staging","race_pits","factory",
        "factory_fit","factory_parts","factory_research","factory_engines","factory_motors","factory_briefs",
        "office","office_commercial","office_contracts","office_press","office_profiles","office_staff",
        "shakedown","weekend","weekend_time","weekend_orders","driver_condition","factory_innovation",
        "office_driver","office_mind","office_strategy","save_files","federation","federation_docket",
        "federation_safety","journal_codec","journal_state","journal","federation_control","record_key",
        "pilot","pilot_fit","legacy","legacy_race","legacy_envelope","formation","paddock_capture",
        "weekend_setup","pilot_cuda","research_compare","research_compare_report","corner_plan","corner_trial",
        "corner_training","drive_ui_v10","adelaide_specialists","academy_cuda","pilot_benchmark",
    };
    const std::vector<std::string> programs{
        "main","race_tests","chassis_tests","wheels_tests","arrays_tests","grid_networks_tests","memory_tests",
        "train","trace","import_memory","powertrain_tests","circuit_cli","calendar_bake","gp_tests","weather_tests",
        "research_tests","five_lap","avoidance","live_tests","career_tests","academy_tests","academy_cli","factory_tests",
        "office_tests","save_tests","strategy_tests","weekend_tests","season_run","record_tests",
        "journal_tests","federation_tests","compare_cli","export_cli","audio_race_tests","pilot_cli",
        "pilot_tests","export","export_baking","export_build","export_course","export_foliage","export_fonts",
        "export_geometry","export_ground","export_image","export_models","export_print","export_shaders",
        "export_texture","legacy_tests","personnel_tests","broadcast_tests","drive_ui_tests",
        "paddock_ui_tests","display_tests","creator_ui_tests","driver_ui_tests","venue_tests",
        "session_save_tests","research_compare_tests","research_film","research_film_tests","research_replay",
        "research_picture","research_mix","research_record","adelaide_specialists_tests","adelaide_game_tests",
        "grid_walk_tests","adelaide_tv_tests","adelaide_motion_tests","track_effects_tests",
        "adelaide_photo_tests","research_physics_tests","axle_tests","team_reports_tests","corner_cli",
        "corner_tests","grid_train","grid_practice","grid_fit","grid_pedal_fit","grid_road_fit",
        "grid_racecraft_fit","grid_fit_tests","academy_cuda_tests","legacy_desk_tests",
        "era_championship_tests","equipment_tests","rig_glb","rig_texture","rig_mesh","rig_clip","rig_tests",
        "rig_cli","rig_pit_art","helmet_mesh","helmet_export","adelaide_scene_tests",
    };
    const std::vector<std::string> graphics{
        "world","world_land","world_furniture","world_venue","world_forest","world_period","world_cars","world_effects",
        "period_masonry","period_landscape","period_places","period_europe","period_overseas",
        "period_riviera","period_parkland","period_posters",
        "adelaide_audience","adelaide_visitors",
        "render","hud","coachwork","coachwork_aero","coachwork_geometry","coachwork_driver","coachwork_damage",
        "coachwork_suspension","coachwork_transfer","coachwork_wheels","personnel","personnel_cast",
        "personnel_equipment","personnel_medical","personnel_models","personnel_rescue","garage_activity","pit_service_art","board","software_canvas","plan_car",
        "plan_track","capture","front","front_garage","front_start","front_charter","front_calendar",
        "front_office","front_racing","front_timing","ui_review","front_sound","audio","audio_engine",
        "audio_environment","audio_preferences","audio_scene","audio_tyres","radio","radio_race","sound_lab",
        "sound_lab_rigs","front_wall","front_stops","front_store","front_reports","tyre_review","front_launch","staff_ui",
        "staff_ui_management","staff_ui_market","staff_ui_profiles","staff_ui_commercial","staff_ui_media",
        "works_ui","works_ui_setup","works_ui_aero","works_ui_shop","works_ui_engines","works_ui_projects",
        "front_broadcast","race_commentary","demo","front_cockpit","front_team","exhibition","drive_ui","drive_ui_cards","drive_ui_map",
        "paddock_ui","paddock_ui_constructor","paddock_ui_federation","paddock_ui_history",
        "paddock_ui_archive","paddock_ui_registers","paddock_ui_photo","drive_ui_aircraft","display",
        "creator_ui","creator_ui_files","driver_ui","driver_ui_condition","driver_ui_team","driver_ui_pits",
        "inspection","inspection_scene","driver_ui_engineer","adelaide_game","grid_walk","grid_walk_cast",
        "grid_walk_motion","grid_walk_models","adelaide_show","adelaide_review","adelaide_response",
        "personnel_response_models","adelaide_wall","adelaide_wall_motion","adelaide_wall_models","adelaide_pit_boards",
        "adelaide_tv","adelaide_tv_scene","adelaide_tv_sets","adelaide_tv_cast","adelaide_tv_voice",
        "adelaide_body","adelaide_photo","adelaide_photo_gl","adelaide_photo_models","adelaide_photo_gallery",
        "track_effects","adelaide_visor","axle_gear","team_reports",
    };
    // Clang ignores /MP. Split the sources across six concurrent invocations.
    std::vector<std::vector<std::wstring>> batches(6,flags);
    size_t next=0;
    for (const auto& group:{simulation,programs,graphics})
        for (const auto& file:group) batches[next++ % batches.size()].push_back((source/(file+".cpp")).native());
    std::vector<std::future<void>> jobs;
    for (const auto& batch:batches)
        jobs.push_back(std::async(std::launch::async,checkedRun,std::cref(build),std::cref(batch)));
    for (auto& job:jobs) job.get();
    auto audio=flags;
    audio.insert(audio.end(),{L"/DDF_AUDIO_TEST",(source/"audio_tests.cpp").native()});
    checkedRun(build,audio);
    const auto linker=fs::path(clang).parent_path()/L"lld-link.exe";
    auto link=[&](std::wstring program, std::wstring primary, bool sim, const std::vector<std::wstring>& options) {
        std::vector<std::wstring> args{linker.native(),L"/nologo",L"/opt:lldlto=3",L"/OUT:"+program+L".exe",primary+L".obj"};
        if (sim) {
            for (const auto& file:simulation) args.push_back(fs::path(file+".obj").native());
            args.insert(args.end(),{L"inference.obj",L"windowscodecs.lib",L"ole32.lib",L"bcrypt.lib"});
        }
        args.insert(args.end(),options.begin(),options.end());
        checkedRun(build,args);
    };
    link(L"audio-tests",L"audio_tests",false,{L"audio_engine.obj",L"audio_environment.obj",L"audio_preferences.obj",L"audio_tyres.obj",
        L"radio.obj",L"arrays.obj",L"sound_lab.obj",L"sound_lab_rigs.obj",L"powertrain.obj",L"random_stream.obj"});
    std::vector<std::wstring> windowObjects{L"user32.lib",L"gdi32.lib",L"opengl32.lib",L"shell32.lib",L"comdlg32.lib",L"winmm.lib"};
    for (const auto& file:graphics) windowObjects.push_back(fs::path(file+".obj").native());
    link(L"broadcast-tests",L"broadcast_tests",true,windowObjects);
    link(L"display-tests",L"display_tests",true,windowObjects);
    link(L"drive-ui-tests",L"drive_ui_tests",true,windowObjects);
    link(L"paddock-ui-tests",L"paddock_ui_tests",true,windowObjects);
    link(L"session-save-tests",L"session_save_tests",true,windowObjects);
    link(L"legacy-desk-tests",L"legacy_desk_tests",true,windowObjects);
    link(L"equipment-tests",L"equipment_tests",true,windowObjects);
    link(L"era-championship-tests",L"era_championship_tests",true,windowObjects);
    link(L"adelaide-specialists-tests",L"adelaide_specialists_tests",true,windowObjects);
    link(L"adelaide-game-tests",L"adelaide_game_tests",true,windowObjects);
    auto withModels=windowObjects;
    withModels.insert(withModels.end(),{L"export.obj",L"export_models.obj"});
    link(L"adelaide-motion-tests",L"adelaide_motion_tests",true,withModels);
    link(L"adelaide-photo-tests",L"adelaide_photo_tests",true,windowObjects);
    link(L"adelaide-scenes",L"adelaide_scene_tests",true,windowObjects);
    link(L"track-effects-tests",L"track_effects_tests",true,windowObjects);
    link(L"axle-tests",L"axle_tests",true,windowObjects);
    link(L"team-reports-tests",L"team_reports_tests",true,windowObjects);
    link(L"research-physics-tests",L"research_physics_tests",true,{});
    link(L"adelaide-tv-tests",L"adelaide_tv_tests",true,windowObjects);
    link(L"grid-walk-tests",L"grid_walk_tests",true,windowObjects);
    link(L"creator-ui-tests",L"creator_ui_tests",true,windowObjects);
    link(L"driver-ui-tests",L"driver_ui_tests",true,windowObjects);
    auto replayObjects=windowObjects;
    replayObjects.insert(replayObjects.end(),{L"research_film.obj",L"research_picture.obj",L"research_mix.obj",L"research_record.obj"});
    link(L"DOWNFORCE-Replay",L"research_replay",true,replayObjects);
    windowObjects.insert(windowObjects.end(),{L"downforce.res",L"/SUBSYSTEM:WINDOWS"});
    link(L"DOWNFORCE-GL",L"main",true,windowObjects);
    link(L"race-tests",L"race_tests",true,{});
    link(L"chassis-tests",L"chassis_tests",false,{L"chassis.obj"});
    link(L"wheels-tests",L"wheels_tests",false,{L"wheels.obj"});
    link(L"arrays-tests",L"arrays_tests",false,{L"arrays.obj"});
    link(L"networks-tests",L"grid_networks_tests",true,{});
    link(L"memory-tests",L"memory_tests",false,{});
    link(L"DOWNFORCE-Train",L"train",true,{});
    link(L"DOWNFORCE-Trace",L"trace",true,{});
    link(L"import-memory",L"import_memory",false,{L"arrays.obj",L"bcrypt.lib"});
    link(L"powertrain-tests",L"powertrain_tests",false,{L"powertrain.obj",L"random_stream.obj"});
    link(L"DOWNFORCE-Circuit",L"circuit_cli",true,{L"calendar_bake.obj"});
    link(L"gp-tests",L"gp_tests",true,{});
    link(L"weather-tests",L"weather_tests",true,{});
    link(L"research-tests",L"research_tests",true,{});
    link(L"research-compare-tests",L"research_compare_tests",true,{});
    link(L"research-film-tests",L"research_film_tests",true,{L"research_film.obj"});
    link(L"DOWNFORCE-FiveLap",L"five_lap",true,{});
    link(L"DOWNFORCE-Avoidance",L"avoidance",true,{});
    link(L"live-tests",L"live_tests",true,{});
    link(L"career-tests",L"career_tests",true,{});
    link(L"venue-tests",L"venue_tests",true,{});
    link(L"academy-tests",L"academy_tests",true,{});
    link(L"DOWNFORCE-Academy",L"academy_cli",true,{});
    link(L"DOWNFORCE-Corners",L"corner_cli",true,{});
    const std::vector<std::wstring> personnelObjects{
        L"coachwork.obj",L"coachwork_aero.obj",L"coachwork_geometry.obj",L"coachwork_driver.obj",
        L"coachwork_damage.obj",L"coachwork_suspension.obj",L"coachwork_transfer.obj",L"coachwork_wheels.obj",
        L"personnel.obj",L"personnel_cast.obj",L"personnel_equipment.obj",L"personnel_medical.obj",
        L"personnel_models.obj",L"personnel_rescue.obj",L"personnel_response_models.obj",L"garage_activity.obj"};
    auto rigObjects=personnelObjects;
    rigObjects.insert(rigObjects.end(),{L"rig_mesh.obj",L"rig_texture.obj",L"rig_glb.obj",L"rig_clip.obj",
        L"rig_tests.obj",L"rig_pit_art.obj",L"export.obj"});
    link(L"DOWNFORCE-Rig",L"rig_cli",true,rigObjects);
    link(L"DOWNFORCE-Helmet",L"helmet_export",false,{L"helmet_mesh.obj",L"coachwork_geometry.obj",L"json.obj",L"bcrypt.lib"});
    link(L"corner-tests",L"corner_tests",true,{});
    const std::vector<std::wstring> coaching{L"grid_practice.obj",L"grid_fit.obj",L"grid_pedal_fit.obj",
                                             L"grid_road_fit.obj",L"grid_racecraft_fit.obj"};
    link(L"DOWNFORCE-Grid",L"grid_train",true,coaching);
    link(L"grid-fit-tests",L"grid_fit_tests",true,coaching);
    link(L"academy-cuda-tests",L"academy_cuda_tests",true,{});
    link(L"factory-tests",L"factory_tests",true,{});
    link(L"office-tests",L"office_tests",true,{});
    link(L"save-tests",L"save_tests",true,{});
    link(L"strategy-tests",L"strategy_tests",true,{});
    link(L"weekend-tests",L"weekend_tests",true,{});
    link(L"DOWNFORCE-Season",L"season_run",true,{});
    link(L"record-tests",L"record_tests",true,{});
    link(L"journal-tests",L"journal_tests",true,{});
    link(L"federation-tests",L"federation_tests",true,{});
    link(L"DOWNFORCE-Compare",L"compare_cli",false,{L"json.obj"});
    link(L"DOWNFORCE-Export",L"export_cli",true,{L"export.obj",L"export_baking.obj",L"export_build.obj",L"export_course.obj",L"export_foliage.obj",L"export_fonts.obj",L"export_geometry.obj",L"export_ground.obj",L"export_image.obj",L"export_models.obj",L"export_print.obj",L"export_shaders.obj",L"export_texture.obj",L"gdi32.lib",L"user32.lib",L"opengl32.lib"});
    link(L"audio-race-tests",L"audio_race_tests",true,{L"audio.obj",L"audio_engine.obj",L"audio_environment.obj",L"audio_preferences.obj",L"audio_scene.obj",L"audio_tyres.obj",L"radio.obj",L"radio_race.obj",L"sound_lab.obj",L"sound_lab_rigs.obj",L"winmm.lib"});
    link(L"DOWNFORCE-Pilot",L"pilot_cli",true,{});
    link(L"pilot-tests",L"pilot_tests",true,{});
    auto personnelChecks=personnelObjects;
    personnelChecks.insert(personnelChecks.end(),{L"adelaide_pit_boards.obj",L"pit_service_art.obj"});
    link(L"personnel-tests",L"personnel_tests",true,personnelChecks);
    link(L"legacy-tests",L"legacy_tests",true,{});
}
void smoke(const fs::path& root, const fs::path& folder, const fs::path& review)
{
    fs::create_directories(review);
    const auto report = review / "result.txt";
    fs::remove(report);
    const auto game = folder / gameName;
    auto status = run(root, {game.native(), L"--smoke-test", review.native()}, 300'000);
    std::ifstream result(report);
    std::string line, last;
    while (std::getline(result, line)) {
        std::cout << line << '\n';
        last = line;
    }
    if (status || !result.eof() || last != "PASS")
        throw std::runtime_error("Game smoke test failed for " + game.string() + ".");
    const auto screens=review/L"interface";
    fs::remove(screens/L"ui.log");
    if (run(root,{game.native(),L"--ui-test",screens.native()},600'000))
        throw std::runtime_error("Player interface test failed. See "+screens.string());
    std::ifstream ui(screens/L"ui.log");
    last.clear();
    while (std::getline(ui,line)) last=line;
    if (!ui.eof() || last!="PASS") throw std::runtime_error("Missing interface test result.");
    const auto circuit=review/L"exhibition";
    if (run(root,{game.native(),L"--adelaide-test",circuit.native()},300'000))
        throw std::runtime_error("Adelaide exhibition test failed. See "+circuit.string());
    std::ifstream show(circuit/L"adelaide.log");
    last.clear();
    while (std::getline(show,line)) last=line;
    if (!show.eof() || last!="PASS") throw std::runtime_error("Missing Adelaide exhibition result.");
    auto checkStart=[&](const wchar_t* label,std::vector<std::wstring> args,const std::string& expected,bool software=false) {
        const auto output=review/label;
        args.insert(args.begin(),game.native());
        args.insert(args.end(),{L"--smoke-test",output.native()});
        fs::remove(output/"result.txt");
        if (run(root,args,180'000)) throw std::runtime_error("Could not launch "+expected);
        std::ifstream input(output/"result.txt");
        std::string opened,pass;
        if (!std::getline(input,opened) || opened!=expected || !std::getline(input,pass) || pass!="PASS" ||
            !fs::is_regular_file(output/"launch.png") || fs::file_size(output/"launch.png")<1024)
            throw std::runtime_error("Unexpected startup screen: "+opened+". Expected "+expected);
        std::ifstream backend(output/"backend.txt");
        std::string mode;
        if (!std::getline(backend,mode) || mode!=(software?"Software":"OpenGL"))
            throw std::runtime_error("Unexpected display backend for "+expected);
        std::cout<<opened<<'\n';
    };
    checkStart(L"charter",{L"--campaign"},"Opened charter");
    checkStart(L"rain",{L"--wet-3d",L"Mizuki"},"Opened live for Mizuki");
    checkStart(L"suzuka",{L"--race-3d",L"Suzuka_1989"},"Opened live for Suzuka 1989");
    checkStart(L"suzuka-sprint",{L"--suzuka-sprint"},"Opened Suzuka with 26 cars");
    checkStart(L"spectator",{L"--watch"},"Opened Adelaide with 26 cars");
    checkStart(L"software",{L"--software",L"--solo"},"Opened Adelaide with 1 car",true);
    std::cout<<"Garage, Sound Lab, career files, start modes and race weekend controls passed.\n";
}

void comCheck(HRESULT result, const char* message)
{
    if (FAILED(result))
        throw std::system_error(result, std::system_category(), message);
}

struct ComApartment {
    ComApartment() { comCheck(CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED), "Initializing COM"); }
    ~ComApartment() { CoUninitialize(); }
};

ComPtr<IShellLinkW> shellLink()
{
    ComPtr<IShellLinkW> link;
    comCheck(CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER,
                              IID_PPV_ARGS(link.GetAddressOf())), "Creating launcher shortcut");
    return link;
}

void writeShortcut(const fs::path& pending, const fs::path& target, const fs::path& shortcut)
{
    ComApartment com;
    auto link = shellLink();
    const auto folder = target.parent_path();
    comCheck(link->SetPath(target.c_str()), "Setting shortcut target");
    comCheck(link->SetWorkingDirectory(folder.c_str()), "Setting shortcut working directory");
    comCheck(link->SetArguments(L""), "Setting shortcut arguments");
    ComPtr<IPersistFile> file;
    comCheck(link.As(&file), "Opening shortcut storage");
    comCheck(file->Save(pending.c_str(), TRUE), "Saving launcher shortcut");

    auto verify = shellLink();
    comCheck(verify.As(&file), "Opening saved shortcut storage");
    comCheck(file->Load(pending.c_str(), STGM_READ), "Reading launcher shortcut");
    std::array<wchar_t, 32768> path{}, working{};
    std::array<wchar_t, 512> arguments{};
    comCheck(verify->GetPath(path.data(), static_cast<int>(path.size()), nullptr, SLGP_RAWPATH),
             "Reading shortcut target");
    comCheck(verify->GetWorkingDirectory(working.data(), static_cast<int>(working.size())),
             "Reading shortcut working directory");
    comCheck(verify->GetArguments(arguments.data(), static_cast<int>(arguments.size())),
             "Reading shortcut arguments");
    if (_wcsicmp(path.data(), target.c_str()) || _wcsicmp(working.data(), folder.c_str()) || arguments[0])
        throw std::runtime_error("Saved launcher shortcut properties differ from the verified build.");

    file.Reset();
    verify.Reset();
    link.Reset();
    replaceFile(pending, shortcut);
}

fs::path reserveDirectory(const fs::path& parent, const std::wstring& name)
{
    for (unsigned suffix = 0; suffix < 1000; ++suffix) {
        const auto path = parent / (suffix ? name + L"-" + std::to_wstring(suffix) : name);
        if (fs::create_directory(path)) return path;
    }
    throw std::runtime_error("Could not reserve a unique release directory.");
}

fs::path releasePath(const wchar_t* setting,const fs::path& fallback)
{
    const DWORD size=GetEnvironmentVariableW(setting,nullptr,0);
    if (!size) return fallback;
    std::wstring value(size,L'\0');
    const DWORD copied=GetEnvironmentVariableW(setting,value.data(),size);
    if (!copied || copied>=size) throw std::runtime_error("Could not read the native release directory.");
    value.resize(copied);
    const fs::path path=value;
    if (!path.is_absolute()) throw std::runtime_error("Use an absolute directory for native release storage.");
    return path;
}
void publishBuild(const fs::path& root, const fs::path& build, const fs::path& review)
{
    const auto parent=releasePath(L"DOWNFORCE_NATIVE_RELEASES",root/"output"/"Native");
    fs::create_directories(parent);
    SYSTEMTIME now{};
    GetLocalTime(&now);
    const auto release = reserveDirectory(parent, std::format(L"{:04}{:02}{:02}-{:02}{:02}{:02}",
                                          now.wYear, now.wMonth, now.wDay, now.wHour, now.wMinute, now.wSecond));
    const auto folder = release / "Windows";
    fs::path pending;
    try {
        fs::create_directory(folder);
        for (const auto name : releaseFiles) fs::copy_file(build / name, folder / name);
        fs::create_directory(folder/"data");
        copyAsset(build/"data"/menuLogoFile,folder/"data"/menuLogoFile);
        copyAsset(build/"data"/radioFile,folder/"data"/radioFile);
        copyAsset(build/"data"/hotLapFile,folder/"data"/hotLapFile);
        copyAsset(build/"data"/crewFile,folder/"data"/crewFile);
        copyAsset(build/"data"/driverFile,folder/"data"/driverFile);
        copyAsset(build/"data"/demoFile,folder/"data"/demoFile);
        copyAsset(build/"data"/garageFile,folder/"data"/garageFile);
        for (auto name:publicFiles) copyAsset(build/"data"/name,folder/"data"/name);
        for (auto name:cornerFiles) copyAsset(build/"data"/name,folder/"data"/name);
        for (auto name:df::drivers::networkFiles)
            fs::copy_file(build/"data"/name,folder/"data"/name);
        fs::create_directory(folder/"circuits");
        for (const auto& f:fs::directory_iterator(build/"circuits"))
            if (f.is_regular_file()) copyAsset(f.path(),folder/"circuits"/f.path().filename());
        smoke(root, folder, review);
        pending = reserveDirectory(root, L".latest-build-" + release.filename().native());
        writeShortcut(pending / "Latest Build.lnk", folder / gameName, root / "Latest Build.lnk");
    } catch (...) {
        std::error_code ignored;
        if (!pending.empty()) {
            fs::remove(pending / "Latest Build.lnk", ignored);
            fs::remove(pending, ignored);
        }
        for (const auto name : releaseFiles) fs::remove(folder / name, ignored);
        for (auto name:df::drivers::networkFiles) fs::remove(folder/"data"/name,ignored);
        fs::remove(folder/"data"/radioFile,ignored);
        fs::remove(folder/"data"/hotLapFile,ignored);
        fs::remove(folder/"data"/crewFile,ignored);
        fs::remove(folder/"data"/driverFile,ignored);
        fs::remove(folder/"data"/demoFile,ignored);
        fs::remove(folder/"data"/garageFile,ignored);
        fs::remove(folder/"data"/menuLogoFile,ignored);
        for (auto name:publicFiles) fs::remove(folder/"data"/name,ignored);
        for (auto name:cornerFiles) fs::remove(folder/"data"/name,ignored);
        fs::remove(folder/"data",ignored);
        if (fs::is_directory(folder/"circuits",ignored)) {
            for (const auto& f:fs::directory_iterator(folder/"circuits",ignored)) fs::remove(f.path(),ignored);
            fs::remove(folder/"circuits",ignored);
        }
        fs::remove(folder, ignored);
        fs::remove(release, ignored);
        throw;
    }
    std::error_code ignored;
    fs::remove(pending, ignored);
    std::wcout << L"Published " << (folder / gameName).native() << L'\n';
}

void buildProject(const fs::path& root, const std::wstring& clang, bool publish)
{
    const auto build=releasePath(L"DOWNFORCE_NATIVE_BUILD",root/"build"/"native");
    const auto review = build / "review";
    fs::create_directories(build);
    const auto sandbox=build/"isolated-test-home";
    fs::create_directories(sandbox);
    if (!SetEnvironmentVariableW(L"DOWNFORCE_HOME",sandbox.c_str()))
        throw std::runtime_error("Could not isolate player data for the build checks.");
    const auto lockFile = build / ".native-build.lock";
    HANDLE rawLock = CreateFileW(lockFile.c_str(), GENERIC_WRITE, 0, nullptr, OPEN_ALWAYS,
                                 FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    if (rawLock == INVALID_HANDLE_VALUE) windowsError("Acquiring exclusive native build directory");
    Handle lock(rawLock);
    fs::remove(review / "result.txt");

    std::cout << "Preparing Adelaide assets.\n";
    prepareAssets(root / "assets", build);
    std::cout << "Compiling DOWNFORCE and native tools.\n";
    compile(root / "native", build, clang);
    // Git checkouts can omit the painted calendar. Keep user-provided PNGs
    // authoritative and generate missing layouts in the build tree only.
    const auto calendar=build/("calendar-"+std::to_string(GetCurrentProcessId())+"-"+std::to_string(GetTickCount64()));
    checkedRun(build,{(build/"DOWNFORCE-Circuit.exe").native(),L"--build-calendar",calendar.native()});
    int generated=0,restored=0;
    for (const auto& file:fs::directory_iterator(calendar)) {
        if (file.is_regular_file() && file.path().extension()==".png") {
            ++generated;
            const auto name=file.path().filename();
            if (!fs::exists(root/"circuits"/name)) {
                copyAsset(file.path(),build/"circuits"/name);
                ++restored;
            }
        }
    }
    if (generated!=15) throw std::runtime_error("Incomplete GP1 calendar bake.");
    std::cout<<"Calendar regenerated 15 images. Used "<<restored<<" missing source images.\n";
    bakePack(root,build);
    std::cout << "Running native tests.\n";
    checkedRun(build,{(build/"chassis-tests.exe").native()});
    checkedRun(build,{(build/"wheels-tests.exe").native()});
    checkedRun(build,{(build/"powertrain-tests.exe").native()});
    checkedRun(build,{(build/"arrays-tests.exe").native(),(root/"downforce"/"data").native(),L"test-arrays"});
    checkedRun(build,{(build/"networks-tests.exe").native(),L"data"});
    const auto fresh=build/("specialist-check-"+std::to_string(GetCurrentProcessId())+"-"+std::to_string(GetTickCount64()));
    checkedRun(build,{(build/"corner-tests.exe").native(),build.native(),(fresh/"corners").native()});
    checkedRun(build,{(build/"DOWNFORCE-Rig.exe").native(),L"check",(build/"data").native()});
    const auto artwork=reserveDirectory(fresh.parent_path(),L"pit-crew-art");
    for (const auto* outfit:{L"standard",L"catgirls",L"schoolgirls",L"maids"})
        for (const auto* command:{L"crew",L"pit-stop"}) {
            const auto model=artwork/(std::wstring(outfit)+L"-"+command+L".glb");
            checkedRun(build,{(build/"DOWNFORCE-Rig.exe").native(),command,outfit,model.native(),build.native()});
            if (fs::file_size(model)<512) throw std::runtime_error("Empty pit-crew export.");
        }
    const auto helmet=fresh/"helmet.glb";
    checkedRun(build,{(build/"DOWNFORCE-Helmet.exe").native(),L"--output",helmet.native()});
    if (fs::file_size(helmet)<512) throw std::runtime_error("Empty helmet export.");
    checkedRun(build,{(build/"grid-fit-tests.exe").native(),build.native(),(fresh/"grid").native()});
    checkedRun(build,{(build/"pilot-tests.exe").native(),L"circuits",L"data\\driver.npz",L"pilot-check"});
    checkedRun(build,{(build/"personnel-tests.exe").native(),L"."});
    checkedRun(build,{(build/"adelaide-scenes.exe").native(),L"."});
    checkedRun(build,{(build/"broadcast-tests.exe").native(),L".",packName,L"both"});
    checkedRun(build,{(build/"display-tests.exe").native(),L".",packName});
    checkedRun(build,{(build/"drive-ui-tests.exe").native(),L".",packName,L"drive-check"});
    checkedRun(build,{(build/"adelaide-specialists-tests.exe").native(),build.native()});
    checkedRun(build,{(build/"adelaide-game-tests.exe").native(),build.native()});
    checkedRun(build,{(build/"adelaide-motion-tests.exe").native(),(root/"assets"/"adelaide-source").native()});
    checkedRun(build,{(build/"adelaide-tv-tests.exe").native(),build.native()});
    checkedRun(build,{(build/"grid-walk-tests.exe").native()});
    checkedRun(build,{(build/"paddock-ui-tests.exe").native(),root.native(),build.native(),L"paddock-check"});
    checkedRun(build,{(build/"creator-ui-tests.exe").native(),L".",packName,L"creator-check"});
    checkedRun(build,{(build/"driver-ui-tests.exe").native(),L".",L"driver-check"});
    const auto testJob=[&](const wchar_t* label) {
        const auto job=reserveDirectory(sandbox,label);
        const auto profile=reserveDirectory(job,L"home");
        if (!SetEnvironmentVariableW(L"DOWNFORCE_HOME",profile.c_str()))
            throw std::runtime_error("Could not isolate an interactive test.");
        return job;
    };
    const auto sessionHome=reserveDirectory(sandbox,L"manual-saves");
    if (!SetEnvironmentVariableW(L"DOWNFORCE_HOME",sessionHome.c_str()))
        throw std::runtime_error("Could not isolate manual-save tests.");
    checkedRun(build,{(build/"session-save-tests.exe").native(),build.native()});
    testJob(L"legacy-desks");
    checkedRun(build,{(build/"legacy-desk-tests.exe").native(),build.native()});
    const auto championship=testJob(L"era-championship");
    checkedRun(build,{(build/"era-championship-tests.exe").native(),build.native(),
                      reserveDirectory(championship,L"images").native(),L"after"});
    const auto equipment=testJob(L"garage-equipment");
    checkedRun(build,{(build/"equipment-tests.exe").native(),build.native(),equipment.native()});
    const auto reports=testJob(L"team-reports");
    checkedRun(build,{(build/"team-reports-tests.exe").native(),build.native(),reports.native()});
    if (!SetEnvironmentVariableW(L"DOWNFORCE_HOME",sandbox.c_str()))
        throw std::runtime_error("Could not reset test storage.");
    checkedRun(build,{(build/"legacy-tests.exe").native(),L".",L"save-check"});
    checkedRun(build,{(build/"gp-tests.exe").native(),L"."});
    checkedRun(build,{(build/"weather-tests.exe").native(),L"."});
    checkedRun(build,{(build/"research-tests.exe").native()});
    checkedRun(build,{(build/"research-compare-tests.exe").native()});
    checkedRun(build,{(build/"research-film-tests.exe").native()});
    checkedRun(build,{(build/"live-tests.exe").native(),L"."});
    checkedRun(build,{(build/"career-tests.exe").native(),L"career-check"});
    checkedRun(build,{(build/"venue-tests.exe").native(),L".",L"venue-check"});
    checkedRun(build,{(build/"factory-tests.exe").native(),L"."});
    checkedRun(build,{(build/"office-tests.exe").native(),L"office-check"});
    checkedRun(build,{(build/"strategy-tests.exe").native(),L"."});
    checkedRun(build,{(build/"weekend-tests.exe").native(),L"."});
    checkedRun(build,{(build/"save-tests.exe").native(),L"save-check"});
    checkedRun(build,{(build/"journal-tests.exe").native(),L".",L"save-check"});
    checkedRun(build,{(build/"record-tests.exe").native(),L"circuits"});
    checkedRun(build,{(build/"federation-tests.exe").native(),L"",L"."});
    checkedRun(build,{(build/"academy-tests.exe").native(),L".",L"academy-check",(root/"downforce"/"data").native(),L"-",L"--resume"});
    checkedRun(build, {(build / "race-tests.exe").native(), L"nodes.csv", modelName});
    checkedRun(build, {(build / "audio-tests.exe").native(),L"data\\radio_clips.npz",L"audio-check"});
    checkedRun(build, {(build / "audio-race-tests.exe").native(),L".",L"data\\radio_clips.npz"});
    checkedRun(build, {(build / "memory-tests.exe").native(), modelName});
    checkedRun(root, {(build / trainerName).native(), L"--check"});
    std::cout << "Checking the game from outside its build folder.\n";
    smoke(root, build, review);
    if (publish) publishBuild(root, build, review);
}
} // namespace

int wmain(int argc, wchar_t** argv)
{
    if (argc < 3 || argc > 4 || (argc == 4 && std::wstring_view(argv[3]) != L"--publish")) {
        std::cerr << "Usage: native-release.exe <project root> <clang executable> [--publish]\n";
        return 2;
    }
    try {
        buildProject(fs::absolute(argv[1]).lexically_normal(), argv[2], argc == 4);
    } catch (const std::exception& error) {
        std::cerr << "Native build failed. " << error.what() << '\n';
        return 1;
    }
    return 0;
}
