@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\InstallaServerWindows.bat" %*
exit /b %errorlevel%
