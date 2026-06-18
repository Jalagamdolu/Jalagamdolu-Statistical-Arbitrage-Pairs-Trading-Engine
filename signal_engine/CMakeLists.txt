cmake_minimum_required(VERSION 3.16)
project(SignalEngine LANGUAGES CXX)

# -------------------------------------------------------
# C++17 required — no compiler extensions
# -------------------------------------------------------
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# -------------------------------------------------------
# Default to Release
# -------------------------------------------------------
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "" FORCE)
endif()

# -------------------------------------------------------
# Compiler flags
# -------------------------------------------------------
if(MSVC)
    add_compile_options(/W4 /O2 /EHsc /utf-8)
else()
    add_compile_options(-Wall -Wextra -Wpedantic -O2)
endif()

# -------------------------------------------------------
# Executable
# -------------------------------------------------------
add_executable(signal_engine src/main.cpp)
target_include_directories(signal_engine PRIVATE include)

# Link libstdc++fs for GCC < 9 (older MinGW builds)
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    if(CMAKE_CXX_COMPILER_VERSION VERSION_LESS "9.0")
        target_link_libraries(signal_engine stdc++fs)
    endif()
endif()

# -------------------------------------------------------
# Install  (optional)
# -------------------------------------------------------
install(TARGETS signal_engine DESTINATION bin)
