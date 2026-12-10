@echo off
setlocal
start "Serveur local Solution Plus V2" wsl.exe --exec sh -lc "SOLUTION_PLUS_NO_OPEN=1 exec \"$HOME/.local/bin/solution-plus-v2\""
for /l %%i in (1,1,25) do (
  for /f "delims=" %%u in ('wsl.exe --exec sh -lc "python3 -c 'import json,os,urllib.request; p=os.path.join(os.environ.get(\"XDG_DATA_HOME\",os.path.expanduser(\"~/.local/share\")),\"solution-plus-v2/.instance.json\"); port=int(json.load(open(p))[\"port\"]); url=\"http://127.0.0.1:\"+str(port)+\"/\"; r=urllib.request.urlopen(url+\"api/dossiers\",timeout=1); assert isinstance(json.load(r),list); print(url)' 2>/dev/null"') do (start "" "%%u" & exit /b 0)
  timeout.exe /t 1 /nobreak >nul
)
echo Solution Plus V2 ne repond pas. Verifiez la fenetre serveur WSL.
pause
exit /b 1
