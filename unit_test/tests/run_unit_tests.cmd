@echo off
chcp 65001 >nul
rem One-click unit tests (backend + frontend) and refresh coverage reports.
rem Usage: double-click this file, or run unit_test\tests\run_unit_tests.cmd
rem Add -nopause to skip the final "press any key" prompt when running from a terminal.
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_unit_tests.ps1"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo.
    echo Unit tests FAILED, exit code %RESULT%
) else (
    echo.
    echo Unit tests PASSED
)
if /i not "%~1"=="-nopause" (
    echo.
    echo Press any key to close this window...
    pause >nul
)
endlocal & exit /b %RESULT%
