@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
wsl.exe --distribution Ubuntu --exec /bin/sh ./Ouvrir-wsl.sh verifier
if errorlevel 1 (
  popd
  pause
  exit /b 1
)
start "Serveur local Solution Plus V2" wsl.exe --distribution Ubuntu --exec /bin/sh ./Ouvrir-wsl.sh serveur
for /l %%i in (1,1,25) do (
  for /f "delims=" %%u in ('wsl.exe --distribution Ubuntu --exec /bin/sh ./Ouvrir-wsl.sh etat') do (
    popd
    start "" "%%u"
    exit /b 0
  )
  timeout.exe /t 1 /nobreak >nul
)
popd
echo Solution Plus V2 ne repond pas. Verifiez la fenetre Serveur local Solution Plus V2.
pause
exit /b 1
