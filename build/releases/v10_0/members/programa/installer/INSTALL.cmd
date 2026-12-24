@echo off
setlocal

set "PROG="
for /d %%D in ("%~dp0*") do if exist "%%~fD\radai_watcher.py" set "PROG=%%~nxD"
if defined PROG goto :pacote_ok

echo.
echo   The program folder is not next to this file.
echo   This happens when the file is opened from INSIDE the .zip.
echo.
echo   Looking for the package...
echo   If it is not found, a window will open so that you can choose
echo   the .zip.
echo.
set "RESP=%TEMP%\radai_inst_zip.txt"
if exist "%RESP%" del /q "%RESP%"
set "RADAI_SAIDA=%RESP%"
powershell -NoProfile -ExecutionPolicy Bypass -STA -Command "$ErrorActionPreference='SilentlyContinue';$n='RADIOTERAPIA_AI_LOCAL_SUITE_BUNDLE_v*.zip','RADIOTERAPIA_AI_LOCAL_SUITE_*.zip','AUTO_CONTORNO*.zip';$r=$null;try{$sh=New-Object -ComObject Shell.Application;foreach($w in $sh.Windows()){try{$p=$w.Document.Folder.Self.Path;if($p -and $p.ToLower().EndsWith('.zip') -and (Test-Path -LiteralPath $p)){$r=$p;break}}catch{}}}catch{};if(-not $r){$alvos=@();foreach($s in 'Downloads','Desktop','Documents'){$alvos+=(Join-Path $env:USERPROFILE $s)};$alvos+=$env:USERPROFILE;foreach($d in (Get-PSDrive -PSProvider FileSystem)){$alvos+=$d.Root};foreach($a in $alvos){foreach($f in $n){$c=(Get-ChildItem -Path (Join-Path $a $f) -File -EA SilentlyContinue|Sort-Object LastWriteTime -Descending|Select-Object -First 1);if($c){$r=$c.FullName;break}}; if($r){break}}};if(-not $r){Add-Type -AssemblyName System.Windows.Forms;$g=New-Object System.Windows.Forms.OpenFileDialog;$g.Title='Where is the package (.zip)?';$g.Filter='Local Suite package|RADIOTERAPIA_AI_LOCAL_SUITE_*.zip;AUTO_CONTORNO*.zip|.zip files|*.zip';$g.InitialDirectory=(Join-Path $env:USERPROFILE 'Downloads');if($g.ShowDialog() -eq 'OK'){$r=$g.FileName}};if($r){Set-Content -LiteralPath $env:RADAI_SAIDA -Value $r -Encoding ASCII}"
if not exist "%RESP%" goto :zip_nao_achado
goto :zip_achado

:extracao_falhou
echo.
echo   ============================================================
echo    THE EXTRACTION DID NOT FINISH
echo   ============================================================
echo.
echo    The message above says why. The usual causes are a full disk
echo    and an antivirus holding a file during the extraction.
echo.
echo    The short way: extract the .zip yourself, on a disk with enough
echo    space, and run INSTALL.cmd from the extracted folder.
echo   ============================================================
echo.
pause
exit /b 1

:zip_achado
set "ZIPI="
set /p ZIPI=<"%RESP%"
del /q "%RESP%" 2>nul
if not defined ZIPI goto :zip_nao_achado
if not exist "%ZIPI%" goto :zip_nao_achado

