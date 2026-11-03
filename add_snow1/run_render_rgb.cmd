@echo off
setlocal

rem Prerequisite: Conda base has the ISP dependencies installed.
set "PACKAGE_DIR=%~dp0"
set "INPUT_ROOT=C:\Users\HP\Desktop\test\snow_dng_color_new"
set "OUTPUT_ROOT=C:\Users\HP\Desktop\test\snow_rgb_opencv_source_match_color_new"
set "ISP_ROOT=C:\Users\HP\Desktop\opencv_source_match_tool_v1.0\opencv_source_match_tool_v1.0"

conda run -n base --no-capture-output python "%PACKAGE_DIR%render_snow_dng_to_rgb.py" ^
  --input-root "%INPUT_ROOT%" ^
  --output-root "%OUTPUT_ROOT%" ^
  --isp-root "%ISP_ROOT%" ^
  --exposure-ev 0 ^
  --tone-map none ^
  --require-dng-color
