#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$InputImage,
    [Parameter(Mandatory = $true)]
    [string]$OutputRoot,
    [string]$TextManifest = '',
    [string]$CandidateCleaned = '',
    [string]$SemanticManifest = '',
    [ValidateSet('auto', 'flat-science', 'reference-fidelity')]
    [string]$Mode = 'auto',
    [ValidateSet('center', 'top-center', 'left-center', 'bottom-center', 'bottom-right', 'top-right', 'bottom-left', 'top-left')]
    [string]$Placement = 'center',
    [ValidateRange(0.01, 1.0)]
    [double]$MaxWidthFraction = 0.92,
    [ValidateRange(0.01, 1.0)]
    [double]$MaxHeightFraction = 0.94,
    [ValidateRange(0, 1000)]
    [int]$DelayMs = 0,
    [ValidateRange(1, 50)]
    [int]$MinBatchSize = 20,
    [ValidateRange(1, 50)]
    [int]$MaxBatchSize = 50,
    [ValidateRange(2, 64)]
    [int]$Colors = 16,
    [ValidateRange(0, 1000000)]
    [double]$MinArea = 8,
    [ValidateRange(0, 1000)]
    [double]$Simplify = 0.8,
    [string]$TracingPreset = '',
    [string]$QaThresholds = '',
    [switch]$PreserveOneToOne,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
if (-not (Test-Path -LiteralPath $pythonResolver -PathType Leaf)) { throw "Missing required runtime file: $pythonResolver" }
. $pythonResolver
$pythonRuntime = Resolve-FesilentPython
$inputPath = (Resolve-Path -LiteralPath $InputImage).Path
$outputRootPath = [IO.Path]::GetFullPath($OutputRoot)
New-Item -ItemType Directory -Force -Path $outputRootPath | Out-Null

$allocator = Join-Path $PSScriptRoot 'allocate_shibielujing_name.py'
$prepareReference = Join-Path $PSScriptRoot 'prepare_reference.py'
$routeMode = Join-Path $PSScriptRoot 'route_mode.py'
$qaCompare = Join-Path $PSScriptRoot 'qa_compare.py'
$fontValidator = Join-Path $PSScriptRoot 'validate_text_fonts.py'
$illustratorFontValidator = Join-Path $PSScriptRoot 'validate-illustrator-fonts.ps1'
$flatRunner = Join-Path $PSScriptRoot 'run_cell_lct.ps1'
$vectorizer = Join-Path $PSScriptRoot 'vectorize-local.ps1'
$textMerger = Join-Path $PSScriptRoot 'merge_live_text.py'
$referenceRunner = Join-Path $PSScriptRoot 'run_reference_fidelity.ps1'
foreach ($required in @($allocator, $prepareReference, $routeMode, $qaCompare, $fontValidator, $illustratorFontValidator, $flatRunner, $vectorizer, $textMerger, $referenceRunner)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing required runtime file: $required" }
}

$baseName = (Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $allocator, '--root', $outputRootPath) | Select-Object -Last 1).Trim()
if ($baseName -notmatch '^shibielujing\d+$') { throw 'Could not allocate the required output name.' }
$jobRoot = Join-Path $outputRootPath $baseName
$canonicalRoot = Join-Path $jobRoot 'canonical'
New-Item -ItemType Directory -Force -Path $canonicalRoot | Out-Null

if ([string]::IsNullOrWhiteSpace($TextManifest)) {
    $textManifestPath = Join-Path $jobRoot "$baseName-text-manifest.json"
    [IO.File]::WriteAllText($textManifestPath, "{`n  `"schema_version`": `"2.0`",`n  `"text_elements`": []`n}`n", [Text.UTF8Encoding]::new($false))
} else {
    $textManifestPath = (Resolve-Path -LiteralPath $TextManifest).Path
}

$prepareArgs = @('-X', 'utf8', $prepareReference, '--source', $inputPath, '--output-dir', $canonicalRoot, '--text-manifest', $textManifestPath)
if (-not [string]::IsNullOrWhiteSpace($CandidateCleaned)) {
    $candidatePath = (Resolve-Path -LiteralPath $CandidateCleaned).Path
    $prepareArgs += @('--candidate-cleaned', $candidatePath)
}
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $prepareArgs | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Canonical reference preparation failed.' }

$canonicalCanvas = Join-Path $canonicalRoot 'canonical-canvas.json'
$canonicalPng = Join-Path $canonicalRoot 'canonical.png'
$cleanedPng = Join-Path $canonicalRoot 'cleaned.png'
$textMask = Join-Path $canonicalRoot 'text-mask.png'
$canonicalTextManifest = Join-Path $canonicalRoot 'text-manifest.json'
$cleanupReport = Join-Path $canonicalRoot 'cleanup-report.json'
$modeReport = Join-Path $jobRoot "$baseName-mode.json"
$fontReport = Join-Path $jobRoot "$baseName-font-report.json"
$illustratorFontReport = Join-Path $jobRoot "$baseName-illustrator-font-report.json"
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $routeMode, '--image', $canonicalPng, '--mode', $Mode, '--report', $modeReport) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Mode routing failed.' }
$selectedMode = [string](Get-Content -Raw -LiteralPath $modeReport | ConvertFrom-Json).selected_mode
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $fontValidator, '--manifest', $canonicalTextManifest, '--report', $fontReport, '--allow-font-missing') | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Text font or glyph validation failed. See $fontReport" }

