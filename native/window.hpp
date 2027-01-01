#pragma once
#include "gl.hpp"
#include "board.hpp"
namespace df::desktop {
constexpr int width=1280, height=768;
constexpr wchar_t className[]=L"DownforceGL";
constexpr wchar_t title[]=L"DOWNFORCE   /   Grand Prix One";

inline LRESULT CALLBACK events(HWND hwnd, UINT message, WPARAM key, LPARAM value)
{
    if (message==WM_CLOSE) { PostQuitMessage(0); return 0; }
    if (message==WM_ERASEBKGND) return 1;
    if (message==WM_GETMINMAXINFO) {
        reinterpret_cast<MINMAXINFO*>(value)->ptMinTrackSize={720,480};
        return 0;
    }
    return DefWindowProcW(hwnd,message,key,value);
}

enum class DisplayMode {openGL,software,automatic};

class Window {
    struct Surface {
        HWND handle=nullptr;
        HDC dc=nullptr;
        HGLRC context=nullptr;
        void close()
        {
            if (context) {
                if (wglGetCurrentContext()==context) wglMakeCurrent(nullptr,nullptr);
                wglDeleteContext(context);
            }
            if (dc) ReleaseDC(handle,dc);
            if (handle) DestroyWindow(handle);
            context=nullptr;dc=nullptr;handle=nullptr;
        }
        ~Surface() {close();}
    };
    HINSTANCE instance_;
    Surface graphics_,software_;
    RECT restore{};
    bool fullscreen=false;
    static void open(Surface& surface,HINSTANCE instance)
    {
        RECT r{0,0,width,height};
        AdjustWindowRect(&r,WS_OVERLAPPEDWINDOW,FALSE);
        surface.handle=CreateWindowExW(0,className,title,WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,
                                       CW_USEDEFAULT,r.right-r.left,r.bottom-r.top,nullptr,nullptr,instance,nullptr);
        if (!surface.handle) throw std::runtime_error("Could not create a Windows game window.");
        surface.dc=GetDC(surface.handle);
        if (!surface.dc) throw std::runtime_error("Could not get the Windows game surface.");
    }
    void openGraphics(bool benchmark)
    {
        // WGL needs a current context to choose a multisample pixel format.
        // Use a temporary window because a window's pixel format is immutable.
        Surface bootstrap;
        open(bootstrap,instance_);
        const auto old=bootstrap.dc;
        PIXELFORMATDESCRIPTOR p{};
        p.nSize=sizeof(p); p.nVersion=1;
        p.dwFlags=PFD_DRAW_TO_WINDOW|PFD_SUPPORT_OPENGL|PFD_DOUBLEBUFFER;
        p.iPixelType=PFD_TYPE_RGBA; p.cColorBits=32; p.cDepthBits=24;
        int format=ChoosePixelFormat(old,&p);
        if (!format || !SetPixelFormat(old,format,&p))
            throw gl::Error("No compatible OpenGL pixel format.");
        bootstrap.context=wglCreateContext(old);
        if (!bootstrap.context || !wglMakeCurrent(old,bootstrap.context)) throw gl::Error("Could not initialise WGL.");
        using Create=HGLRC(WINAPI*)(HDC,HGLRC,const int*);
        using Choose=BOOL(WINAPI*)(HDC,const int*,const FLOAT*,UINT,int*,UINT*);
        auto create=gl::address<Create>("wglCreateContextAttribsARB");
        auto choose=gl::address<Choose>("wglChoosePixelFormatARB");
        open(graphics_,instance_);
        const auto dc=graphics_.dc;
        // DRAW_TO_WINDOW, SUPPORT_OPENGL, DOUBLE_BUFFER, RGBA, colour,
        // depth, one sample buffer and four samples per pixel.
        const int attrs[]={0x2001,1,0x2010,1,0x2011,1,0x2013,0x202B,0x2014,24,
                           0x2022,24,0x2041,1,0x2042,4,0};
        UINT matches=0;
        int ms=0;
        if (choose(dc,attrs,nullptr,1,&ms,&matches) && matches) format=ms;
        DescribePixelFormat(dc,format,sizeof(p),&p);
        if (!SetPixelFormat(dc,format,&p)) throw gl::Error("Cannot set game pixel format.");
        const int core[]={0x2091,3,0x2092,3,0x9126,1,0};
        graphics_.context=create(dc,nullptr,core);
        if (!graphics_.context || !wglMakeCurrent(dc,graphics_.context))
            throw gl::Error("Could not open an OpenGL 3.3 core context.");
        gl::load();
        if (auto swap=wglGetProcAddress("wglSwapIntervalEXT"))
            reinterpret_cast<BOOL(WINAPI*)(int)>(swap)(benchmark ? 0:1);
        if (auto current=wglGetProcAddress("wglGetSwapIntervalEXT"))
            swapInterval=reinterpret_cast<int(WINAPI*)()>(current)();
        handle=graphics_.handle;
        this->dc=dc;
    }
public:
    HWND handle=nullptr;
    HDC dc=nullptr;
    int swapInterval=-1;
    std::string fallbackReason;
    Window(HINSTANCE instance,bool benchmark,DisplayMode mode=DisplayMode::openGL):instance_(instance)
    {
        WNDCLASSW wc{};
        wc.hInstance=instance; wc.style=CS_OWNDC; wc.lpfnWndProc=events;
        wc.hCursor=LoadCursorW(nullptr,IDC_ARROW); wc.lpszClassName=className;
        wc.hIcon=LoadIconW(instance,MAKEINTRESOURCEW(1));
        if (!RegisterClassW(&wc) && GetLastError()!=ERROR_CLASS_ALREADY_EXISTS)
            throw std::runtime_error("Cannot register window class.");

        if (mode==DisplayMode::software) useSoftware();
        else {
            try {openGraphics(benchmark);}
            catch (const gl::Error& e) {
                if (mode==DisplayMode::openGL) throw;
                graphics_.close();
                useSoftware(e.what());
            }
        }
    }
    bool software() const {return software_.handle!=nullptr;}
    void useSoftware(std::string reason={})
    {
        if (software()) return;
        const auto previous=handle;
        open(software_,instance_);
        handle=software_.handle;dc=software_.dc;
        swapInterval=-1;fallbackReason=std::move(reason);
        if (!previous) return;
        wchar_t caption[160]{};
        GetWindowTextW(previous,caption,int(std::size(caption)));
        SetWindowTextW(handle,caption);
        RECT r{};
        GetWindowRect(previous,&r);
        if (fullscreen) SetWindowLongPtrW(handle,GWL_STYLE,WS_POPUP);
        SetWindowPos(handle,HWND_TOP,r.left,r.top,r.right-r.left,r.bottom-r.top,
                     SWP_FRAMECHANGED|SWP_NOACTIVATE);
        if (IsWindowVisible(previous)) {
            ShowWindow(handle,SW_SHOW);
            ShowWindow(previous,SW_HIDE);
            SetForegroundWindow(handle);
        }
    }
    void flip()
    {
        if (!SwapBuffers(dc)) throw gl::Error("Cannot present the OpenGL frame.");
    }
    void present(const ui::Board& board)
    {
        if (!software()) {flip();return;}
        RECT bounds{};
        GetClientRect(handle,&bounds);
        if (bounds.right<1 || bounds.bottom<1) return;
        const auto pixels=board.pixels();
        if (pixels.empty()) throw std::runtime_error("No software frame to present.");
        const auto view=ui::Board::viewport(bounds.right,bounds.bottom);
        BITMAPINFO image{};
        auto& info=image.bmiHeader;
        info.biSize=sizeof(info);
        info.biWidth=ui::Board::canvasWidth;info.biHeight=-ui::Board::canvasHeight;
        info.biPlanes=1;info.biBitCount=32;info.biCompression=BI_RGB;
        PatBlt(dc,0,0,bounds.right,int(view.y),BLACKNESS);
        PatBlt(dc,0,int(view.bottom()),bounds.right,bounds.bottom-int(view.bottom()),BLACKNESS);
        PatBlt(dc,0,int(view.y),int(view.x),int(view.h),BLACKNESS);
        PatBlt(dc,int(view.right()),int(view.y),bounds.right-int(view.right()),int(view.h),BLACKNESS);
        SetStretchBltMode(dc,COLORONCOLOR);
        if (StretchDIBits(dc,int(view.x),int(view.y),int(view.w),int(view.h),0,0,
                          ui::Board::canvasWidth,ui::Board::canvasHeight,pixels.data(),&image,
                          DIB_RGB_COLORS,SRCCOPY)==int(GDI_ERROR))
            throw std::runtime_error("Cannot present the software frame.");
    }
    bool isFullscreen() const {return fullscreen;}
    void toggle()
    {
        fullscreen=!fullscreen;
        RECT r=restore;
        if (fullscreen) {
            GetWindowRect(handle,&restore);
            MONITORINFO info{};
            info.cbSize=sizeof(info);
            GetMonitorInfoW(MonitorFromWindow(handle,MONITOR_DEFAULTTONEAREST),&info);
            r=info.rcMonitor;
        }
        SetWindowLongPtrW(handle,GWL_STYLE,fullscreen ? WS_POPUP|WS_VISIBLE : WS_OVERLAPPEDWINDOW|WS_VISIBLE);
        SetWindowPos(handle,HWND_TOP,r.left,r.top,r.right-r.left,r.bottom-r.top,SWP_FRAMECHANGED);
    }
};

} // namespace df::desktop
