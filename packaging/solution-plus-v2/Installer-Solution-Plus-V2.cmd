@echo off
setlocal DisableDelayedExpansion
where.exe wsl.exe >nul 2>nul || (
  echo Cette edition necessite WSL2 et la distribution officielle Ubuntu.
  echo Pour un poste de cours, demandez a votre enseignant ou administrateur.
  pause
  exit /b 1
)
pushd "%~dp0" || exit /b 1
wsl.exe --distribution Ubuntu --exec /bin/sh ./Installer-wsl.sh @PAYLOAD_SHA256@
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" (
  echo L'installation n'a pas abouti. Verifiez les messages ci-dessus.
  echo Si Ubuntu n'est pas configure, demandez de l'aide sans desactiver vos protections.
  pause
  exit /b %result%
)
echo Lancez ensuite Ouvrir-Solution-Plus-V2.cmd.
pause
