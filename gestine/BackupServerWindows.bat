@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\BackupServerWindows.bat" %*
exit /b %errorlevel%
