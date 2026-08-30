#requires -Version 5.1

[CmdletBinding()]
param(
    [ValidateSet('List', 'Select', 'Hide', 'Show', 'Lock', 'Unlock', 'Move')]
    [string]$Action = 'List',
    [string]$SemanticObjectId = '',
    [string]$RootGroupName = '',
    [double]$Dx = 0,
    [double]$Dy = 0
)

$ErrorActionPreference = 'Stop'
$resolver = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
$runtime = Join-Path $PSScriptRoot 'semantic_editor.jsx'
foreach ($required in @($resolver, $runtime)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing semantic editor runtime: $required" }
}
if ($Action -ne 'List' -and [string]::IsNullOrWhiteSpace($SemanticObjectId)) { throw "SemanticObjectId is required for $Action." }
. $resolver
$resolved = Resolve-CellLctIllustratorRuntime -RequireRunning
if ($null -eq $resolved) { throw 'Illustrator must already be open.' }
$configuration = [ordered]@{
    action = $Action.ToLowerInvariant()
    semanticObjectId = $SemanticObjectId
    rootGroupName = $RootGroupName
    dx = $Dx
    dy = $Dy
}
$configJson = $configuration | ConvertTo-Json -Compress -Depth 5
$configJson = [regex]::Replace($configJson, '[^\u0000-\u007F]', {
    param($match)
    return ('\u{0:X4}' -f [int][char]$match.Value)
})
$runtimeJson = (($runtime -replace '\\', '/') | ConvertTo-Json -Compress)
$bootstrap = "var FESILENT_SEMANTIC_EDITOR_CONFIG = $configJson; String(`$`.evalFile(new File($runtimeJson)));"
$illustrator = $null
try {
    $illustrator = New-Object -ComObject $resolved.ProgId
    $result = [string]$illustrator.DoJavaScript($bootstrap)
    if (-not $result.StartsWith('OK|')) { throw "Semantic editor failed: $result" }
    $result
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}
