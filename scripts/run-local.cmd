@echo off
rem Запуск всего стека (API + worker + веб) одной командой.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-local.ps1" %*
exit /b %ERRORLEVEL%
