#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$CleanedImage,
    [Parameter(Mandatory = $true)][string]$CanonicalCanvas,
    [Parameter(Mandatory = $true)][string]$TextManifest,
    [Parameter(Mandatory = $true)][string]$SemanticManifest,
    [Parameter(Mandatory = $true)][string]$ChannelPlan,
    [Parameter(Mandatory = $true)][string]$JobRoot,
    [Parameter(Mandatory = $true)][string]$OutputAi,
    [Parameter(Mandatory = $true)][string]$QaPng,
    [Parameter(Mandatory = $true)][string]$TargetPreview,
    [string]$TracingPreset = '',
    [ValidateRange(1, 50)][int]$MinBatchSize = 20,
    [ValidateRange(1, 50)][int]$MaxBatchSize = 50,
    [ValidateRange(2, 64)][int]$Colors = 16,
    [ValidateRange(0, 1000000)][double]$MinArea = 8,
    [ValidateRange(0, 1000)][double]$Simplify = 0.8,
    [ValidateRange(0.01, 1.0)][double]$MaxWidthFraction = 0.92,
    [ValidateRange(0.01, 1.0)][double]$MaxHeightFraction = 0.94,
    [ValidateRange(0, 1000)][int]$DelayMs = 0,
    [switch]$PreserveOneToOne
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
. (Join-Path $PSScriptRoot 'resolve-illustrator.ps1')
$pythonRuntime = Resolve-FesilentPython
$assetBuilder = Join-Path $PSScriptRoot 'prepare_hybrid_assets.py'
$referenceRunner = Join-Path $PSScriptRoot 'run_reference_fidelity.ps1'
$vectorizer = Join-Path $PSScriptRoot 'vectorize_local.py'
$vectorValidator = Join-Path $PSScriptRoot 'validate_vector_svg.py'
$textMerger = Join-Path $PSScriptRoot 'merge_live_text.py'
$flatRunner = Join-Path $PSScriptRoot 'run_cell_lct.ps1'
$hybridQaExporter = Join-Path $PSScriptRoot 'export_hybrid_qa.ps1'
foreach ($required in @($assetBuilder, $referenceRunner, $vectorizer, $vectorValidator, $textMerger, $flatRunner, $hybridQaExporter)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing hybrid runtime file: $required" }
}

$jobPath = [IO.Path]::GetFullPath($JobRoot); New-Item -ItemType Directory -Force -Path $jobPath | Out-Null
$jobStem = Split-Path -Leaf $jobPath
$assetRoot = Join-Path $jobPath 'hybrid-assets'
$assetOutput = Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @(
    '-X', 'utf8', $assetBuilder, '--cleaned-image', (Resolve-Path -LiteralPath $CleanedImage).Path,
    '--channel-plan', (Resolve-Path -LiteralPath $ChannelPlan).Path,
    '--semantic-manifest', (Resolve-Path -LiteralPath $SemanticManifest).Path, '--output-dir', $assetRoot
)
if ($LASTEXITCODE -ne 0) { throw "Hybrid asset preparation failed: $assetOutput" }
$assetReportPath = Join-Path $assetRoot 'hybrid-assets-report.json'
$assetReport = Get-Content -Raw -LiteralPath $assetReportPath -Encoding UTF8 | ConvertFrom-Json
if (-not [bool]$assetReport.recomposition_exact -or -not [bool]$assetReport.paint_order_safe) { throw 'Hybrid asset safety gates did not pass.' }

$illustratorRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
if ($null -eq $illustratorRuntime) { throw 'A supported Illustrator instance must already be open.' }
$illustrator = $null
try {
    $illustrator = New-Object -ComObject $illustratorRuntime.ProgId
    if ($illustrator.Documents.Count -lt 1) { throw 'An open Illustrator target document is required.' }
    $targetDocumentName = [string]$illustrator.ActiveDocument.Name
    $sameNameCount = 0
    for ($documentIndex = 0; $documentIndex -lt $illustrator.Documents.Count; $documentIndex++) {
        if ([string]$illustrator.Documents.Item($documentIndex + 1).Name -eq $targetDocumentName) { $sameNameCount++ }
    }
    if ($sameNameCount -ne 1) { throw "TARGET_DOCUMENT_IDENTITY_ERROR|Document name is not unique: $targetDocumentName" }
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}

$fidelityRoot = Join-Path $jobPath "$jobStem-hybrid-fidelity"
$fidelityAi = Join-Path $fidelityRoot "$jobStem-hybrid-fidelity-stage.ai"
$fidelityQa = Join-Path $fidelityRoot "$jobStem-hybrid-fidelity-qa.png"
$fidelityPreview = Join-Path $fidelityRoot "$jobStem-hybrid-fidelity-target-preview.png"
$referenceArgs = @{
    CleanedImage = [string]$assetReport.fidelity_base; CanonicalCanvas = $CanonicalCanvas
    TextManifest = [string]$assetReport.empty_text_manifest; SemanticManifest = [string]$assetReport.fidelity_semantic_manifest
    JobRoot = $fidelityRoot; OutputAi = $fidelityAi; QaPng = $fidelityQa; TargetPreview = $fidelityPreview
    TracingPreset = $TracingPreset; BatchSize = $MaxBatchSize; MaxWidthFraction = $MaxWidthFraction
    MaxHeightFraction = $MaxHeightFraction; DelayMs = $DelayMs; TargetDocumentName = $targetDocumentName
}
if ($PreserveOneToOne) { $referenceArgs.PreserveOneToOne = $true }
$referenceResult = & $referenceRunner @referenceArgs | ConvertFrom-Json
$targetDocumentName = [string]$referenceResult.target_document_name

