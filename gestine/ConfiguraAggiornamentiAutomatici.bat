@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\ConfiguraAggiornamentiAutomatici.bat" %*
exit /b %errorlevel%
