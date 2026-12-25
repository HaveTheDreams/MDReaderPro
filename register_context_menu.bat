@echo off
set "exe=%~dp0dist\MDReaderPro.exe"
if not exist "%exe%" (
    echo 找不到 %exe% ，请先运行 python build_exe.py
    pause
    exit /b 1
)
"%exe%" --register
