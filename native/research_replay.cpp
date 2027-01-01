#include "research_film.hpp"
#include "grid_networks.hpp"
#include <iostream>
#include <cstdlib>

namespace df::film {
void usage()
{
    std::cout<<"DOWNFORCE-Replay --generation <Series/Gen382> --archive-job <name> [--assets <Windows>]\n"
             <<"  --archive-job  Fresh typed K: folders for video, sound, images and reports\n"
             <<"  --plan         Check the archive destinations without writing or simulating\n"
             <<"  --out <path>  Local verification only, instead of --archive-job\n"
             <<"  --verify      Verify a saved race or run the mixed grid, then write timing and shots (default)\n"
             <<"  --proof       Also capture a matched pair from every lens with the native OpenGL renderer\n"
             <<"  --preview     Verify the full result, then encode a two-second grid and cockpit test\n"
             <<"  --film        Encode every racing tick at 2560 x 1440 and 60 fps with stereo sound\n"
             <<"  --ffmpeg <ffmpeg.exe> [--ffprobe <ffprobe.exe>]   Only needed for video\n"
             <<"  --resimulate  Explicitly run an archived RC3 selection on current physics\n";
}

// One new directory in each type. Never reopen a partial recording or
// derive writable paths from a migrated checkpoint.
void archive(Options& opt,const std::wstring& job,bool plan)
{
    require(job.size()<=100 && !job.empty() && job.back()!=L' ' &&
            job.find_first_not_of(L"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-")==job.npos,
            "Use a short job name with letters, numbers, spaces, underscores or hyphens.");
    std::wstring upper=job;
    for (auto& c:upper) if (c>=L'a' && c<=L'z') c-=L'a'-L'A';
    require(upper!=L"NUL" && upper!=L"PRN" && upper!=L"CON" && upper!=L"AUX" &&
            !(upper.size()==4 && (upper.starts_with(L"COM") || upper.starts_with(L"LPT")) &&
              upper[3]>=L'1' && upper[3]<=L'9'),"Reserved job name.");
    const Path root=LR"(K:\Archive)";
    require(fs::is_regular_file(root/"ARCHIVE_SPEC.md"),"K: archive unavailable. Recording paused.");
    const auto suffix=Path("Downforce")/"tmp"/job;
    opt.out=root/"Data/JSON"/suffix;
    opt.images=root/"Images/PNG"/suffix;
    opt.video=root/"Video/MKV"/suffix;
    opt.audio=root/"Audio/S32"/suffix;
    opt.logs=root/"Data/LOG"/suffix;
    opt.text=root/"Documents/TXT"/suffix;
    const auto temp=root/"Data/TMP"/suffix;
    std::vector<Path> dirs{opt.out,temp};
    if (opt.mode!=Mode::verify) dirs.push_back(opt.images);
    if (opt.mode==Mode::movie || opt.mode==Mode::preview)
        dirs.insert(dirs.end(),{opt.video,opt.audio,opt.logs,opt.text});
    for (const auto& dir:dirs) {
        require(!fs::exists(dir),"Archive job exists. Choose a new name.");
        require(fs::weakly_canonical(dir)==dir,"Archive job must not traverse a link.");
    }
    if (plan) {
        for (const auto& dir:dirs) std::wcout<<dir.wstring()<<L'\n';
        return;
    }
    for (const auto& dir:dirs)
        require(fs::create_directories(dir),"Could not reserve a fresh archive folder.");
    require(_wputenv_s(L"TEMP",temp.c_str())==0 && _wputenv_s(L"TMP",temp.c_str())==0,
            "Cannot set recording temporary directory.");
    fs::current_path(temp);
}

int run(int argc,wchar_t** argv)
{
    if (argc<2) {usage();return 0;}
    Options settings;
    std::wstring job;
    bool plan=false;
    settings.assets=fs::absolute(argv[0]).parent_path();
    int modes=0;
    for (int i=1;i<argc;++i) {
        std::wstring_view key=argv[i];
        if (key==L"--help" || key==L"-h") {usage();return 0;}
        if (key==L"--resimulate") {settings.resimulate=true;continue;}
        if (key==L"--plan") {plan=true;continue;}
        if (key==L"--verify") {settings.mode=Mode::verify;++modes;continue;}
        if (key==L"--preview") {settings.mode=Mode::preview;++modes;continue;}
        if (key==L"--film") {settings.mode=Mode::movie;++modes;continue;}
        if (key==L"--proof") {settings.mode=Mode::proof;++modes;continue;}
        require(++i<argc && *argv[i] && !std::wstring_view(argv[i]).starts_with(L"--"),"Missing file or folder.");
        if (key==L"--archive-job") {job=argv[i];continue;}
        const auto path=fs::absolute(argv[i]);
        if (key==L"--generation") settings.generation=path;
        else if (key==L"--assets") settings.assets=path;
        else if (key==L"--out") settings.out=path;
        else if (key==L"--ffmpeg") settings.ffmpeg=path;
        else if (key==L"--ffprobe") settings.ffprobe=path;
        else throw std::invalid_argument("Unknown replay option.");
    }
    require(modes<=1,"Choose one of --verify, --proof, --preview or --film.");
    if (plan) {
        require(!job.empty() && settings.out.empty(),"Planning requires --archive-job.");
        archive(settings,job,true);
        return 0;
    }
    require(!settings.generation.empty() && (job.empty()!=settings.out.empty()),
            "Provide --generation and exactly one of --archive-job or --out.");
    require(!job.empty() || settings.mode==Mode::verify,"Media requires --archive-job <new name>.");
    if (settings.mode==Mode::movie || settings.mode==Mode::preview) {
        if (settings.ffprobe.empty()) settings.ffprobe=settings.ffmpeg.parent_path()/"ffprobe.exe";
        require(fs::is_regular_file(settings.ffmpeg) && fs::is_regular_file(settings.ffprobe),
                "Specify the installed --ffmpeg and --ffprobe paths to encode a movie.");
    }
    const auto street=drivers::loadModel(settings.assets/"Adelaide.dfai",settings.assets/"data");
    require(street && street->adelaide,"Missing the Adelaide circuit data.");
    if (!job.empty()) archive(settings,job,false);
    else require(fs::create_directories(settings.out),"Choose a new folder. Existing results will not be overwritten.");
    const auto race=replay(settings,street);
    if (settings.mode==Mode::verify) return 0;
    if (settings.mode!=Mode::proof) sound(settings,race,street);
    render(settings,race,street);
    return 0;
}
} // namespace df::film

int wmain(int argc,wchar_t** argv) try {
    return df::film::run(argc,argv);
} catch (const std::exception& e) {
    std::cerr<<"Replay failed. "<<e.what()<<std::endl;
    return 1;
}
