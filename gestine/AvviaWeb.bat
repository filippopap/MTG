@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\AvviaWeb.bat" %*
exit /b %errorlevel%
