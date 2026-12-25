@echo off
set "exe=%~dp0dist\MDReaderPro.exe"
if not exist "%exe%" (
    echo 找不到 %exe%
    pause
    exit /b 1
)
"%exe%" --unregister