$flatOverlay = [string]$assetReport.flat_overlay
$rawSvg = Join-Path $jobPath "$jobStem-hybrid-flat-vector.svg"
$masterSvg = Join-Path $jobPath "$jobStem-hybrid-flat-master.svg"
$flatPreview = Join-Path $jobPath 'hybrid-flat-source-preview.png'
$flatReport = Join-Path $jobPath 'hybrid-flat-vector-report.json'
$flatValidation = Join-Path $jobPath 'hybrid-flat-vector-validation.json'
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @(
    '-X', 'utf8', $vectorizer, $flatOverlay, '--output-svg', $rawSvg, '--preview', $flatPreview,
    '--report', $flatReport, '--text-manifest', (Resolve-Path -LiteralPath $TextManifest).Path,
    '--no-text-inpaint', '--transparent-background', '--colors', $Colors, '--min-area', $MinArea, '--simplify', $Simplify
) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Hybrid flat-overlay vectorization failed.' }
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $vectorValidator, '--svg', $rawSvg, '--report', $flatValidation) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Hybrid flat-overlay SVG validation failed.' }
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $textMerger, '--input-svg', $rawSvg, '--text-manifest', (Resolve-Path -LiteralPath $TextManifest).Path, '--output-svg', $masterSvg) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Hybrid live-text merge failed.' }

$flatCacheRoot = Join-Path $jobPath "$jobStem-hybrid-flat-cache"
$flatArguments = @{
    InputSvg = $masterSvg; WorkDir = $flatCacheRoot; OutputAi = [IO.Path]::GetFullPath($OutputAi)
    OutputPng = [IO.Path]::GetFullPath($TargetPreview); Placement = 'center'
    TextManifest = (Resolve-Path -LiteralPath $TextManifest).Path; LiveTextReport = (Join-Path $jobPath "$jobStem-live-text-report.json")
    MaxWidthFraction = $MaxWidthFraction; MaxHeightFraction = $MaxHeightFraction
    DelayMs = $DelayMs; MinBatchSize = $MinBatchSize; MaxBatchSize = $MaxBatchSize
    TargetDocumentName = $targetDocumentName; SkipAttribution = $true
}
if ($PreserveOneToOne) { $flatArguments.PreserveOneToOne = $true }
& $flatRunner @flatArguments | Out-Null
$targetDocumentName = [IO.Path]::GetFileName([IO.Path]::GetFullPath($OutputAi))
$flatStatePath = Join-Path $flatCacheRoot 'playback.json'
$flatState = Get-Content -Raw -LiteralPath $flatStatePath -Encoding UTF8 | ConvertFrom-Json
$flatTransform = $flatState.placement_transform
$referencePlacement = $referenceResult.placement
foreach ($comparison in @(
    @([double]$flatTransform.scale, [double]$referencePlacement.scale, 'scale'),
    @([double]$flatTransform.originLeft, [double]$referencePlacement.left, 'left'),
    @([double]$flatTransform.originTop, [double]$referencePlacement.top, 'top')
)) {
    if ([math]::Abs($comparison[0] - $comparison[1]) -gt 0.001) { throw "Hybrid placement mismatch for $($comparison[2])." }
}

$rootsPath = Join-Path $jobPath 'hybrid-qa-roots.json'
$roots = [ordered]@{ schema_version = '1.0'; roots = @(
    [ordered]@{ root_name = [string]$referenceResult.target_root_name; skip_group_names = @([string]$referenceResult.target_attribution_group_name); transform = [ordered]@{ scale = [double]$referencePlacement.scale; originLeft = [double]$referencePlacement.left; originTop = [double]$referencePlacement.top } },
    [ordered]@{ root_name = [string]$flatState.root_group_name; skip_group_names = @('CELL_LCT_ATTRIBUTION'); transform = [ordered]@{ scale = [double]$flatTransform.scale; originLeft = [double]$flatTransform.originLeft; originTop = [double]$flatTransform.originTop } }
) }
[IO.File]::WriteAllText($rootsPath, ($roots | ConvertTo-Json -Depth 10) + "`n", [Text.UTF8Encoding]::new($false))
$hybridQaReport = Join-Path $jobPath 'hybrid-qa-export-report.json'
& $hybridQaExporter -TargetDocumentName $targetDocumentName -CanonicalCanvas $CanonicalCanvas -RootsJson $rootsPath `
    -OutputPng $QaPng -OutputAi $OutputAi -AttributionGroupName ([string]$referenceResult.target_attribution_group_name) -Report $hybridQaReport | Out-Null

$result = [ordered]@{
    ok = $true; mode = 'hybrid-overlay'; target_document_name = $targetDocumentName
    ai = [IO.Path]::GetFullPath($OutputAi); qa_png = [IO.Path]::GetFullPath($QaPng); target_preview = [IO.Path]::GetFullPath($TargetPreview)
    hybrid_assets_report = $assetReportPath; channel_plan = (Resolve-Path -LiteralPath $ChannelPlan).Path
    fidelity = $referenceResult; flat_svg = $masterSvg; flat_vector_report = $flatReport
    flat_vector_validation = $flatValidation; flat_playback = $flatStatePath; hybrid_qa_export_report = $hybridQaReport
}
$result | ConvertTo-Json -Compress -Depth 16
