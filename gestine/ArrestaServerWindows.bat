@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\ArrestaServerWindows.bat" %*
exit /b %errorlevel%
