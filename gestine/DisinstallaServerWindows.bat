@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\DisinstallaServerWindows.bat" %*
exit /b %errorlevel%
