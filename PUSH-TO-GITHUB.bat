@echo off
rem One-click: push the Django code to kotcdw/NISDASSMS, replacing the PHP code.
rem Double-click this file. A window will pop up, do the push, and wait for you.

title Pushing NISDAS to GitHub
cd /d "%~dp0"

echo.
echo ================================================
echo   Pushing the Django code to GitHub
echo   This REPLACES the PHP code on the main branch
echo ================================================
echo.

echo [1 of 3] Checking the local commit...
git log --oneline -1
echo.

echo [2 of 3] Pushing (force) to origin/main...
echo (If a browser window appears, sign in to GitHub and come back here.)
echo.
git push --force origin main
if errorlevel 1 (
  echo.
  echo ================================================
  echo   Push FAILED. Common causes:
  echo     * You are not signed in to GitHub in your browser
  echo     * No internet connection
  echo     * The repo was renamed or deleted
  echo   Look at the lines above for the exact message.
  echo ================================================
  echo.
  pause
  exit /b 1
)

echo.
echo [3 of 3] Confirming what is on GitHub now...
git ls-remote --heads origin main
echo.

echo ================================================
echo   DONE. The Django code is now on GitHub.
echo   Open https://github.com/kotcdw/NISDASSMS to see.
echo ================================================
echo.
pause
