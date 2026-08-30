#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$TargetDocumentName,
    [Parameter(Mandatory = $true)][string]$CanonicalCanvas,
    [Parameter(Mandatory = $true)][string]$RootsJson,
    [Parameter(Mandatory = $true)][string]$OutputPng,
    [Parameter(Mandatory = $true)][string]$OutputAi,
    [Parameter(Mandatory = $true)][string]$AttributionGroupName,
    [Parameter(Mandatory = $true)][string]$Report
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'resolve-illustrator.ps1')
$runtimePath = Join-Path $PSScriptRoot 'hybrid_qa_runtime.jsx'
foreach ($required in @($runtimePath, $CanonicalCanvas, $RootsJson)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing hybrid QA input: $required" }
}
$canvas = Get-Content -Raw -LiteralPath $CanonicalCanvas -Encoding UTF8 | ConvertFrom-Json
$roots = Get-Content -Raw -LiteralPath $RootsJson -Encoding UTF8 | ConvertFrom-Json
$outputPath = [IO.Path]::GetFullPath($OutputPng)
$reportPath = [IO.Path]::GetFullPath($Report)
New-Item -ItemType Directory -Force -Path ([IO.Path]::GetDirectoryName($outputPath)) | Out-Null
$configuration = [ordered]@{
    target_document_name = $TargetDocumentName
    width = [double]$canvas.width
    height = [double]$canvas.height
    roots = @($roots.roots)
    output_png = ($outputPath -replace '\\', '/')
    output_ai = ([IO.Path]::GetFullPath($OutputAi) -replace '\\', '/')
    attribution_group_name = $AttributionGroupName
}
$configJson = $configuration | ConvertTo-Json -Compress -Depth 12
$configJson = [regex]::Replace($configJson, '[^\u0000-\u007F]', { param($match) return ('\u{0:x4}' -f [int][char]$match.Value) })
$runtimeJson = (($runtimePath -replace '\\', '/') | ConvertTo-Json -Compress)
$illustratorRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
if ($null -eq $illustratorRuntime) { throw 'A supported Illustrator instance must already be open.' }
$illustrator = $null
try {
    $illustrator = New-Object -ComObject $illustratorRuntime.ProgId
    $bootstrap = "var FESILENT_HYBRID_QA_CONFIG = $configJson; String(`$`.evalFile(new File($runtimeJson)));"
    $response = [string]$illustrator.DoJavaScript($bootstrap)
    if (-not $response.StartsWith('OK|')) { throw "Hybrid canonical QA export failed: $response" }
    if (-not (Test-Path -LiteralPath $outputPath -PathType Leaf)) { throw 'Hybrid canonical QA PNG is missing.' }
    if (-not (Test-Path -LiteralPath ([IO.Path]::GetFullPath($OutputAi)) -PathType Leaf)) { throw 'Hybrid finalized AI is missing.' }
    $result = [ordered]@{ schema_version = '1.0'; status = 'PASS'; response = $response; output_png = $outputPath; output_ai = [IO.Path]::GetFullPath($OutputAi); target_document_name = $TargetDocumentName; attribution_group_name = $AttributionGroupName; roots = @($roots.roots) }
    [IO.File]::WriteAllText($reportPath, ($result | ConvertTo-Json -Depth 12) + "`n", [Text.UTF8Encoding]::new($false))
    $result | ConvertTo-Json -Compress -Depth 12
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}
