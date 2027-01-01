#include "adelaide_tv_voice.hpp"

#include "audio.hpp"

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <sapi.h>
#include <wrl/client.h>

#include <algorithm>
#include <cmath>
#include <deque>
#include <numeric>
#include <ranges>

#pragma comment(lib,"ole32.lib")
#pragma comment(lib,"sapi.lib")

namespace df::tv {
namespace {

using Microsoft::WRL::ComPtr;
constexpr int synthesisRate=22050;
struct Apartment {
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    ~Apartment() {if (SUCCEEDED(hr)) CoUninitialize();}
};

struct Delivery {bool female;int rate,pitch;};

Delivery delivery(const Caption& caption)
{
    switch (caption.speaker) {
    case Speaker::reporter: return {true,1,1};
    case Speaker::engineer: return {false,0,-2};
    case Speaker::max: return {false,1,-3};
    case Speaker::eva: return {true,0,-1};
    case Speaker::producer: return {true,2,-2};
    case Speaker::mixer: return {false,1,2};
    case Speaker::moderator: return {false,0,-1};
    case Speaker::driver: return {false,0,caption.number%5-1};
    }
    return {};
}

ComPtr<ISpVoice> speaker(bool female)
{
    ComPtr<ISpVoice> voice;
    if (FAILED(CoCreateInstance(__uuidof(SpVoice),nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(voice.GetAddressOf()))))
        return {};
    ComPtr<ISpObjectTokenCategory> category;
    ComPtr<IEnumSpObjectTokens> tokens;
    ComPtr<ISpObjectToken> token;
    if (SUCCEEDED(CoCreateInstance(__uuidof(SpObjectTokenCategory),nullptr,CLSCTX_INPROC_SERVER,
                                  IID_PPV_ARGS(category.GetAddressOf()))) &&
        SUCCEEDED(category->SetId(SPCAT_VOICES,FALSE)) &&
        SUCCEEDED(category->EnumTokens(L"Language=409",female?L"Gender=Female":L"Gender=Male",tokens.GetAddressOf())) &&
        tokens->Next(1,token.GetAddressOf(),nullptr)==S_OK)
        voice->SetVoice(token.Get());
    return voice;
}

std::wstring xml(const Caption& caption,Delivery style)
{
    auto prosody=L"<pitch absmiddle=\""+std::to_wstring(style.pitch)+L"\">";
    for (const auto ch:caption.line) {
        if (ch=='&') prosody+=L"&amp;";
        else if (ch=='<') prosody+=L"&lt;";
        else if (ch=='>') prosody+=L"&gt;";
        else prosody+=wchar_t(static_cast<unsigned char>(ch));
    }
    return prosody+L"</pitch>";
}

std::vector<std::int16_t> synthesize(ISpVoice& voice,const std::wstring& line,int rate)
{
    ComPtr<IStream> memory;
    ComPtr<ISpStream> stream;
    if (FAILED(CreateStreamOnHGlobal(nullptr,TRUE,memory.GetAddressOf())) ||
        FAILED(CoCreateInstance(__uuidof(SpStream),nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(stream.GetAddressOf()))))
        return {};
    const WAVEFORMATEX wave{WAVE_FORMAT_PCM,1,synthesisRate,2*synthesisRate,2,16,0};
    if (FAILED(stream->SetBaseStream(memory.Get(),SPDFID_WaveFormatEx,&wave)) ||
        FAILED(voice.SetOutput(stream.Get(),FALSE))) return {};
    voice.SetRate(rate);
    const HRESULT spoken=voice.Speak(line.c_str(),SPF_IS_XML,nullptr);
    if (FAILED(spoken)) return {};
    STATSTG stat{};
    if (FAILED(memory->Stat(&stat,STATFLAG_NONAME)) || stat.cbSize.QuadPart>20*wave.nAvgBytesPerSec ||
        FAILED(memory->Seek({},STREAM_SEEK_SET,nullptr))) return {};
    const auto bytes=static_cast<ULONG>(stat.cbSize.QuadPart);
    std::vector<std::int16_t> pcm(bytes/2);
    ULONG read=0;
    if (FAILED(memory->Read(pcm.data(),ULONG(pcm.size()*sizeof(pcm[0])),&read))) return {};
    pcm.resize(read/sizeof(pcm[0]));
    constexpr int noiseFloor=54;
    const auto first=std::ranges::find_if(pcm,[](int sample){return std::abs(sample)>noiseFloor;});
    if (first==pcm.end()) return {};
    const auto last=std::ranges::find_if(pcm|std::views::reverse,[](int sample){return std::abs(sample)>noiseFloor;});
    const auto initial=std::max(std::ptrdiff_t(0),first-pcm.begin()-synthesisRate/50);
    const auto ending=std::min(std::ptrdiff_t(pcm.size()),last.base()-pcm.begin()+synthesisRate/24);
    return {pcm.begin()+initial,pcm.begin()+ending};
}

Speech record(ISpVoice& voice,const Caption& cue,double slot,Delivery style)
{
    const auto line=xml(cue,style);
    auto raw=synthesize(voice,line,style.rate);
    if (raw.empty()) return {};
    if (double(raw.size())/synthesisRate>slot-.19 && style.rate<5) raw=synthesize(voice,line,style.rate+2);
    if (raw.empty()) return {};
    const double scale=std::max(double(synthesisRate)/audioSampleRate,double(raw.size())/(audioSampleRate*(slot-.15)));
    const auto count=std::size_t(double(raw.size()-1)/scale);
    const auto peak=std::accumulate(raw.begin(),raw.end(),0,[](int p,int s){return std::max(p,std::abs(s));});
    const float gain=.6f/float(std::max(12500,peak));
    constexpr std::size_t lead=audioSampleRate*6/100,tail=audioSampleRate/24;
    constexpr float ramp=float(audioSampleRate)/150;
    Speech speech;
    speech.samples.resize(lead+count+tail);
    float slowly=0;
    for (std::size_t i=0;i<count;++i) {
        const double point=double(i)*scale;
        const auto a=std::size_t(point);
        const float pressure=std::lerp(float(raw[a]),float(raw[a+1]),float(point-double(a)));
        slowly+=(pressure-slowly)*.008f;
        const float edge=std::min(1.f,float(std::min(i,count-i))/ramp);
        speech.samples[lead+i]=(pressure-slowly)*gain*edge;
    }
    return speech;
}

struct Take {
    Caption caption;
    double slot;
    Speech recording;
};

} // namespace

Programme::Voice::Voice():worker_(&Voice::run,this) {}

Programme::Voice::~Voice()
{
    {
        std::lock_guard lock(mutex_);
        stopping_=true;
    }
    wake_.notify_one();
    worker_.join();
}

void Programme::Voice::request(Cue cue)
{
    {
        std::lock_guard lock(mutex_);
        pending_=std::move(cue);
    }
    wake_.notify_one();
}

std::shared_ptr<const Speech> Programme::Voice::ready(std::uint64_t sequence)
{
    std::lock_guard lock(mutex_);
    return published_==sequence?recording_:nullptr;
}

void Programme::Voice::run()
{
    Apartment apartment;
    if (FAILED(apartment.hr)) return;
    const auto man=speaker(false),woman=speaker(true);
    std::deque<Take> takes;
    for (;;) {
        Cue cue;
        {
            std::unique_lock lock(mutex_);
            wake_.wait(lock,[&]{return stopping_ || pending_.has_value();});
            if (stopping_) return;
            cue=std::move(*pending_);
            pending_.reset();
        }
        const auto style=delivery(cue.caption);
        const auto& voice=style.female?(woman?woman:man):(man?man:woman);
        const Take* take=nullptr;
        if (voice) {
            const auto previous=std::ranges::find_if(takes,[&](const Take& entry) {
                return entry.caption.speaker==cue.caption.speaker && entry.caption.number==cue.caption.number &&
                    entry.caption.line==cue.caption.line && entry.slot==cue.slot;
            });
            if (previous!=takes.end()) take=&*previous;
            else {
                if (takes.size()==24) takes.pop_front();
                take=&takes.emplace_back(cue.caption,cue.slot,record(*voice.Get(),cue.caption,cue.slot,style));
            }
        }
        std::shared_ptr<const Speech> audio;
        if (take && !take->recording.samples.empty()) audio=std::make_shared<const Speech>(take->recording);
        {
            std::lock_guard lock(mutex_);
            published_=cue.sequence;
            recording_=std::move(audio);
        }
    }
}

} // namespace df::tv
