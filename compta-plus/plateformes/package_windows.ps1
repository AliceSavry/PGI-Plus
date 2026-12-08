param([string] $Wix, [string] $Exe, [string] $Output)
$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$work=New-Item -ItemType Directory -Force $Output
$work=$work.FullName
$msi=Join-Path $work 'ComptaPlus-Windows-x64.msi'
$installer=Join-Path $work 'ComptaPlus-Windows-Setup.exe'
$icon=Join-Path $root 'compta-plus/native/assets/comptaplus.ico'
$wxs=Join-Path $work 'setup.wxs'
$french=Join-Path $work 'setup-fr.wxl'
[IO.File]::WriteAllText($wxs,[IO.File]::ReadAllText((Join-Path $root 'packaging/compta-plus-setup.wxs')).Replace('Gestion Plus','Compta Plus').Replace('2C1AC42B-1C57-45AF-B4CB-EB7A801FD887','434C9041-3CE1-4F67-8F18-A43378870AC7'))
[IO.File]::WriteAllText($french,[IO.File]::ReadAllText((Join-Path $root 'packaging/compta-plus-setup-fr.wxl')).Replace('Gestion Plus','Compta Plus').Replace('Compta Plus','Compta Plus'))
& "$Wix/candle.exe" -nologo -arch x64 "-dComptaExe=$Exe" "-dIconFile=$icon" -out "$work/app.wixobj" (Join-Path $PSScriptRoot 'installer_windows.wxs')
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/light.exe" -nologo -out $msi "$work/app.wixobj"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/candle.exe" -nologo -ext WixBalExtension "-dWindowsMsi=$msi" "-dSetupIcon=$icon" "-dSetupFrench=$french" "-dProductVersion=1.0.0.0" -out "$work/setup.wixobj" $wxs
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/light.exe" -nologo -ext WixBalExtension -out $installer "$work/setup.wixobj"
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
& "$Wix/dark.exe" -nologo -x "$work/verification" $installer
if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
if((Get-FileHash $msi).Hash -ne (Get-FileHash "$work/verification/AttachedContainer/ComptaPlus-Windows-x64.msi").Hash){throw 'Le MSI inclus diffère du fichier attendu'}
