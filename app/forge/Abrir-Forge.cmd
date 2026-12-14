@echo off
setlocal
rem The Forge: abre o servidor local e o navegador.
rem Usa o Python embarcado da Local Suite, achado pela marca radai_watcher.py.
set "PY="
if defined RADAI_RAIZ_INSTALACAO if exist "%RADAI_RAIZ_INSTALACAO%\LOCAL_SUITE\radai_watcher.py" set "PY=%RADAI_RAIZ_INSTALACAO%\LOCAL_SUITE\python\python.exe"
if defined PY goto achou
for %%L in (C D E F G H I J K L M N O P Q R S T U V W X Y Z) do (
  if not defined PY if exist "%%L:\RADIOTERAPIA_AI\LOCAL_SUITE\radai_watcher.py" set "PY=%%L:\RADIOTERAPIA_AI\LOCAL_SUITE\python\python.exe"
)
if not defined PY if exist "%LOCALAPPDATA%\RADIOTERAPIA_AI\LOCAL_SUITE\radai_watcher.py" set "PY=%LOCALAPPDATA%\RADIOTERAPIA_AI\LOCAL_SUITE\python\python.exe"
if not defined PY goto falta
:achou
if not exist "%PY%" goto falta
"%PY%" -B "%~dp0forge_servidor.py" --abrir %*
goto fim
:falta
echo.
echo A Local Suite nao foi encontrada. The Forge usa o Python e os modelos dela.
echo Instale a Local Suite e abra este arquivo de novo.
pause
:fim
endlocal
