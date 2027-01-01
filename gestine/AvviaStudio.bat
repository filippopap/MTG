@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\AvviaStudio.bat" %*
exit /b %errorlevel%
