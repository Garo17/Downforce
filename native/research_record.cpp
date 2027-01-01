#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "research_film.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <utility>

namespace df::film {
namespace {
struct Handle {
    HANDLE value=nullptr;
    Handle()=default;
    Handle(const Handle&)=delete;
    Handle& operator=(const Handle&)=delete;
    void close() {
        if (value && value!=INVALID_HANDLE_VALUE) CloseHandle(value);
        value=nullptr;
    }
    ~Handle(){close();}
};

struct Child {
    Handle process,input;
    void launch(const Path& exe,std::wstring args,const Path& output,const Path& diagnostics,bool pipe=false)
    {
        SECURITY_ATTRIBUTES attr{sizeof(SECURITY_ATTRIBUTES),nullptr,TRUE};
        Handle source,report,errors;
        if (pipe) {
            require(CreatePipe(&source.value,&input.value,&attr,1024*1024)!=0,"Cannot attach video input.");
            require(SetHandleInformation(input.value,HANDLE_FLAG_INHERIT,0)!=0,"Cannot isolate the encoder pipe.");
        } else source.value=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&attr,OPEN_EXISTING,0,nullptr);
        report.value=CreateFileW(output.c_str(),GENERIC_WRITE,FILE_SHARE_READ,&attr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        errors.value=CreateFileW(diagnostics.c_str(),GENERIC_WRITE,FILE_SHARE_READ,&attr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
        require(source.value!=INVALID_HANDLE_VALUE && report.value!=INVALID_HANDLE_VALUE &&
                errors.value!=INVALID_HANDLE_VALUE,"Cannot create the recording logs.");
        STARTUPINFOW startup{};startup.cb=sizeof(startup);
        startup.dwFlags=STARTF_USESTDHANDLES|STARTF_USESHOWWINDOW;startup.wShowWindow=SW_HIDE;
        startup.hStdInput=source.value;startup.hStdOutput=report.value;startup.hStdError=errors.value;
        PROCESS_INFORMATION info{};
        auto line=L"\""+exe.native()+L"\" "+args;
        require(CreateProcessW(exe.c_str(),line.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,
                output.parent_path().c_str(),&startup,&info)!=0,"Could not start FFmpeg or FFprobe.");
        process.value=info.hProcess;CloseHandle(info.hThread);
    }
    void wait()
    {
        input.close();
        DWORD code=1;
        const auto status=WaitForSingleObject(process.value,600'000);
        require(status==WAIT_OBJECT_0 && GetExitCodeProcess(process.value,&code) && code==0,
                "The video tool failed. See the diagnostic log in the output folder.");
        process.close();
    }
    ~Child() {
        input.close();
        if (process.value && WaitForSingleObject(process.value,10'000)==WAIT_TIMEOUT) {
            TerminateProcess(process.value,1);
            WaitForSingleObject(process.value,10'000);
        }
    }
};

Json verify(const Path& directory,int frames)
{
    const auto probe=read_json(directory/"streams.json");
    const auto& streams=probe.at("streams").as_array();
    require(streams.size()==2,"Expected one picture and one sound stream.");
    const auto& video=streams[0];
    const auto& audio=streams[1];
    require(video.at("codec_name")==Json("h264") && video.at("profile")==Json("High 4:4:4 Predictive") &&
        video.at("level").get<int>()==51 && video.at("pix_fmt")==Json("yuvj444p") &&
        video.at("width").get<int>()==width && video.at("height").get<int>()==height &&
        video.at("sample_aspect_ratio")==Json("1:1") && video.at("field_order")==Json("progressive") &&
        video.at("color_range")==Json("pc") && video.at("color_space")==Json("bt709") &&
        video.at("color_transfer")==Json("bt709") && video.at("color_primaries")==Json("bt709") &&
        video.at("r_frame_rate")==Json("60/1") && video.at("time_base")==Json("1/1000"),"Unexpected picture format.");
    require(audio.at("codec_name")==Json("flac") && audio.at("sample_rate")==Json("48000") &&
        audio.at("channels").get<int>()==2 && audio.at("sample_fmt")==Json("s32") &&
        audio.at("bits_per_raw_sample")==Json("24") && audio.at("time_base")==Json("1/1000"),
        "Unexpected audio format.");
    std::vector<std::pair<int,bool>> pictures;
    int blocks=0;
    for (const auto& packet:probe.at("packets").as_array()) {
        int pts=packet.at("pts").get<int>();
        if (packet.at("stream_index").as_integer()==0) {
            pictures.emplace_back(pts,packet.at("flags").as_string().find('K')!=std::string::npos);
        } else {
            require(std::abs(pts-blocks*4096./48.)<=.51,"FLAC block cadence changed.");
            ++blocks;
        }
    }
    require(blocks==(frames*samplesPerPicture+4095)/4096,"Unexpected FLAC block count.");
    std::ranges::sort(pictures);
    require(int(pictures.size())==frames,"A frame was lost during encoding.");
    int key=-fps,gap=0;
    for (int i=0;i<frames;++i) {
        const auto [stamp,intra]=pictures[i];
        require(std::abs(stamp-i*1000./fps)<=.51,"Frame timing is not continuous.");
        if (intra) {
            if (i) gap=std::max(gap,i-key);
            key=i;
        }
        require(i-key<fps,"Missing keyframe within one second.");
    }
    return Json::object({{"frames",frames},{"seconds",double(frames)/fps},{"stereo_blocks",blocks},
        {"largest_key_interval",gap},{"preset","fast"},{"streams",probe.at("streams")}});
}
} // namespace

struct Encoder::Impl {
    Options settings;
    Child writer;
    int frames=0,sent=0;
    Impl(const Options& opt,int expected):settings(opt),frames(expected) {
        require(fs::file_size(opt.audio/"audio.s32")==std::uint64_t(expected)*samplesPerPicture*8,
                "The audio master and shot sequence have different lengths.");
        std::wstring args=L"-hide_banner -nostdin -n -loglevel warning -f rawvideo -pix_fmt bgra "
            L"-video_size 2560x1440 -framerate 60 -i pipe:0 -f s32le -ar 48000 -ac 2 -i \""+
            (opt.audio/"audio.s32").native()+L"\" "
            L"-map 0:v:0 -map 1:a:0 -vf vflip,scale=out_color_matrix=bt709:out_range=full,format=yuvj444p,"
            L"setparams=range=full:color_primaries=bt709:color_trc=bt709:colorspace=bt709,setsar=1 "
            L"-fps_mode cfr -r 60 -c:v libx264 -preset fast -crf 15 -profile:v high444 -level:v 5.1 "
            L"-x264-params colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=on "
            L"-g 60 -pix_fmt yuvj444p -color_range pc -colorspace bt709 -color_primaries bt709 "
            L"-color_trc bt709 -threads:v 8 -c:a flac -ar 48000 -ac 2 -sample_fmt s32 -frame_size 4096 "
            L"-bits_per_raw_sample:a 24 -f matroska \""+(opt.video/"staging.mkv").native()+L"\"";
        writer.launch(opt.ffmpeg,args,opt.text/"encode.txt",opt.logs/"encode.log",true);
    }
};

Encoder::Encoder(const Options& opt,int frames):data(std::make_unique<Impl>(opt,frames)) {}
Encoder::~Encoder()=default;

void Encoder::send(const std::vector<unsigned char>& pixels)
{
    require(pixels.size()==std::size_t(width)*height*4 && data->sent<data->frames,"Wrong video frame size or count.");
    for (std::size_t start=0;start<pixels.size();) {
        DWORD bytes=0;
        require(WriteFile(data->writer.input.value,pixels.data()+start,DWORD(pixels.size()-start),&bytes,nullptr) &&
                bytes!=0,"Video encoding failed. Check encode.log.");
        start+=bytes;
    }
    ++data->sent;
}

void Encoder::finish(const Timeline& film)
{
    require(data->sent==data->frames,"Incomplete film.");
    data->writer.wait();
    const auto& opt=data->settings;
    Child probe;
    probe.launch(opt.ffprobe,L"-v error -print_format json -show_streams -show_packets "
        L"-show_entries packet=pts,flags,stream_index \""+(opt.video/"staging.mkv").native()+L"\"",
        opt.out/"streams.json",opt.logs/"probe.log");
    probe.wait();
    auto report=verify(opt.out,data->frames);
    report["generation"]=film.source.grid.generation();
    report["actor"]=film.source.grid.hash();
    report["exact_replay"]=film.exact;
    report["kind"]=opt.mode==Mode::movie?"full_race":"preview";
    const auto field=film.source.saved.is_null()?" - Mixed Grid":film.exact?"":" - Re-simulated";
    const auto filename="Adelaide 1989 - G"+std::to_string(film.source.grid.generation())+
        field+(opt.mode==Mode::movie?" - Full Race":" - Preview")+" - 1440p60.mkv";
    const auto movie=opt.video/filename;
    require(!fs::exists(movie),"Movie already exists.");
    report["file"]=filename;
    report["bytes"]=fs::file_size(opt.video/"staging.mkv");
    require(MoveFileW((opt.video/"staging.mkv").c_str(),movie.c_str())!=0,"Cannot publish recording without overwriting.");
    write_json_atomic(opt.out/"report.json",report);
    std::cout<<"Verified "<<filename<<" with "<<data->frames<<" pictures."<<std::endl;
}
} // namespace df::film