echo   Package: %ZIPI%
set "RESPX=%TEMP%\radai_inst_extrai.txt"
if exist "%RESPX%" del /q "%RESPX%"
set "RADAI_ZIP=%ZIPI%"
set "RADAI_SAIDA=%RESPX%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop';Add-Type -AssemblyName System.IO.Compression.FileSystem;$z=$env:RADAI_ZIP;try{$a=[System.IO.Compression.ZipFile]::OpenRead($z);$itens=@($a.Entries|Where-Object{$_.Name});$quantos=$itens.Count;$precisa=[int64](($itens|Measure-Object -Property Length -Sum).Sum*1.05);$a.Dispose()}catch{Write-Host ('   Could not read the .zip: '+$_.Exception.Message);exit 1};$cand=@();try{$dz=[System.IO.Path]::GetPathRoot($z);if($dz){$dd=New-Object System.IO.DriveInfo($dz);if($dd.IsReady -and $dd.DriveType -eq 'Fixed'){$cand+=$dd}}}catch{};foreach($d in [System.IO.DriveInfo]::GetDrives()){try{if($d.IsReady -and $d.DriveType -eq 'Fixed'){$cand+=$d}}catch{}};$cand=$cand|Sort-Object @{e={$_.RootDirectory.FullName -eq [System.IO.Path]::GetPathRoot($z)};d=$true},@{e={$_.AvailableFreeSpace};d=$true};$alvo=$null;foreach($d in $cand){if($d.AvailableFreeSpace -gt $precisa){$alvo=(Join-Path $d.RootDirectory.FullName 'radai_pacote_extraido');break}};if(-not $alvo){Write-Host ('   NO DISK HAS ENOUGH SPACE: the package needs '+[math]::Round($precisa/1GB,1)+' GB.');foreach($d in $cand){Write-Host ('     '+$d.Name+'  free '+[math]::Round($d.AvailableFreeSpace/1GB,1)+' GB')};exit 2};Write-Host ('   Extracting to '+$alvo);Write-Host ('   '+$quantos+' files, '+[math]::Round($precisa/1GB,1)+' GB. This may take a few minutes.');if(Test-Path -LiteralPath $alvo){Remove-Item -LiteralPath $alvo -Recurse -Force -EA SilentlyContinue};try{[System.IO.Compression.ZipFile]::ExtractToDirectory($z,$alvo)}catch{Write-Host ('   The extraction stopped: '+$_.Exception.Message);exit 3};$saiu=@(Get-ChildItem -LiteralPath $alvo -Recurse -File -EA SilentlyContinue).Count;if($saiu -lt $quantos){Write-Host ('   INCOMPLETE extraction: '+$saiu+' of '+$quantos+' files.');exit 4};Write-Host ('   Extracted: '+$saiu+' files');Set-Content -LiteralPath $env:RADAI_SAIDA -Value $alvo -Encoding ASCII"
set "EXTRAI="
if exist "%RESPX%" set /p EXTRAI=<"%RESPX%"
if exist "%RESPX%" del /q "%RESPX%"
if not defined EXTRAI goto :extracao_falhou
if not exist "%EXTRAI%\INSTALL.cmd" goto :extracao_falhou
echo   Extracted. The installation continues from there...
echo.
call "%EXTRAI%\INSTALL.cmd"
set "RCZ=%ERRORLEVEL%"
rmdir /s /q "%EXTRAI%" 2>nul
exit /b %RCZ%

:zip_nao_achado
echo.
echo   ============================================================
echo    PACKAGE NOT FOUND
echo   ============================================================
echo.
echo    This file was opened from INSIDE the .zip, and the .zip
echo    could not be located.
echo.
echo    THE SHORT WAY:
echo      1. Close this window
echo      2. Right-click the package .zip
echo      3. Choose "Extract All..."
echo      4. Open the extracted folder and run INSTALL.cmd
echo   ============================================================
echo.
pause
exit /b 1

:pacote_ok
set "AQUI=%~dp0"
set "PS1=%AQUI%INSTALL.ps1"

echo.
echo ============================================================
echo   Local Suite - installer
echo ============================================================
echo.

where powershell >nul 2>&1
if errorlevel 1 (
  echo   STOPPED: this computer does not have PowerShell.
  echo.
  echo   The installer needs it. Tell whoever manages this computer.
  echo.
  pause
  exit /b 1
)

if not exist "%PS1%" (
  echo   STOPPED: INSTALL.ps1 is not in this folder:
  echo   "%AQUI%"
  echo.
  echo   This almost always means that the .zip was only partly
  echo   extracted, or that this file was opened from INSIDE the .zip.
  echo.
  echo   WHAT TO DO: right-click the .zip, "Extract All...",
  echo   and run INSTALL.cmd from the extracted folder.
  echo.
  pause
  exit /b 1
)

set "RADAI_PASTA_PACOTE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -AbrirAoFinal
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" goto :fim
if "%RC%"=="2" (
  echo   Installation cancelled. Nothing was changed.
  echo.
  pause
  exit /b 2
)
echo ============================================================
echo   THE INSTALLATION DID NOT FINISH ^(code %RC%^).
echo   The message above says why.
echo   Log: %AQUI%INSTALL_LOG.txt
echo ============================================================
echo.
pause
exit /b %RC%

:fim
pause
exit /b 0
