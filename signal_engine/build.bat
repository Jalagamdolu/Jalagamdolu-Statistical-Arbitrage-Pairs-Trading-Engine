@echo off
:: ============================================================
:: build.bat  –  Build the signal_engine using available compiler
:: Run from the signal_engine\ directory  (where this file lives)
:: ============================================================
setlocal EnableDelayedExpansion

echo.
echo  NIFTY 50 Signal Engine — Build Script
echo  ======================================

:: ---- Add MSYS2 to PATH if present ---------------------------
if exist "C:\msys64\ucrt64\bin\g++.exe" (
    set "PATH=C:\msys64\ucrt64\bin;C:\msys64\usr\bin;%PATH%"
)

:: ---- Try g++ (MinGW-w64 / MSYS2 UCRT64) --------------------
where g++ >nul 2>&1
if !ERRORLEVEL!==0 (
    echo  Compiler : g++
    g++ -std=c++17 -O2 -Wall -Wextra ^
        -Iinclude ^
        src/main.cpp ^
        -o signal_engine.exe

    if !ERRORLEVEL!==0 (
        echo  [FAIL] g++ build failed.
        exit /b 1
    )
    echo  [OK]   signal_engine.exe built successfully.
    echo.
    echo  Usage ^(run from project root^):
    echo    signal_engine\signal_engine.exe --help
    goto :done
)

:: ---- Try MSVC cl --------------------------------------------
:: Look for cl in common VS locations via vswhere
set "VSWHERE=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
if exist "!VSWHERE!" (
    for /f "tokens=*" %%i in ('
        "!VSWHERE!" -latest -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64
            -find VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe
    ') do set "CL_PATH=%%i"
)

if defined CL_PATH (
    echo  Compiler : MSVC cl
    "!CL_PATH!" /std:c++17 /O2 /W4 /EHsc /utf-8 ^
        /Iinclude ^
        src\main.cpp ^
        /Fe:signal_engine.exe

    if !ERRORLEVEL!==0 (
        echo  [FAIL] MSVC build failed.
        exit /b 1
    )
    echo  [OK]   signal_engine.exe built successfully.
    goto :done
)

:: ---- Try cmake ----------------------------------------------
where cmake >nul 2>&1
if !ERRORLEVEL!==0 (
    echo  Compiler : CMake ^(auto-detect^)
    if not exist build mkdir build
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build --config Release
    if !ERRORLEVEL!==0 (
        echo  [FAIL] CMake build failed.
        exit /b 1
    )
    :: Copy exe to signal_engine directory
    if exist build\Release\signal_engine.exe (
        copy /y build\Release\signal_engine.exe signal_engine.exe >nul
    ) else if exist build\signal_engine.exe (
        copy /y build\signal_engine.exe signal_engine.exe >nul
    )
    echo  [OK]   signal_engine.exe built successfully.
    goto :done
)

:: ---- No compiler found --------------------------------------
echo.
echo  [ERROR] No C++17 compiler found.
echo.
echo  Options:
echo    A^) Install MinGW-w64  (recommended, free^):
echo         winget install mingw            -- or --
echo         https://winlibs.com
echo.
echo    B^) Install Visual Studio Build Tools:
echo         https://visualstudio.microsoft.com/downloads/
echo         ^(select "Desktop development with C++"^)
echo.
echo    C^) Use CMake + Ninja + LLVM/Clang
echo.
exit /b 1

:done
endlocal
