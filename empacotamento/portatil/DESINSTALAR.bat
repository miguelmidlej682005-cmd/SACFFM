@echo off
rem Remove o SACFFM instalado pelo INSTALAR.bat. As camadas cadastradas
rem (%APPDATA%\SACFFM) ficam guardadas.
setlocal
set "DEST=%LOCALAPPDATA%\Programs\SACFFM"
del "%USERPROFILE%\Desktop\SACFFM.lnk" 2>nul
powershell -NoProfile -Command "Remove-Item -ErrorAction SilentlyContinue (Join-Path ([Environment]::GetFolderPath('Desktop')) 'SACFFM.lnk')"
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\SACFFM.lnk" 2>nul
cd /d "%TEMP%"
rem tudo num bloco so: o cmd le o bloco inteiro antes de apagar este arquivo
(
    rmdir /s /q "%DEST%"
    echo  SACFFM removido. As camadas cadastradas continuam em %APPDATA%\SACFFM.
    pause
    exit /b 0
)
