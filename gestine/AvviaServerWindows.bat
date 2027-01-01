@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\AvviaServerWindows.bat" %*
exit /b %errorlevel%