if ($DryRun) {
    [ordered]@{
        ok = $true; mode = 'dry-run'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
        text_mask = $textMask; cleanup_report = $cleanupReport; mode_report = $modeReport; font_report = $fontReport; text_manifest = $canonicalTextManifest
    } | ConvertTo-Json -Compress
    exit 0
}

& $illustratorFontValidator -Manifest $canonicalTextManifest -Report $illustratorFontReport | Out-Null

if ($selectedMode -eq 'reference-fidelity') {
    $outputAi = Join-Path $jobRoot "$baseName.ai"
    $qaPng = Join-Path $jobRoot "$baseName.png"
    $targetPreview = Join-Path $jobRoot "$baseName-target-preview.png"
    $referenceArgs = @{
        CleanedImage = $cleanedPng; CanonicalCanvas = $canonicalCanvas; TextManifest = $canonicalTextManifest
        JobRoot = $jobRoot; OutputAi = $outputAi; QaPng = $qaPng; TargetPreview = $targetPreview
        TracingPreset = $TracingPreset; BatchSize = $MaxBatchSize; MaxWidthFraction = $MaxWidthFraction
        MaxHeightFraction = $MaxHeightFraction; DelayMs = $DelayMs
    }
    if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) { $referenceArgs.SemanticManifest = (Resolve-Path -LiteralPath $SemanticManifest).Path }
    if ($PreserveOneToOne) { $referenceArgs.PreserveOneToOne = $true }
    $referenceResult = & $referenceRunner @referenceArgs | ConvertFrom-Json
    $qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
    $qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', $qaPng, '--report', $qaReport, '--regions', [string]$referenceResult.semantic_scene)
    if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) {
        $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path)
    }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Reference-fidelity QA failed. See $qaReport" }
    [ordered]@{
        ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
        text_mask = $textMask; cleanup_report = $cleanupReport; mode_report = $modeReport; font_report = $fontReport; illustrator_font_report = $illustratorFontReport; text_manifest = $canonicalTextManifest
        native_cache_ai = $referenceResult.native_cache_ai; native_index = $referenceResult.native_index
        semantic_scene = $referenceResult.semantic_scene; playback_plan = $referenceResult.playback_plan
        semantic_qa_png = $referenceResult.semantic_qa_png; semantic_edit_qa_png = $referenceResult.semantic_edit_qa_png
        semantic_edit_qa_report = $referenceResult.semantic_edit_qa_report; semantic_edit_object_id = $referenceResult.semantic_edit_object_id
        playback = $referenceResult.playback; ai = $referenceResult.ai; png = $referenceResult.qa_png
        target_preview = $referenceResult.target_preview; qa_report = $qaReport
    } | ConvertTo-Json -Compress
    exit 0
}

$internalRoot = Join-Path $jobRoot '.cell-lct-internal\live-cache'
$rawSvg = Join-Path $jobRoot "$baseName-vector.svg"
$outputSvg = Join-Path $jobRoot "$baseName.svg"
$outputAi = Join-Path $jobRoot "$baseName.ai"
$outputPng = Join-Path $jobRoot "$baseName.png"
$targetPreview = Join-Path $jobRoot "$baseName-target-preview.png"
$cleanedPreview = Join-Path $jobRoot "$baseName-cleaned-preview.png"
$vectorReport = Join-Path $jobRoot "$baseName-vector-report.json"
$vectorValidation = Join-Path $jobRoot "$baseName-vector-validation.json"
& $vectorizer -InputImage $cleanedPng -OutputSvg $rawSvg -PreviewPath $cleanedPreview -ReportPath $vectorReport -ValidationReportPath $vectorValidation -Colors $Colors -MinArea $MinArea -Simplify $Simplify | Out-Null
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $textMerger, '--input-svg', $rawSvg, '--text-manifest', $canonicalTextManifest, '--output-svg', $outputSvg) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Live-text merge failed.' }
$flatArguments = @{
    InputSvg = $outputSvg; WorkDir = $internalRoot; OutputAi = $outputAi; OutputPng = $outputPng
    CanonicalCanvas = $canonicalCanvas; TargetPreview = $targetPreview
    Placement = $Placement; MaxWidthFraction = $MaxWidthFraction; MaxHeightFraction = $MaxHeightFraction
    DelayMs = $DelayMs; MinBatchSize = $MinBatchSize; MaxBatchSize = $MaxBatchSize
}
& $flatRunner @flatArguments | Out-Null
$qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
$qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', $outputPng, '--report', $qaReport)
if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) {
    $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path)
}
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Flat-science Canonical QA failed. See $qaReport" }
[ordered]@{
    ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
    canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
    text_mask = $textMask; cleanup_report = $cleanupReport; mode_report = $modeReport; font_report = $fontReport; illustrator_font_report = $illustratorFontReport; text_manifest = $canonicalTextManifest
    svg = $outputSvg; vector_svg = $rawSvg; vector_report = $vectorReport; vector_validation = $vectorValidation
    ai = $outputAi; png = $outputPng; target_preview = $targetPreview; qa_report = $qaReport; work_dir = $internalRoot
} | ConvertTo-Json -Compress
