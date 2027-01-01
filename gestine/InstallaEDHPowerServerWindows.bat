@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\InstallaEDHPowerServerWindows.bat" %*
exit /b %errorlevel%
