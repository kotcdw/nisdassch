@echo off
rem Reusable VPS deploy launcher
rem Double-click to open the deploy.ps1 menu for THIS project folder.
pushd "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0deploy.ps1"
popd
