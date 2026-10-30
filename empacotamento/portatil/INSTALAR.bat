@echo off
rem Instala o SACFFM para o usuario atual (sem precisar de administrador):
rem copia esta pasta para %LOCALAPPDATA%\Programs\SACFFM e cria os atalhos
rem na area de trabalho e no menu Iniciar.
setlocal
cd /d "%~dp0"
if not exist "%~dp0python\pythonw.exe" (
    echo.
    echo  Extraia o arquivo .zip inteiro antes de instalar
    echo  ^(botao direito no .zip, "Extrair tudo..."^) e rode o INSTALAR.bat
    echo  de dentro da pasta extraida.
    echo.
    pause
    exit /b 1
)
set "DEST=%LOCALAPPDATA%\Programs\SACFFM"
echo.
echo  Instalando o SACFFM em:
echo    %DEST%
echo  Isso leva alguns segundos.
echo.
if exist "%DEST%\app" rmdir /s /q "%DEST%\app"
robocopy "%~dp0." "%DEST%" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
    echo  Nao foi possivel copiar os arquivos para %DEST%.
    pause
    exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0atalhos.ps1" "%DEST%"
echo  Pronto. O SACFFM ficou na area de trabalho e no menu Iniciar.
echo  Abrindo o programa...
start "" "%DEST%\python\pythonw.exe" "%DEST%\app\analisador.py"
timeout /t 4 >nul
endlocal
