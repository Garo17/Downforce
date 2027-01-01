@echo off
setlocal DisableDelayedExpansion
if not "%~2"=="" goto usage
if not "%~1"=="" if /i not "%~1"=="--publish" goto usage
for %%I in ("%~dp0..") do set "ROOT=%%~fI"

rem Clang and LLD use the Visual C++ headers, libraries and Windows SDK.
if /i "%VSCMD_ARG_TGT_ARCH%"=="x64" goto ready
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if not exist "%VSWHERE%" goto missing
set "TOOLS="
for /f "usebackq tokens=*" %%I in (`"%VSWHERE%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath`) do set "TOOLS=%%I"
if not defined TOOLS goto missing
call "%TOOLS%\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1

:ready
for %%I in (clang-cl.exe) do set "CLANG=%%~$PATH:I"
if not defined CLANG if exist "%VCINSTALLDIR%Tools\Llvm\x64\bin\clang-cl.exe" set "CLANG=%VCINSTALLDIR%Tools\Llvm\x64\bin\clang-cl.exe"
if not defined CLANG if exist "%ProgramFiles%\LLVM\bin\clang-cl.exe" set "CLANG=%ProgramFiles%\LLVM\bin\clang-cl.exe"
if not defined CLANG for %%I in (clang.exe) do set "CLANG=%%~$PATH:I"
if not defined CLANG if exist "%SystemDrive%\msys64\clang64\bin\clang.exe" set "CLANG=%SystemDrive%\msys64\clang64\bin\clang.exe"
if not defined CLANG (
    echo Install LLVM Clang or put clang-cl.exe or clang.exe on PATH. 1>&2
    exit /b 1
)
for %%I in ("%CLANG%") do set "LLD=%%~dpIlld-link.exe"
if not exist "%LLD%" (
    echo Install lld-link.exe alongside "%CLANG%" for link-time optimisation. 1>&2
    exit /b 1
)
echo Compiling with "%CLANG%" and linking with "%LLD%"
set "BOOTSTRAP=%ROOT%\build\.native-tool-%RANDOM%-%RANDOM%"
mkdir "%BOOTSTRAP%" || exit /b 1
pushd "%BOOTSTRAP%" || exit /b 1
set "RESULT=1"
"%CLANG%" --driver-mode=cl --target=x86_64-pc-windows-msvc /nologo /std:c++20 /EHsc /utf-8 /clang:-O3 -flto /MT /W4 /DUNICODE /D_UNICODE /c "%ROOT%\native\release.cpp" || goto cleanup
"%LLD%" /nologo /opt:lldlto=3 /out:native-release.exe release.obj ole32.lib uuid.lib || goto cleanup
if "%~1"=="" (
    native-release.exe "%ROOT%" "%CLANG%"
) else (
    native-release.exe "%ROOT%" "%CLANG%" --publish
)
set "RESULT=%errorlevel%"

:cleanup
popd
if exist "%BOOTSTRAP%\native-release.exe" del /q "%BOOTSTRAP%\native-release.exe"
if exist "%BOOTSTRAP%\release.obj" del /q "%BOOTSTRAP%\release.obj"
rmdir "%BOOTSTRAP%"
exit /b %RESULT%

:missing
echo Install the Visual Studio C++ x64 build tools and Windows SDK. 1>&2
exit /b 1

:usage
echo Usage: %~nx0 [--publish] 1>&2
exit /b 2
