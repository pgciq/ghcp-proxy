@echo off
echo Stopping ghc-proxy and translate proxy windows (by title)...
taskkill /FI "WINDOWTITLE eq ghc-proxy*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq responses-translate-proxy*" /T /F >nul 2>&1
echo Done. If processes remain, check Task Manager for ghc-proxy.exe / python.exe.
pause
