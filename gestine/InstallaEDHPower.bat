@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\InstallaEDHPower.bat" %*
exit /b %errorlevel%
