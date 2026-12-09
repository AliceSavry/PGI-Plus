param([string] $Wix, [string] $Exe, [string] $Output)
$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$work=New-Item -ItemType Directory -Force $Output
$work=$work.FullName
$msi=Join-Path $work 'GedonPlus-Windows-x64.msi'
$installer=Join-Path $work 'GedonPlus-Windows-Setup.exe'
$icon=Join-Path $root 'gedon-plus/native/assets/gedonplus.ico'
$wxs=Join-Path $work 'setup.wxs'
$french=Join-Path $work 'setup-fr.wxl'
[IO.File]::WriteAllText($wxs,[IO.File]::ReadAllText((Join-Path $root 'packaging/compta-plus-setup.wxs')).Replace('Gestion Plus','GED&amp;ON Plus').Replace('2C1AC42B-1C57-45AF-B4CB-EB7A801FD887','6EDDCDE3-A3D1-41C9-BCE0-080FB7C5F63F'))
[IO.File]::WriteAllText($french,[IO.File]::ReadAllText((Join-Path $root 'packaging/compta-plus-setup-fr.wxl')).Replace('Gestion Plus','GED&amp;ON Plus'))
& "$Wix/candle.exe" -nologo -arch x64 "-dGedonExe=$Exe" "-dIconFile=$icon" -out "$work/app.wixobj" (Join-Path $PSScriptRoot 'installer_windows.wxs')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/light.exe" -nologo -out $msi "$work/app.wixobj"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/candle.exe" -nologo -ext WixBalExtension "-dWindowsMsi=$msi" "-dSetupIcon=$icon" "-dSetupFrench=$french" "-dProductVersion=1.10.0.0" -out "$work/setup.wixobj" $wxs
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/light.exe" -nologo -ext WixBalExtension -out $installer "$work/setup.wixobj"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/dark.exe" -nologo -x "$work/verification" $installer
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
if((Get-FileHash $msi).Hash -ne (Get-FileHash "$work/verification/AttachedContainer/GedonPlus-Windows-x64.msi").Hash){throw 'Le MSI inclus diffère du fichier attendu'}
