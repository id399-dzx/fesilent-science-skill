#requires -Version 5.1

[CmdletBinding()]
param(
    [switch]$SkipIllustratorCheck,
    [switch]$RequireIllustratorOpen
)

$ErrorActionPreference = 'Stop'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
. $pythonResolver
$pythonRuntime = Resolve-FesilentPython

Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '-r', $requirements)

if ($LASTEXITCODE -ne 0) { throw 'Local dependency installation failed.' }

$doctor = Join-Path $PSScriptRoot 'doctor-local.ps1'
$doctorArguments = @{}
if ($SkipIllustratorCheck) { $doctorArguments.SkipIllustrator = $true }
if ($RequireIllustratorOpen) { $doctorArguments.RequireIllustratorOpen = $true }
& $doctor @doctorArguments
if ($LASTEXITCODE -ne 0) { throw 'Dependencies installed, but local diagnostics found a blocking requirement.' }
Write-Output 'LOCAL_SETUP_OK|skill=fesilent-science-skill'
