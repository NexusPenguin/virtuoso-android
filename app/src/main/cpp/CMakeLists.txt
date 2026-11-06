cmake_minimum_required(VERSION 3.22.1)
project(virtuoso_usb LANGUAGES CXX)
add_library(virtuoso_usb SHARED native_pcm.cpp usb_iso_engine.cpp pcm24_packer.cpp flac_native.cpp)
target_compile_features(virtuoso_usb PRIVATE cxx_std_17)
