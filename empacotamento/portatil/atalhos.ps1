# atalhos.ps1 - cria os atalhos do SACFFM (area de trabalho e menu Iniciar).
# Chamado pelo INSTALAR.bat com a pasta de instalacao como argumento.
param([Parameter(Mandatory = $true)][string]$Destino)
$w = New-Object -ComObject WScript.Shell
$pastas = @([Environment]::GetFolderPath('Desktop'),
            (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($p in $pastas) {
    $l = $w.CreateShortcut((Join-Path $p 'SACFFM.lnk'))
    $l.TargetPath = Join-Path $Destino 'python\pythonw.exe'
    $l.Arguments = '"' + (Join-Path $Destino 'app\analisador.py') + '"'
    $l.WorkingDirectory = Join-Path $Destino 'app'
    $l.IconLocation = Join-Path $Destino 'sacffm.ico'
    $l.Description = 'SACFFM - LPP/ITA'
    $l.Save()
}
