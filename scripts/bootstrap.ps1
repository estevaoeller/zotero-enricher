$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    throw "Python Launcher 'py' nao foi encontrado. Instale Python 3.10 ou superior."
}

if (-not (Test-Path ".venv")) {
    py -m venv .venv
}

& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -e .
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests -v

Write-Host "Instalacao concluida."
Write-Host "Proximo comando: .\.venv\Scripts\zotero-enricher.exe --project-root . status"
