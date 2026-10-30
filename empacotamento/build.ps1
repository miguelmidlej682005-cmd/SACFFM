# build.ps1 - gera o executavel, o ZIP portatil e o instalador do SACFFM.
#
# Uso (PowerShell, na pasta empacotamento):
#   powershell -ExecutionPolicy Bypass -File build.ps1 -Src "C:\caminho\ProjetoMulticamadaV2"
# Opcoes:
#   -Python "py -3.12"     interpretador usado para criar o ambiente de build
#   -SemInstalador         pula o Inno Setup
#   -CertThumbprint ABC..  assina SACFFM.exe e o instalador com o certificado
#                          instalado no Windows (signtool do Windows SDK)
#   -AmostraFilme / -AmostraSubstrato   CSVs usados no autoteste
#
# Saidas em .\saida : SACFFM_<versao>_instalador.exe, SACFFM_<versao>_portatil.zip,
# SHA256SUMS.txt e autoteste.txt

param(
    [Parameter(Mandatory = $true)][string]$Src,
    [string]$Python = "py -3",
    [switch]$SemInstalador,
    [string]$CertThumbprint = "",
    [string]$AmostraFilme = "",
    [string]$AmostraSubstrato = "",
    [string]$Versao = "1.0.1"
)

$ErrorActionPreference = "Stop"
$Aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Aqui
$Saida = Join-Path $Aqui "saida"
New-Item -ItemType Directory -Force -Path $Saida | Out-Null
$Src = (Resolve-Path $Src).Path
if (-not (Test-Path (Join-Path $Src "analisador.py"))) { throw "analisador.py nao encontrado em $Src" }

function Passo($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }

# 1. ambiente isolado so com o necessario (deixa o executavel menor)
Passo "Ambiente de build (.venv_build)"
if (-not (Test-Path ".venv_build\Scripts\python.exe")) {
    Invoke-Expression "$Python -m venv .venv_build"
}
$Py = Join-Path $Aqui ".venv_build\Scripts\python.exe"
& $Py -m pip install --upgrade pip | Out-Null
& $Py -m pip install -r requirements-build.txt
if ($LASTEXITCODE) { throw "pip falhou" }
& $Py -m pip freeze | Out-File -Encoding ascii (Join-Path $Saida "versoes_usadas.txt")

# 2. splash, icone e imagens do instalador
Passo "Imagens (splash, icone, instalador)"
& $Py make_assets.py --saida build_assets
if ($LASTEXITCODE) { throw "make_assets falhou" }

# 3. PyInstaller (pasta, sem UPX)
Passo "PyInstaller"
$env:SACFFM_SRC = $Src
$env:SACFFM_ASSETS = Join-Path $Aqui "build_assets"
& $Py -m PyInstaller --noconfirm --clean SACFFM.spec
if ($LASTEXITCODE) { throw "PyInstaller falhou" }
$Exe = Join-Path $Aqui "dist\SACFFM\SACFFM.exe"

# 4. assinatura opcional
function Assinar($arquivo) {
    if (-not $CertThumbprint) { return }
    $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $signtool) { throw "signtool.exe nao encontrado (instale o Windows SDK)" }
    & $signtool.FullName sign /sha1 $CertThumbprint /fd SHA256 /tr http://time.certum.pl /td SHA256 $arquivo
    if ($LASTEXITCODE) { throw "assinatura falhou: $arquivo" }
}
Assinar $Exe

# 5. autoteste do executavel gerado
if ($AmostraFilme -and $AmostraSubstrato) {
    Passo "Autoteste do executavel"
    $rel = Join-Path $Saida "autoteste.txt"
    $p = Start-Process -FilePath $Exe -ArgumentList "--autoteste", "`"$AmostraFilme`"", "`"$AmostraSubstrato`"", "`"$rel`"" -Wait -PassThru
    Get-Content $rel | Write-Host
    if ($p.ExitCode -ne 0) { throw "autoteste falhou (codigo $($p.ExitCode))" }
}

# 6. ZIP portatil (roda sem instalar)
Passo "ZIP portatil"
$Zip = Join-Path $Saida "SACFFM_${Versao}_portatil.zip"
if (Test-Path $Zip) { Remove-Item $Zip }
Compress-Archive -Path (Join-Path $Aqui "dist\SACFFM") -DestinationPath $Zip

# 7. instalador Inno Setup
if (-not $SemInstalador) {
    Passo "Instalador (Inno Setup)"
    $iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
              "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) { throw "ISCC.exe nao encontrado. Instale com: winget install JRSoftware.InnoSetup" }
    $isccArgs = @("/DDistDir=$Aqui\dist\SACFFM", "/DAssetsDir=$Aqui\build_assets", "/DOutDir=$Saida", "/DMyAppVersion=$Versao")
    & $iscc @isccArgs SACFFM.iss
    if ($LASTEXITCODE) { throw "Inno Setup falhou" }
    Assinar (Join-Path $Saida "SACFFM_${Versao}_instalador.exe")
}

# 8. somas SHA-256 para quem recebe conferir o arquivo
Passo "SHA-256"
Get-ChildItem $Saida -Include *.exe, *.zip -Recurse | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name
} | Out-File -Encoding ascii (Join-Path $Saida "SHA256SUMS.txt")
Get-Content (Join-Path $Saida "SHA256SUMS.txt")
Write-Host "`nPronto. Arquivos em $Saida" -ForegroundColor Green
