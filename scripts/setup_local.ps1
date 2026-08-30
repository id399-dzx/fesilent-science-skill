#requires -Version 5.1

[CmdletBinding()]
param(
    [switch]$SkipIllustratorCheck,
    [switch]$RequireIllustratorOpen
)

$ErrorActionPreference = 'Stop'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'

if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 -m pip install --disable-pip-version-check -r $requirements
} elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python -m pip install --disable-pip-version-check -r $requirements
} else {
    throw 'Python 3.11 or newer is required.'
}

if ($LASTEXITCODE -ne 0) { throw 'Local dependency installation failed.' }

$doctor = Join-Path $PSScriptRoot 'doctor-local.ps1'
$doctorArguments = @{}
if ($SkipIllustratorCheck) { $doctorArguments.SkipIllustrator = $true }
if ($RequireIllustratorOpen) { $doctorArguments.RequireIllustratorOpen = $true }
& $doctor @doctorArguments
if ($LASTEXITCODE -ne 0) { throw 'Dependencies installed, but local diagnostics found a blocking requirement.' }
Write-Output 'LOCAL_SETUP_OK|skill=fesilent-science-skill'
