#pragma once
#include <filesystem>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace df::desktop {

// Arguments are parsed before opening a window. A failed verification command
// writes its diagnostic in the requested test directory, including parse errors.
struct LaunchOptions {
    std::filesystem::path test,weights,driverPath,track,corners,gridModels,referenceSaves;
    std::string direct;
    std::optional<unsigned> variation;
    bool solo=false,watch=false,sprint=false,muted=false,software=false;
    bool measure=false,fullRace=false,uiTest=false,checkAdelaide=false,reviewAdelaideFrames=false;

    bool selected() const {
        return !direct.empty() || !track.empty() || solo || sprint || watch;
    }
    void parse(const std::vector<std::wstring_view>& args) {
        const auto diagnostic=[](std::wstring_view option) {
            return option==L"--smoke-test" || option==L"--ui-test" || option==L"--adelaide-test" ||
                   option==L"--adelaide-review" || option==L"--benchmark" || option==L"--race-benchmark";
        };
        for (size_t i=0;i+1<args.size();++i) {
            if (diagnostic(args[i]) && !args[i+1].empty() && !args[i+1].starts_with(L"--")) {
                test=args[i+1];
                break;
            }
        }
        bool smokeLive=false,testing=false;
        auto mode=[&](const std::string& name) {
            if (!direct.empty() && direct!=name) throw std::runtime_error("Choose a single starting mode.");
            direct=name;
        };
        auto circuit=[&](std::wstring_view path) {
            if (!track.empty() || path.empty()) throw std::runtime_error("Specify one circuit name or file.");
            track=path;
        };
        for (size_t i=0;i<args.size();++i) {
            auto arg=args[i];
            auto next=[&]() {
                if (++i>=args.size() || args[i].empty() || args[i].starts_with(L"--"))
                    throw std::runtime_error("Missing a value after a launch option.");
                return args[i];
            };
            if (diagnostic(arg)) {
                if (testing) throw std::runtime_error("Choose one test or benchmark.");
                testing=true;
                test=next();
                uiTest=arg==L"--ui-test";
                reviewAdelaideFrames=arg==L"--adelaide-review";
                checkAdelaide=reviewAdelaideFrames || arg==L"--adelaide-test";
                fullRace=arg==L"--race-benchmark";
                measure=fullRace || arg==L"--benchmark";
            } else if (arg==L"--model") weights=next();
            else if (arg==L"--driver-policy") driverPath=next();
            else if (arg==L"--reference-saves") referenceSaves=next();
            else if (arg==L"--corner-plans") corners=next();
            else if (arg==L"--grid-models") gridModels=next();
            else if (arg==L"--circuit") circuit(next());
            else if (arg==L"--solo") solo=true;
            else if (arg==L"--sprint") sprint=true;
            else if (arg==L"--watch") watch=true;
            else if (arg==L"--mute") muted=true;
            else if (arg==L"--campaign") mode("campaign");
            else if (arg==L"--adelaide-grid") mode("watch");
            else if (arg==L"--adelaide-1989") mode("attack");
            else if (arg==L"--adelaide-sprint") mode("pair");
            else if (arg==L"--adelaide-v10") mode("v10");
            else if (arg==L"--suzuka-grid") mode("suzuka-watch");
            else if (arg==L"--suzuka-1989") mode("suzuka-attack");
            else if (arg==L"--suzuka-duel") mode("suzuka-pair");
            else if (arg==L"--suzuka-sprint") mode("suzuka-sprint");
            else if (arg==L"--suzuka-trial") mode("suzuka-trial89");
            else if (arg==L"--suzuka-v10") mode("suzuka-v10");
            else if (arg==L"--suzuka-demo") mode("suzuka-demo");
            else if (arg==L"--adelaide-seed" || arg==L"--suzuka-seed") {
                auto digits=next();
                if (digits.size()>10 || digits.find_first_not_of(L"0123456789")!=digits.npos ||
                    std::stoull(std::wstring(digits))>0xffffffffull)
                    throw std::runtime_error("Provide an unsigned 32-bit race seed.");
                variation=unsigned(std::stoull(std::wstring(digits)));
            } else if (arg==L"--wet-3d") mode("wet");
            else if (arg==L"--race-3d" || arg==L"--goldstone-3d") mode("dry");
            else if (arg==L"--smoke-live") smokeLive=true;
            else if (arg==L"--software") software=true;
            else if (arg.starts_with(L"--")) throw std::runtime_error("Unknown DOWNFORCE launch option.");
            else circuit(arg);
        }
        if (int(solo)+int(watch)+int(sprint)+int(!direct.empty())>1)
            throw std::runtime_error("Choose one race, time trial or campaign mode.");
        if (!track.empty() && !direct.empty() && direct!="dry" && direct!="wet")
            throw std::runtime_error("Use a custom circuit with a standalone session.");
        if (!referenceSaves.empty() && !uiTest)
            throw std::runtime_error("Use --reference-saves only with --ui-test DIR.");
        if (smokeLive) {
            if (test.empty() || direct!="watch" || uiTest || measure || checkAdelaide)
                throw std::runtime_error("Use --smoke-live with --adelaide-grid --smoke-test DIR.");
            checkAdelaide=true;
        }
        if (software && (measure || uiTest || checkAdelaide))
            throw std::runtime_error("This graphics test needs OpenGL. Use --software with --smoke-test for a software launch check.");
    }
};
} // namespace df::desktop
