@echo off
setlocal
where.exe wsl.exe >nul 2>nul || (echo WSL2 et Ubuntu sont requis. & pause & exit /b 1)
pushd "%~dp0" || exit /b 1
wsl.exe --exec sh -lc "set -eu; command -v python3 >/dev/null || { echo 'Installez Python 3 dans WSL.'; exit 1; }; archive=Solution-Plus-V2-Linux-Chromebook.tar.gz; test -f \"$archive\"; tmp=$(mktemp -d); trap 'rm -rf -- \"$tmp\"' EXIT; tar -xzf \"$archive\" -C \"$tmp\"; sh \"$tmp/Solution Plus V2/Installer.sh\""
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" (pause & exit /b %result%)
echo Lancez ensuite Ouvrir-Solution-Plus-V2.cmd
pause
