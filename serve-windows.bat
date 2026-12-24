@echo off
REM INNOV8 BILLING local server for Windows 11.
REM Serves this folder on http://localhost:8000 (required - file:// will not work).
REM Tries Python first, then Node.js. Close this window to stop the server.
cd /d "%~dp0"
echo Starting INNOV8 BILLING on http://localhost:8000 ...
where python >nul 2>nul && (
  start "" http://localhost:8000
  python -m http.server 8000
  goto :done
)
where node >nul 2>nul && (
  echo Python not found, falling back to Node...
  start "" http://localhost:8000
  npx --yes serve . -l 8000
  goto :done
)
echo.
echo Neither Python nor Node.js was found.
echo Install Python free from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo then run this file again. Alternatively, host the folder on GitHub Pages (see INSTALL.md).
pause
:done
