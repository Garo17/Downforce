#include "adelaide_photo_internal.hpp"

#include <atomic>
#include <system_error>
#include <wincodec.h>
#include <wrl/client.h>

namespace df::adelaide::photo_detail {
namespace {
using Microsoft::WRL::ComPtr;
using namespace gl;
constexpr GLenum colourAttachment=0x8ce0,renderbuffer=0x8d41;
constexpr GLenum readFramebuffer=0x8ca8,drawFramebuffer=0x8ca9;
constexpr GLenum readFramebufferBinding=0x8caa,drawFramebufferBinding=0x8ca6;
constexpr GLenum maxSamples=0x8d57,bgr=0x80e0;

struct Framebuffers {
    GLint read=0,draw=0;
    Framebuffers() {
        glGetIntegerv(readFramebufferBinding,&read);
        glGetIntegerv(drawFramebufferBinding,&draw);
    }
    ~Framebuffers() {
        BindFramebuffer(readFramebuffer,GLuint(read));
        BindFramebuffer(drawFramebuffer,GLuint(draw));
    }
};

void require(HRESULT result)
{
    if (FAILED(result)) throw std::runtime_error("Could not encode the press photograph.");
}

struct Apartment {
    HRESULT result=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    Apartment() {if (result!=RPC_E_CHANGED_MODE) require(result);}
    ~Apartment() {if (SUCCEEDED(result)) CoUninitialize();}
};

std::vector<BYTE> pixels(GLuint texture)
{
    std::vector<BYTE> data(std::size_t(photoWidth)*photoHeight*3);
    GLint binding=0,packing=0;
    glGetIntegerv(GL_TEXTURE_BINDING_2D,&binding);
    glGetIntegerv(GL_PACK_ALIGNMENT,&packing);
    glBindTexture(GL_TEXTURE_2D,texture);
    glPixelStorei(GL_PACK_ALIGNMENT,1);
    glGetTexImage(GL_TEXTURE_2D,0,bgr,GL_UNSIGNED_BYTE,data.data());
    glPixelStorei(GL_PACK_ALIGNMENT,packing);
    glBindTexture(GL_TEXTURE_2D,GLuint(binding));
    gl::check("Reading press photograph");
    const auto row=std::ptrdiff_t(photoWidth)*3;
    for (int y=0;y<photoHeight/2;++y) {
        const auto first=data.begin()+y*row;
        std::swap_ranges(first,first+row,data.begin()+(photoHeight-y-1)*row);
    }
    return data;
}

std::string png(std::vector<BYTE> image)
{
    Apartment apartment;
    ComPtr<IWICImagingFactory> factory;
    require(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(factory.GetAddressOf())));
    ComPtr<IStream> stream;
    require(CreateStreamOnHGlobal(nullptr,TRUE,&stream));
    ComPtr<IWICBitmapEncoder> encoder;
    require(factory->CreateEncoder(GUID_ContainerFormatPng,nullptr,&encoder));
    require(encoder->Initialize(stream.Get(),WICBitmapEncoderNoCache));
    ComPtr<IWICBitmapFrameEncode> frame;
    require(encoder->CreateNewFrame(&frame,nullptr));
    require(frame->Initialize(nullptr));
    require(frame->SetSize(photoWidth,photoHeight));
    auto format=GUID_WICPixelFormat24bppBGR;
    require(frame->SetPixelFormat(&format));
    if (format!=GUID_WICPixelFormat24bppBGR) throw std::runtime_error("Could not preserve photograph colours.");
    require(frame->WritePixels(photoHeight,photoWidth*3,UINT(image.size()),image.data()));
    require(frame->Commit());
    require(encoder->Commit());
    STATSTG stat{};
    require(stream->Stat(&stat,STATFLAG_NONAME));
    require(stream->Seek({},STREAM_SEEK_SET,nullptr));
    std::string data(std::size_t(stat.cbSize.QuadPart),'\0');
    ULONG count=0;
    require(stream->Read(data.data(),ULONG(data.size()),&count));
    if (count!=data.size()) throw std::runtime_error("The encoded press photograph is incomplete.");
    return data;
}

[[noreturn]] void fileError(DWORD code,const char* action)
{
    throw std::system_error(int(code),std::system_category(),action);
}

bool existsError(DWORD code) {return code==ERROR_ALREADY_EXISTS || code==ERROR_FILE_EXISTS;}

struct StagingFile {
    std::filesystem::path path;
    HANDLE file=INVALID_HANDLE_VALUE;
    explicit StagingFile(const std::filesystem::path& folder) {
        static std::atomic<unsigned> sequence=0;
        do {
            path=folder/(L".press-"+std::to_wstring(GetCurrentProcessId())+L"-"+std::to_wstring(sequence++)+L".tmp");
            file=CreateFileW(path.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
            if (file==INVALID_HANDLE_VALUE) {
                const auto error=GetLastError();
                if (!existsError(error)) fileError(error,"Opening press photograph staging file");
            }
        } while (file==INVALID_HANDLE_VALUE);
    }
    StagingFile(const StagingFile&)=delete;
    ~StagingFile() {
        if (file!=INVALID_HANDLE_VALUE) CloseHandle(file);
        if (!path.empty()) DeleteFileW(path.c_str());
    }
    void write(std::string_view bytes) {
        DWORD size=DWORD(bytes.size()),written=0;
        if (!WriteFile(file,bytes.data(),size,&written,nullptr)) fileError(GetLastError(),"Writing press photograph");
        if (written!=size) throw std::runtime_error("Could not write the complete press photograph.");
        if (!FlushFileBuffers(file)) fileError(GetLastError(),"Flushing press photograph");
        CloseHandle(file);file=INVALID_HANDLE_VALUE;
    }
    bool publish(const std::filesystem::path& target) {
        if (MoveFileExW(path.c_str(),target.c_str(),MOVEFILE_WRITE_THROUGH)) {path.clear();return true;}
        const auto error=GetLastError();
        if (existsError(error)) return false;
        fileError(error,"Saving press photograph");
    }
};
}

Film::~Film()
{
    if (drawTarget) glDeleteTextures(GLsizei(textures.size()),textures.data());
    if (drawTarget) DeleteFramebuffers(1,&drawTarget);
    if (resolveTarget) DeleteFramebuffers(1,&resolveTarget);
    if (colour) DeleteRenderbuffers(1,&colour);
    if (depth) DeleteRenderbuffers(1,&depth);
}

void Film::prepare()
{
    if (drawTarget) return;
    GLint max=0;
    glGetIntegerv(maxSamples,&max);
    const auto samples=std::min(max,4);
    GenFramebuffers(1,&drawTarget);
    GenFramebuffers(1,&resolveTarget);
    BindFramebuffer(framebuffer,drawTarget);
    GenRenderbuffers(1,&colour);
    BindRenderbuffer(renderbuffer,colour);
    RenderbufferStorageMultisample(renderbuffer,samples,GL_RGB8,photoWidth,photoHeight);
    FramebufferRenderbuffer(framebuffer,colourAttachment,renderbuffer,colour);
    GenRenderbuffers(1,&depth);
    BindRenderbuffer(renderbuffer,depth);
    RenderbufferStorageMultisample(renderbuffer,samples,depth24,photoWidth,photoHeight);
    FramebufferRenderbuffer(framebuffer,depthAttachment,renderbuffer,depth);
    if (CheckFramebufferStatus(framebuffer)!=complete) throw std::runtime_error("Could not create the press film target.");
}

void Film::expose(const Exposure& exposure,const std::function<void(const Camera&,std::size_t,unsigned)>& render)
{
    Framebuffers previous;
    prepare();
    auto& image=textures[slot];
    if (!image) {
        glGenTextures(1,&image);
        ActiveTexture(texture0);glBindTexture(GL_TEXTURE_2D,image);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGB8,photoWidth,photoHeight,0,GL_RGB,GL_UNSIGNED_BYTE,nullptr);
        graphics::setFilter(GL_TEXTURE_2D,false,false,false);
    }
    render(exposure.camera,exposure.focus,drawTarget);
    glDisable(GL_SCISSOR_TEST);
    BindFramebuffer(drawFramebuffer,resolveTarget);
    FramebufferTexture2D(drawFramebuffer,colourAttachment,GL_TEXTURE_2D,image,0);
    if (CheckFramebufferStatus(drawFramebuffer)!=complete) throw std::runtime_error("Could not resolve the press photograph.");
    BindFramebuffer(readFramebuffer,drawTarget);
    BlitFramebuffer(0,0,photoWidth,photoHeight,0,0,photoWidth,photoHeight,GL_COLOR_BUFFER_BIT,GL_NEAREST);
    FramebufferTexture2D(drawFramebuffer,colourAttachment,GL_TEXTURE_2D,0,0);
    gl::check("Exposing press photograph");
    frames.push_back({exposure.caption,image});
    if (frames.size()>photoLimit) frames.pop_front();
    slot=(slot+1)%textures.size();
}

std::filesystem::path Film::save(const Photograph& frame,const std::filesystem::path& folder) const
{
    const auto data=png(pixels(frame.texture));
    std::filesystem::create_directories(folder);
    StagingFile temporary(folder);
    temporary.write(data);
    const auto stem=photoStem(frame.caption);
    for (unsigned copy=1;;++copy) {
        const auto filename=stem+(copy>1?"-"+std::to_string(copy):"")+".png";
        auto target=folder/filename;
        if (temporary.publish(target)) return target;
    }
}
} // namespace df::adelaide::photo_detail
