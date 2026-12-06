@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo  Starting ghc-proxy (port 8314, native Responses API)
echo  Starting translate proxy (port 8315, Chat Completions shim)
echo  WorkBuddy should point its model "url" at:
echo    http://127.0.0.1:8315/v1
echo  with api type: openai-chat-completions
echo ============================================================

start "ghc-proxy" /min cmd /c "ghc-proxy.exe --port 8314"

timeout /t 2 /nobreak >nul

start "responses-translate-proxy" /min cmd /c "python responses_translate_proxy.py"

echo.
echo Both processes started in background windows:
echo   - ghc-proxy            (window title: ghc-proxy)
echo   - responses-translate-proxy  (window title: responses-translate-proxy)
echo Close those windows (or use stop-ghc-proxy-with-translate.bat) to stop them.
echo.
pause
