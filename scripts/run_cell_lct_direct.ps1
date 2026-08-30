param(
    [Parameter(Mandatory = $true)]
    [string]$InputSvg,

    [string]$OutputAi,
    [string]$OutputPng,

    [ValidateSet('center', 'bottom-right', 'top-right', 'bottom-left', 'top-left')]
    [string]$Placement = 'center',

    [ValidateRange(0.01, 1.0)]
    [double]$MaxWidthFraction = 0.72,

    [ValidateRange(0.01, 1.0)]
    [double]$MaxHeightFraction = 0.78,

    [ValidateRange(0, 5000)]
    [int]$DelayMs = 90,

    [switch]$NewDocument,

    [ValidateRange(10, 16348)]
    [double]$DocumentWidth = 1254,

    [ValidateRange(10, 16348)]
    [double]$DocumentHeight = 1254,

    [bool]$ReplaceExistingGroup = $true,

    [ValidateRange(-1, 1000000)]
    [int]$AtomicIndex = -1,

    [bool]$SaveOutputs = $true,

    [string]$AtomicBatchJson,

    [string]$GroupName = 'CELL_LCT_DIRECT_Runtime_SVG',
    [string]$IllustratorProgId = ''
)

$ErrorActionPreference = 'Stop'
$runtimeResolver = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
if (-not (Test-Path -LiteralPath $runtimeResolver -PathType Leaf)) {
    throw "Illustrator runtime resolver is missing: $runtimeResolver"
}
. $runtimeResolver

$resolvedInput = (Resolve-Path -LiteralPath $InputSvg).Path
if ([IO.Path]::GetExtension($resolvedInput) -ne '.svg') {
    throw "Input must be an SVG file: $resolvedInput"
}

$inputDirectory = [IO.Path]::GetDirectoryName($resolvedInput)
$inputStem = [IO.Path]::GetFileNameWithoutExtension($resolvedInput)
if ([string]::IsNullOrWhiteSpace($OutputAi)) {
    $OutputAi = [IO.Path]::Combine($inputDirectory, "${inputStem}_cell_lct.ai")
}
if ([string]::IsNullOrWhiteSpace($OutputPng)) {
    $OutputPng = [IO.Path]::Combine($inputDirectory, "${inputStem}_cell_lct.png")
}

$OutputAi = [IO.Path]::GetFullPath($OutputAi)
$OutputPng = [IO.Path]::GetFullPath($OutputPng)
foreach ($outputPath in @($OutputAi, $OutputPng)) {
    $outputDirectory = [IO.Path]::GetDirectoryName($outputPath)
    if (-not [string]::IsNullOrWhiteSpace($outputDirectory)) {
        New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
    }
}

$runtimePath = Join-Path $PSScriptRoot 'cell_lct_direct_runtime.jsx'
if (-not (Test-Path -LiteralPath $runtimePath)) {
    throw "Runtime JSX is missing: $runtimePath"
}

$atomicBatch = $null
if (-not [string]::IsNullOrWhiteSpace($AtomicBatchJson)) {
    $atomicBatch = @($AtomicBatchJson | ConvertFrom-Json)
}

$configuration = [ordered]@{
    inputSvg = ($resolvedInput -replace '\\', '/')
    outputAi = ($OutputAi -replace '\\', '/')
    outputPng = ($OutputPng -replace '\\', '/')
    placement = $Placement
    maxWidthFraction = $MaxWidthFraction
    maxHeightFraction = $MaxHeightFraction
    delayMs = $DelayMs
    createNewDocument = [bool]$NewDocument
    documentWidth = $DocumentWidth
    documentHeight = $DocumentHeight
    groupName = $GroupName
    replaceExistingGroup = $ReplaceExistingGroup
    atomicIndex = $AtomicIndex
    saveOutputs = $SaveOutputs
    atomicBatch = $atomicBatch
}

$configJson = $configuration | ConvertTo-Json -Compress -Depth 8
$configJson = [regex]::Replace($configJson, '[^\u0000-\u007F]', {
    param($match)
    return ('\u{0:X4}' -f [int][char]$match.Value)
})
$runtimeJson = (($runtimePath -replace '\\', '/') | ConvertTo-Json -Compress)
$bootstrap = "var CELL_LCT_DIRECT_CONFIG = $configJson; $.evalFile(new File($runtimeJson));"

$illustrator = $null
try {
    if ([string]::IsNullOrWhiteSpace($IllustratorProgId)) {
        $resolvedRuntime = Resolve-CellLctIllustratorRuntime
        if ($null -eq $resolvedRuntime) {
            throw 'A supported Illustrator COM runtime was not found (2026/30.x or 2023/27.x).'
        }
        $IllustratorProgId = $resolvedRuntime.ProgId
    }
    $illustrator = New-Object -ComObject $IllustratorProgId
    if ([version]$illustrator.Version -lt [version]'27.0') {
        throw "Illustrator 2023 or newer is required; connected version is $($illustrator.Version)."
    }
    $result = [string]$illustrator.DoJavaScript($bootstrap)
    if (-not $result.StartsWith('OK|')) {
        throw "Illustrator runtime failed: $result"
    }
    $result
} finally {
    if ($null -ne $illustrator) {
        [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null
    }
}
