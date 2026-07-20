param(
    [Parameter(Mandatory=$true)]
    [string]$Collection,

    [switch]$ByKey,
    [switch]$IncludeSubcollections
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
$Cli = ".\.venv\Scripts\zotero-enricher.exe"

if (-not (Test-Path $Cli)) {
    throw "Ambiente não instalado. Execute scripts\bootstrap.ps1 primeiro."
}

$Arguments = @("--project-root", ".", "audit")
if ($ByKey) {
    $Arguments += @("--collection-key", $Collection)
} else {
    $Arguments += @("--collection-name", $Collection)
}
if ($IncludeSubcollections) {
    $Arguments += "--include-subcollections"
}

& $Cli @Arguments
