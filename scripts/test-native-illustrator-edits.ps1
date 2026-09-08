#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Scene,
    [Parameter(Mandatory=$true)][string]$PlaybackPlan,
    [Parameter(Mandatory=$true)][string]$TextManifest,
    [Parameter(Mandatory=$true)][string]$PlaybackState,
    [Parameter(Mandatory=$true)][string]$TargetDocumentName,
    [Parameter(Mandatory=$true)][string]$JobId,
    [Parameter(Mandatory=$true)][string]$EditCases,
    [Parameter(Mandatory=$true)][string]$OutputDir
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$pythonRuntime=Resolve-FesilentPython
$sceneDoc=Get-Content -LiteralPath $Scene -Raw -Encoding UTF8 | ConvertFrom-Json
$state=Get-Content -LiteralPath $PlaybackState -Raw -Encoding UTF8 | ConvertFrom-Json
if ($sceneDoc.scene_hash -ne $state.scene_hash) { throw 'Scene/state mismatch' }
$cases=Get-Content -LiteralPath $EditCases -Raw -Encoding UTF8 | ConvertFrom-Json
$output=[IO.Path]::GetFullPath($OutputDir)
New-Item -ItemType Directory -Force -Path $output | Out-Null
$config=[ordered]@{
    operation='qa-export'; scenePath=(Resolve-Path -LiteralPath $Scene).Path
    planPath=(Resolve-Path -LiteralPath $PlaybackPlan).Path; textManifestPath=(Resolve-Path -LiteralPath $TextManifest).Path
    targetDocumentName=$TargetDocumentName; jobId=$JobId; rootName=('FESILENT_NATIVE_ILLUSTRATOR_JOB_'+$JobId)
    transform=$state.transform
}
$source=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'native_illustrator_runtime.jsx') -Raw -Encoding UTF8
if ($state.target_document_name -ne $TargetDocumentName) { throw 'Edit QA target differs from saved playback identity' }
if ($state.runtime_sha256 -ne (Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'native_illustrator_runtime.jsx') -Algorithm SHA256).Hash) { throw 'Edit QA runtime differs from the rendered runtime' }
$app=New-Object -ComObject Illustrator.Application.30
function Export-Probe([string]$Name,[object]$Edit) {
    $config.qaPngPath=Join-Path $output ($Name+'.png')
    $config.qaEdit=$Edit
    $json=($config|ConvertTo-Json -Depth 30 -Compress).Replace([string][char]0x2028,'\u2028').Replace([string][char]0x2029,'\u2029')
    $r=[string]$app.DoJavaScript(('var FESILENT_NATIVE_ILLUSTRATOR_CONFIG='+$json+";`n"+$source))
    if (-not $r.StartsWith('OK|')) { throw $r }
}
try {
    Export-Probe 'baseline' $null
    foreach ($case in @($cases.cases)) {
        if ($case.id -notmatch '^[A-Za-z0-9_-]+$') { throw 'Invalid case id' }
        Export-Probe $case.id $case
    }
    Export-Probe 'restored' $null
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'validate_native_edit_cases.py'), '--scene', $Scene, '--cases', $EditCases, '--renders', $output)
    if ($LASTEXITCODE -ne 0) { throw 'Native edit behavior QA failed' }
} finally { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app) }
