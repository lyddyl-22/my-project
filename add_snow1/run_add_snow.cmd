@echo off
setlocal

rem Prerequisite: Conda base has numpy, opencv-python, and tifffile installed.
set "PACKAGE_DIR=%~dp0"
set "INPUT_ROOT=C:\Users\HP\Desktop\test"
set "OUTPUT_ROOT=C:\Users\HP\Desktop\test\snow_dng_color_new"
set "SRRS_ROOT=E:\BaiduNetdiskDownload\SRRS\SRRS-2021"
set "ISP_ROOT=C:\Users\HP\Desktop\opencv_source_match_tool_v1.0\opencv_source_match_tool_v1.0"

conda run -n base --no-capture-output python "%PACKAGE_DIR%add_snow_to_dng.py" ^
  --input-root "%INPUT_ROOT%" ^
  --output-root "%OUTPUT_ROOT%" ^
  --snow-root "%SRRS_ROOT%" ^
  --reference-root "%INPUT_ROOT%" ^
  --isp-root "%ISP_ROOT%" ^
  --snow-level 0.92 ^
  --target-coverage 0.05 ^
  --coverage-threshold 0.10 ^
  --min-alpha-scale 0.75 ^
  --max-alpha-scale 1.30 ^
  --max-flake-width 15 ^
  --max-flake-height 15 ^
  --candidate-trials 8 ^
  --accepted-candidates 1 ^
  --seed 20260807
