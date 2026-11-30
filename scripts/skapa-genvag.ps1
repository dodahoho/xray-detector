<#
    Skapar en genväg till X-ray detector (TASK-204).

    Genvägen startar scripts\xray-detector.vbs, som kör
    scripts\xray-detector.cmd i en dold konsol. All startlogik ligger i repot,
    så genvägen kan ligga var som helst på datorn.

    En .lnk lagrar absoluta sökvägar. Kopiera därför inte genvägen till en
    dator där repot ligger någon annanstans: kör det här skriptet i den klonen
    i stället.
#>
[CmdletBinding()]
param(
    # Mappen där genvägen läggs. Standard är skrivbordet.
    [string]$Plats = [Environment]::GetFolderPath('Desktop')
)

$ErrorActionPreference = 'Stop'

$rot = Split-Path -Parent $PSScriptRoot
$start = Join-Path $rot 'scripts\xray-detector.cmd'
$ikon = Join-Path $rot 'xray_detector\ui\assets\app.ico'
$genvagsfil = Join-Path $Plats 'X-ray detector.lnk'

if (-not (Test-Path -LiteralPath $start)) {
    throw "Hittar inte $start. Skriptet ska ligga i repots scripts-mapp."
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv saknas. Installera uv från https://docs.astral.sh/uv/ och kör om skriptet.'
}

# Samma installation som README:s kom igång, så att första klicket på genvägen
# inte behöver vänta på en nedladdning som ingen ser.
if (-not (Test-Path -LiteralPath (Join-Path $rot '.venv\Scripts\python.exe'))) {
    Write-Host 'Första gången: installerar beroenden med uv sync --extra cu128...'
    Push-Location $rot
    try {
        & uv sync --extra cu128
        if ($LASTEXITCODE -ne 0) {
            throw 'uv sync misslyckades.'
        }
    }
    finally {
        Pop-Location
    }
}

if (-not (Test-Path -LiteralPath $Plats)) {
    New-Item -ItemType Directory -Path $Plats | Out-Null
}

$skal = New-Object -ComObject WScript.Shell
$genvag = $skal.CreateShortcut($genvagsfil)
$genvag.TargetPath = Join-Path $env:WINDIR 'System32\wscript.exe'
$genvag.Arguments = '"' + (Join-Path $rot 'scripts\xray-detector.vbs') + '"'
$genvag.WorkingDirectory = $rot
$genvag.IconLocation = '"' + $ikon + '",0'
$genvag.Description = 'Startar X-ray detector'
$genvag.Save()

Write-Host "Genvägen ligger på $genvagsfil"
