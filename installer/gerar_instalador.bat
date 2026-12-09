@echo off
setlocal enableextensions
title Gerar instalador - LaunchPC
cd /d "%~dp0.."

py --version >nul 2>&1
if errorlevel 1 (
  echo Python nao encontrado. Instale em python.org e marque "Add python.exe to PATH".
  goto erro
)

echo [1/3] Instalando bibliotecas...
py -m pip install --upgrade -r requirements-build.txt
if errorlevel 1 goto erro

echo [2/3] Gerando o programa (pode demorar alguns minutos)...
taskkill /f /im LaunchPC.exe >nul 2>&1
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build
py -m PyInstaller --noconfirm --clean --onedir --windowed --name LaunchPC --icon assets\icon.ico --collect-submodules pygame --hidden-import PIL._tkinter_finder --distpath dist --workpath build --specpath build launchpc.pyw
if errorlevel 1 goto erro

echo [3/3] Procurando o Inno Setup...
set "ISCC="
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do (
  if exist %%P set "ISCC=%%~P"
)
if not defined ISCC (
  echo Inno Setup nao encontrado. Instale em https://jrsoftware.org/isdl.php ou: winget install JRSoftware.InnoSetup
  goto erro
)
"%ISCC%" "installer\instalador.iss"
if errorlevel 1 goto erro
echo.
echo Pronto! Instalador em: %CD%\Output\Instalar_LaunchPC.exe
start "" "%CD%\Output"
pause
exit /b 0

:erro
echo.
echo Nao foi concluido. Copie as mensagens acima para pedir ajuda.
pause
exit /b 1
