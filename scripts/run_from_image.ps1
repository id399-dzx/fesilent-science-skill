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
    [string]$NativeSceneManifest = '',
    [string]$NativeEditCases = '',
    [string]$MaterialPlan = '',
    [ValidateSet('auto', 'flat-science', 'reference-fidelity', 'native-illustrator')]
    [string]$Mode = 'auto',
    [ValidateSet('color-regions', 'vtracer')]
    [string]$FlatEngine = 'color-regions',
    [ValidateSet('detail', 'balanced', 'line-art')]
    [string]$TracePreset = 'detail',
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
    [string]$ResumeJob = '',
    [switch]$EnableHybrid,
    [switch]$PreserveOneToOne,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
if ($FlatEngine -eq 'vtracer' -and ($Mode -ne 'flat-science' -or $EnableHybrid)) {
    throw 'Select -Mode flat-science without -EnableHybrid for the explicit VTracer candidate route.'
}
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
if (-not (Test-Path -LiteralPath $pythonResolver -PathType Leaf)) { throw "Missing required runtime file: $pythonResolver" }
. $pythonResolver
$pythonRuntime = Resolve-FesilentPython
$jobStatePath = ''
$jobLedgerPath = ''
$resultPath = ''
$jobContractInitialized = $false

function Invoke-JobContract([string[]]$ContractArguments) {
    $contractOutput = Invoke-FesilentPython -Runtime $pythonRuntime -Arguments (@('-X', 'utf8', $jobContract) + $ContractArguments)
    if ($LASTEXITCODE -ne 0) { throw "Job contract operation failed: $contractOutput" }
    return (($contractOutput | Select-Object -Last 1) | ConvertFrom-Json)
}
function Advance-Job([string]$Status, [string]$SelectedMode = '', [string]$Detail = '') {
    $arguments = @('advance', '--state', $jobStatePath, '--status', $Status)
    if (-not [string]::IsNullOrWhiteSpace($SelectedMode)) { $arguments += @('--selected-mode', $SelectedMode) }
    if (-not [string]::IsNullOrWhiteSpace($Detail)) { $arguments += @('--detail', $Detail) }
    Invoke-JobContract $arguments | Out-Null
}
function Add-Artifact([string]$Role, [string]$Path, [string]$Producer) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Required artifact is missing: $Path" }
    Invoke-JobContract @('record', '--ledger', $jobLedgerPath, '--role', $Role, '--path', $Path, '--producer', $Producer) | Out-Null
}
function Complete-Job([object]$Result) {
    $json = $Result | ConvertTo-Json -Compress -Depth 20
    [IO.File]::WriteAllText($resultPath, $json + "`n", [Text.UTF8Encoding]::new($false))
    Add-Artifact 'final-result' $resultPath 'run_from_image.ps1'
    Invoke-JobContract @('validate', '--ledger', $jobLedgerPath) | Out-Null
    Advance-Job 'COMPLETED'
    Write-Output $json
}

$allocator = Join-Path $PSScriptRoot 'allocate_shibielujing_name.py'
$prepareReference = Join-Path $PSScriptRoot 'prepare_reference.py'
$routeMode = Join-Path $PSScriptRoot 'route_mode.py'
$channelPlanner = Join-Path $PSScriptRoot 'build_channel_plan.py'
$jobContract = Join-Path $PSScriptRoot 'job_contract.py'
$hybridRunner = Join-Path $PSScriptRoot 'run_hybrid_overlay.ps1'
$differenceLocalizer = Join-Path $PSScriptRoot 'localize_semantic_differences.py'
$qaCompare = Join-Path $PSScriptRoot 'qa_compare.py'
$fontValidator = Join-Path $PSScriptRoot 'validate_text_fonts.py'
$illustratorFontValidator = Join-Path $PSScriptRoot 'validate-illustrator-fonts.ps1'
$flatRunner = Join-Path $PSScriptRoot 'run_cell_lct.ps1'
$vectorizer = Join-Path $PSScriptRoot 'vectorize-local.ps1'
$textMerger = Join-Path $PSScriptRoot 'merge_live_text.py'
$liveTextValidator = Join-Path $PSScriptRoot 'validate_live_text_layer.py'
$referenceRunner = Join-Path $PSScriptRoot 'run_reference_fidelity.ps1'
$nativeCompiler = Join-Path $PSScriptRoot 'compile_native_illustrator_scene.py'
$nativeRunner = Join-Path $PSScriptRoot 'run_native_illustrator.ps1'
$materialSampler = Join-Path $PSScriptRoot 'sample_reference_material.py'
foreach ($required in @($allocator, $prepareReference, $routeMode, $channelPlanner, $jobContract, $hybridRunner, $differenceLocalizer, $qaCompare, $fontValidator, $illustratorFontValidator, $flatRunner, $vectorizer, $textMerger, $liveTextValidator, $referenceRunner, $nativeCompiler, $nativeRunner)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing required runtime file: $required" }
}

try {
    $inputPath = (Resolve-Path -LiteralPath $InputImage).Path
    $nativeScenePath = ''
    $materialPlanPath = ''
    if (-not [string]::IsNullOrWhiteSpace($NativeSceneManifest)) { $nativeScenePath = (Resolve-Path -LiteralPath $NativeSceneManifest).Path }
    if (-not [string]::IsNullOrWhiteSpace($MaterialPlan)) {
        $materialPlanPath = (Resolve-Path -LiteralPath $MaterialPlan).Path
        if ([string]::IsNullOrWhiteSpace($nativeScenePath)) { throw '-MaterialPlan requires -NativeSceneManifest.' }
        if (-not (Test-Path -LiteralPath $materialSampler)) { throw 'Missing material sampler.' }
    }
    if ($Mode -eq 'native-illustrator' -and [string]::IsNullOrWhiteSpace($nativeScenePath)) { throw 'native-illustrator mode requires -NativeSceneManifest.' }
    $outputRootPath = [IO.Path]::GetFullPath($OutputRoot)
    New-Item -ItemType Directory -Force -Path $outputRootPath | Out-Null
    if ([string]::IsNullOrWhiteSpace($ResumeJob)) {
        $baseName = (Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $allocator, '--root', $outputRootPath) | Select-Object -Last 1).Trim()
        if ($baseName -notmatch '^shibielujing\d+$') { throw 'Could not allocate the required output name.' }
        $jobRoot = Join-Path $outputRootPath $baseName
        New-Item -ItemType Directory -Force -Path $jobRoot | Out-Null
    } else {
        $jobRoot = (Resolve-Path -LiteralPath $ResumeJob).Path
        if (-not (Test-Path -LiteralPath $jobRoot -PathType Container)) { throw "Resume job directory is missing: $jobRoot" }
        $baseName = Split-Path -Leaf $jobRoot
        if ($baseName -notmatch '^shibielujing\d+$') { throw 'Resume job directory must use the required shibielujingN name.' }
    }
    $canonicalRoot = Join-Path $jobRoot 'canonical'
    New-Item -ItemType Directory -Force -Path $canonicalRoot | Out-Null
    $jobStatePath = Join-Path $jobRoot "$baseName-job-state.json"
    $jobLedgerPath = Join-Path $jobRoot "$baseName-artifact-ledger.json"
    $resultPath = Join-Path $jobRoot "$baseName-result.json"
    $contractRequestedMode = if ($EnableHybrid) { "$Mode+hybrid" } elseif (-not [string]::IsNullOrWhiteSpace($nativeScenePath)) { "$Mode+native-illustrator" } else { $Mode }
    if ($FlatEngine -eq 'vtracer') { $contractRequestedMode += "+vtracer:$TracePreset" }
    if ($materialPlanPath) {
        $contractRequestedMode += '+material-' + (Get-FileHash -LiteralPath $materialPlanPath -Algorithm SHA256).Hash + '-producer-' + (Get-FileHash -LiteralPath $nativeScenePath -Algorithm SHA256).Hash
    }
    Invoke-JobContract @('init', '--state', $jobStatePath, '--ledger', $jobLedgerPath, '--job-id', $baseName, '--source', $inputPath, '--requested-mode', $contractRequestedMode) | Out-Null
    $jobContractInitialized = $true
    if (-not [string]::IsNullOrWhiteSpace($ResumeJob)) {
        $resumedState = Invoke-JobContract @('resume', '--state', $jobStatePath)
        if ([string]$resumedState.status -eq 'COMPLETED') {
            if (-not (Test-Path -LiteralPath $resultPath -PathType Leaf)) { throw 'Completed job is missing its final result artifact.' }
            Get-Content -Raw -LiteralPath $resultPath -Encoding UTF8
            exit 0
        }
    }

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
$textCoreMask = Join-Path $canonicalRoot 'text-core-mask.png'
$textMask = Join-Path $canonicalRoot 'text-mask.png'
$textKnockoutReport = Join-Path $canonicalRoot 'text-knockout-report.json'
$canonicalTextManifest = Join-Path $canonicalRoot 'text-manifest.json'
$cleanupReport = Join-Path $canonicalRoot 'cleanup-report.json'
$modeReport = Join-Path $jobRoot "$baseName-mode.json"
$fontReport = Join-Path $jobRoot "$baseName-font-report.json"
$illustratorFontReport = Join-Path $jobRoot "$baseName-illustrator-font-report.json"
$channelPlan = Join-Path $jobRoot "$baseName-channel-plan.json"
Advance-Job 'INPUT_PREPARED'
Add-Artifact 'source-image' $inputPath 'user-input'
Add-Artifact 'canonical-canvas' $canonicalCanvas 'prepare_reference.py'
Add-Artifact 'canonical-image' $canonicalPng 'prepare_reference.py'
Add-Artifact 'cleaned-image' $cleanedPng 'prepare_reference.py'
Add-Artifact 'text-core-mask' $textCoreMask 'prepare_reference.py'
Add-Artifact 'text-mask' $textMask 'prepare_reference.py'
Add-Artifact 'text-knockout-report' $textKnockoutReport 'prepare_reference.py'
Add-Artifact 'text-manifest' $canonicalTextManifest 'prepare_reference.py'
Add-Artifact 'cleanup-report' $cleanupReport 'prepare_reference.py'
if (-not [string]::IsNullOrWhiteSpace($nativeScenePath)) { Add-Artifact 'native-illustrator-producer' $nativeScenePath 'user-or-vision-producer' }
if ($materialPlanPath) {
    $materialRoot = Join-Path $jobRoot 'materials'
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $materialSampler, '--canonical', $canonicalPng, '--canvas', $canonicalCanvas, '--text-mask', $textMask, '--producer-manifest', $nativeScenePath, '--plan', $materialPlanPath, '--output-dir', $materialRoot) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Reference material fitting failed; no Illustrator objects were changed.' }
    Add-Artifact 'material-plan' $materialPlanPath 'reviewed-reference-material-plan'
    $nativeScenePath = Join-Path $materialRoot 'producer-materials.json'
    Add-Artifact 'material-producer' $nativeScenePath 'sample_reference_material.py'
    Add-Artifact 'material-fit-report' (Join-Path $materialRoot 'material-fit-report.json') 'sample_reference_material.py'
}
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $routeMode, '--image', $canonicalPng, '--mode', $Mode, '--report', $modeReport) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Mode routing failed.' }
$channelArguments = @('-X', 'utf8', $channelPlanner, '--image', $canonicalPng, '--mode-report', $modeReport, '--text-manifest', $canonicalTextManifest, '--output', $channelPlan)
if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) { $channelArguments += @('--semantic-manifest', (Resolve-Path -LiteralPath $SemanticManifest).Path) }
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $channelArguments | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Component channel routing failed.' }
$channelDocument = Get-Content -Raw -LiteralPath $channelPlan -Encoding UTF8 | ConvertFrom-Json
$selectedMode = [string]$channelDocument.recommended_execution_mode
if ($EnableHybrid -and [bool]$channelDocument.mixed_routing_detected) { $selectedMode = 'hybrid-overlay' }
if (-not [string]::IsNullOrWhiteSpace($nativeScenePath)) { $selectedMode = 'native-illustrator' }
Add-Artifact 'mode-report' $modeReport 'route_mode.py'
Add-Artifact 'channel-plan' $channelPlan 'build_channel_plan.py'
Advance-Job 'ROUTED' $selectedMode
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $fontValidator, '--manifest', $canonicalTextManifest, '--report', $fontReport, '--allow-font-missing') | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Text font or glyph validation failed. See $fontReport" }
Add-Artifact 'font-report' $fontReport 'validate_text_fonts.py'
Advance-Job 'TEXT_VALIDATED'

if ($DryRun) {
    $dryResult = [ordered]@{
        ok = $true; mode = 'dry-run'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
        text_core_mask = $textCoreMask; text_mask = $textMask; text_knockout_report = $textKnockoutReport
        cleanup_report = $cleanupReport; mode_report = $modeReport; channel_plan = $channelPlan
        mixed_routing_detected = [bool]$channelDocument.mixed_routing_detected; hybrid_requested = [bool]$EnableHybrid
        font_report = $fontReport; text_manifest = $canonicalTextManifest; job_state = $jobStatePath; artifact_ledger = $jobLedgerPath
    }
    $dryResult | ConvertTo-Json -Compress -Depth 10
    exit 0
}

& $illustratorFontValidator -Manifest $canonicalTextManifest -Report $illustratorFontReport | Out-Null
Add-Artifact 'illustrator-font-report' $illustratorFontReport 'validate-illustrator-fonts.ps1'
Advance-Job 'RENDERING' $selectedMode

if ($selectedMode -eq 'native-illustrator') {
    if ([string]::IsNullOrWhiteSpace($nativeScenePath)) { throw 'The native Illustrator renderer requires a semantic path producer manifest.' }
    $nativeRoot = Join-Path $jobRoot 'native-illustrator'
    New-Item -ItemType Directory -Force -Path $nativeRoot | Out-Null
    $compileOutput = Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $nativeCompiler, '--producer-manifest', $nativeScenePath, '--text-manifest', $canonicalTextManifest, '--output-dir', $nativeRoot)
    if ($LASTEXITCODE -ne 0) { throw "Native Illustrator scene compilation failed: $compileOutput" }
    $compiledScene = Join-Path $nativeRoot 'illustrator-scene.json'
    $compiledPlan = Join-Path $nativeRoot 'illustrator-playback-plan.json'
    $compileReport = Join-Path $nativeRoot 'illustrator-compile-report.json'
    $sceneDocument = Get-Content -Raw -LiteralPath $compiledScene -Encoding UTF8 | ConvertFrom-Json
    $canvasDocument = Get-Content -Raw -LiteralPath $canonicalCanvas -Encoding UTF8 | ConvertFrom-Json
    $declaredSourceHash = [string]$sceneDocument.source.sha256
    if (-not [string]::IsNullOrWhiteSpace($declaredSourceHash) -and $declaredSourceHash -notin @([string]$canvasDocument.source_sha256, [string]$canvasDocument.canonical_png_sha256)) {
        throw 'Native semantic producer belongs to a different source image.'
    }
    if ([double]$sceneDocument.coordinate_system.width -ne [double]$canvasDocument.width -or [double]$sceneDocument.coordinate_system.height -ne [double]$canvasDocument.height) {
        throw 'Native Illustrator semantic paths must use the exact canonical canvas dimensions.'
    }
    $outputAi = Join-Path $jobRoot "$baseName.ai"
    $qaPng = Join-Path $jobRoot "$baseName.png"
    $nativePlaybackRoot = Join-Path $nativeRoot 'runtime'
    $nativeArguments = @{
        Scene = $compiledScene; PlaybackPlan = $compiledPlan; TextManifest = $canonicalTextManifest
        WorkDir = $nativePlaybackRoot; OutputAi = $outputAi; QaPng = $qaPng; JobId = $baseName
        Placement = $Placement; MaxWidthFraction = $MaxWidthFraction; MaxHeightFraction = $MaxHeightFraction; DelayMs = $(if($PSBoundParameters.ContainsKey('DelayMs')){$DelayMs}else{250})
    }
    if ($PreserveOneToOne) { $nativeArguments.PreserveOneToOne = $true }
    if (-not [string]::IsNullOrWhiteSpace($NativeEditCases)) { $nativeArguments.EditCases = (Resolve-Path -LiteralPath $NativeEditCases).Path }
    $nativeResult = & $nativeRunner @nativeArguments | ConvertFrom-Json
    Advance-Job 'RENDERED' $selectedMode
    Add-Artifact 'native-illustrator-scene' $compiledScene 'compile_native_illustrator_scene.py'
    Add-Artifact 'native-illustrator-playback-plan' $compiledPlan 'compile_native_illustrator_scene.py'
    Add-Artifact 'native-illustrator-compile-report' $compileReport 'compile_native_illustrator_scene.py'
    Add-Artifact 'native-illustrator-playback-state' ([string]$nativeResult.playback_state) 'run_native_illustrator.ps1'
    Add-Artifact 'native-illustrator-audit' ([string]$nativeResult.audit_report) 'native_illustrator_runtime.jsx'
    if ($nativeResult.reopen_qa_report) {
        Add-Artifact 'native-reopen-visual-invariant' ([string]$nativeResult.reopen_qa_report) 'assert_render_equal.py'
        Add-Artifact 'native-reopened-audit' (Join-Path $nativePlaybackRoot 'reopened-native-audit.json') 'native_illustrator_runtime.jsx'
    }
    if ([string]$nativeResult.edit_qa_status -eq 'PASS') {
        Add-Artifact 'native-edit-cases' (Resolve-Path -LiteralPath $NativeEditCases).Path 'reviewed-semantic-edit-cases'
        Add-Artifact 'native-edit-qa' (Join-Path $nativePlaybackRoot 'edit-qa/native-edit-qa.json') 'test-native-illustrator-edits.ps1'
    }
    Add-Artifact 'final-ai' ([string]$nativeResult.ai) 'run_native_illustrator.ps1'
    Add-Artifact 'canonical-qa-render' ([string]$nativeResult.qa_png) 'native_illustrator_runtime.jsx'
    $qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
    $qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', ([string]$nativeResult.qa_png), '--report', $qaReport)
    if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) { $qaArgs += @('--regions', (Resolve-Path -LiteralPath $SemanticManifest).Path) }
    if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) { $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path) }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Native Illustrator canonical QA failed. See $qaReport" }
    Add-Artifact 'qa-report' $qaReport 'qa_compare.py'
    $differencePlan = $null
    if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) {
        $differencePlan = Join-Path $jobRoot "$baseName-correction-plan.json"
        Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $differenceLocalizer, '--reference', $canonicalPng, '--render', ([string]$nativeResult.qa_png), '--regions', (Resolve-Path -LiteralPath $SemanticManifest).Path, '--qa-report', $qaReport, '--output', $differencePlan) | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Native Illustrator semantic difference localization failed.' }
        Add-Artifact 'correction-plan' $differencePlan 'localize_semantic_differences.py'
    }
    Advance-Job 'QA_PASSED' $selectedMode
    $finalResult = [ordered]@{
        ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
        text_manifest = $canonicalTextManifest; text_core_mask = $textCoreMask; text_mask = $textMask; text_knockout_report = $textKnockoutReport
        illustrator_scene = $compiledScene; playback_plan = $compiledPlan; compile_report = $compileReport
        playback_state = $nativeResult.playback_state; native_audit = $nativeResult.audit_report
        ai = $nativeResult.ai; png = $nativeResult.qa_png; qa_report = $qaReport; correction_plan = $differencePlan
        job_state = $jobStatePath; artifact_ledger = $jobLedgerPath; result = $resultPath
    }
    Complete-Job $finalResult
    exit 0
}

if ($selectedMode -eq 'hybrid-overlay') {
    if ([string]::IsNullOrWhiteSpace($SemanticManifest)) { throw 'Hybrid execution requires a target-specific semantic manifest.' }
    if ($Placement -ne 'center') { throw 'Hybrid execution currently requires center placement so both renderer transforms remain identical.' }
    $outputAi = Join-Path $jobRoot "$baseName.ai"
    $qaPng = Join-Path $jobRoot "$baseName.png"
    $targetPreview = Join-Path $jobRoot "$baseName-target-preview.png"
    $hybridArgs = @{
        CleanedImage = $cleanedPng; CanonicalCanvas = $canonicalCanvas; TextManifest = $canonicalTextManifest
        SemanticManifest = (Resolve-Path -LiteralPath $SemanticManifest).Path; ChannelPlan = $channelPlan
        JobRoot = $jobRoot; OutputAi = $outputAi; QaPng = $qaPng; TargetPreview = $targetPreview
        TracingPreset = $TracingPreset; MinBatchSize = $MinBatchSize; MaxBatchSize = $MaxBatchSize
        Colors = $Colors; MinArea = $MinArea; Simplify = $Simplify; MaxWidthFraction = $MaxWidthFraction
        MaxHeightFraction = $MaxHeightFraction; DelayMs = $DelayMs
    }
    if ($PreserveOneToOne) { $hybridArgs.PreserveOneToOne = $true }
    $hybridResult = & $hybridRunner @hybridArgs | ConvertFrom-Json
    $hybridTextCache = Join-Path (Split-Path -Parent ([string]$hybridResult.flat_playback)) 'geometry-cache.json'
    $textLayerReport = Join-Path $jobRoot "$baseName-live-text-report.json"
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $liveTextValidator, '--manifest', $canonicalTextManifest, '--cache', $hybridTextCache, '--report', $textLayerReport) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Hybrid live-text uniqueness gate failed. See $textLayerReport" }
    Advance-Job 'RENDERED' $selectedMode
    Add-Artifact 'final-ai' ([string]$hybridResult.ai) 'run_hybrid_overlay.ps1'
    Add-Artifact 'canonical-qa-render' ([string]$hybridResult.qa_png) 'export_hybrid_qa.ps1'
    Add-Artifact 'hybrid-assets-report' ([string]$hybridResult.hybrid_assets_report) 'prepare_hybrid_assets.py'
    Add-Artifact 'hybrid-qa-export-report' ([string]$hybridResult.hybrid_qa_export_report) 'export_hybrid_qa.ps1'
    Add-Artifact 'live-text-report' $textLayerReport 'validate_live_text_layer.py'
    $qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
    $qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', $qaPng, '--report', $qaReport)
    if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) { $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path) }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Hybrid canonical QA failed. See $qaReport" }
    Add-Artifact 'qa-report' $qaReport 'qa_compare.py'
    $differencePlan = Join-Path $jobRoot "$baseName-correction-plan.json"
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $differenceLocalizer, '--reference', $canonicalPng, '--render', $qaPng, '--regions', (Resolve-Path -LiteralPath $SemanticManifest).Path, '--qa-report', $qaReport, '--output', $differencePlan) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Hybrid semantic difference localization failed.' }
    Add-Artifact 'correction-plan' $differencePlan 'localize_semantic_differences.py'
    Advance-Job 'QA_PASSED' $selectedMode
    $finalResult = [ordered]@{ ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng; channel_plan = $channelPlan
        text_core_mask = $textCoreMask; text_mask = $textMask; text_knockout_report = $textKnockoutReport; live_text_report = $textLayerReport
        hybrid_assets_report = $hybridResult.hybrid_assets_report; correction_plan = $differencePlan
        ai = $hybridResult.ai; png = $hybridResult.qa_png; target_preview = $hybridResult.target_preview; qa_report = $qaReport
        job_state = $jobStatePath; artifact_ledger = $jobLedgerPath; result = $resultPath }
    Complete-Job $finalResult
    exit 0
}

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
    $textLayerReport = Join-Path $jobRoot "$baseName-live-text-report.json"
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $liveTextValidator, '--manifest', $canonicalTextManifest, '--cache', ([string]$referenceResult.native_index), '--report', $textLayerReport) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Reference-fidelity live-text uniqueness gate failed. See $textLayerReport" }
    Advance-Job 'RENDERED' $selectedMode
    Add-Artifact 'final-ai' ([string]$referenceResult.ai) 'run_reference_fidelity.ps1'
    Add-Artifact 'canonical-qa-render' ([string]$referenceResult.qa_png) 'reference_fidelity_runtime.jsx'
    Add-Artifact 'native-cache-ai' ([string]$referenceResult.native_cache_ai) 'reference_fidelity_runtime.jsx'
    Add-Artifact 'native-index' ([string]$referenceResult.native_index) 'reference_fidelity_runtime.jsx'
    Add-Artifact 'semantic-scene' ([string]$referenceResult.semantic_scene) 'build_semantic_scene.py'
    Add-Artifact 'playback-plan' ([string]$referenceResult.playback_plan) 'build_semantic_scene.py'
    Add-Artifact 'live-text-report' $textLayerReport 'validate_live_text_layer.py'
    $qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
    $qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', $qaPng, '--report', $qaReport, '--regions', [string]$referenceResult.semantic_scene)
    if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) {
        $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path)
    }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Reference-fidelity QA failed. See $qaReport" }
    Add-Artifact 'qa-report' $qaReport 'qa_compare.py'
    $differencePlan = Join-Path $jobRoot "$baseName-correction-plan.json"
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $differenceLocalizer, '--reference', $canonicalPng, '--render', $qaPng, '--regions', [string]$referenceResult.semantic_scene, '--qa-report', $qaReport, '--output', $differencePlan) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Semantic difference localization failed.' }
    Add-Artifact 'correction-plan' $differencePlan 'localize_semantic_differences.py'
    Advance-Job 'QA_PASSED' $selectedMode
    $finalResult = [ordered]@{
        ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
        canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
        text_core_mask = $textCoreMask; text_mask = $textMask; text_knockout_report = $textKnockoutReport
        live_text_report = $textLayerReport; cleanup_report = $cleanupReport; mode_report = $modeReport; channel_plan = $channelPlan
        mixed_routing_detected = [bool]$channelDocument.mixed_routing_detected
        font_report = $fontReport; illustrator_font_report = $illustratorFontReport; text_manifest = $canonicalTextManifest
        native_cache_ai = $referenceResult.native_cache_ai; native_index = $referenceResult.native_index
        semantic_scene = $referenceResult.semantic_scene; playback_plan = $referenceResult.playback_plan
        semantic_qa_png = $referenceResult.semantic_qa_png; semantic_edit_qa_png = $referenceResult.semantic_edit_qa_png
        semantic_edit_qa_report = $referenceResult.semantic_edit_qa_report; semantic_edit_object_id = $referenceResult.semantic_edit_object_id
        playback = $referenceResult.playback; ai = $referenceResult.ai; png = $referenceResult.qa_png
        target_preview = $referenceResult.target_preview; qa_report = $qaReport; correction_plan = $differencePlan
        job_state = $jobStatePath; artifact_ledger = $jobLedgerPath; result = $resultPath
    }
    Complete-Job $finalResult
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
& $vectorizer -InputImage $cleanedPng -OutputSvg $rawSvg -PreviewPath $cleanedPreview -ReportPath $vectorReport -ValidationReportPath $vectorValidation -Colors $Colors -MinArea $MinArea -Simplify $Simplify -Engine $FlatEngine -TracePreset $TracePreset -GraphicsOnly | Out-Null
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $textMerger, '--input-svg', $rawSvg, '--text-manifest', $canonicalTextManifest, '--output-svg', $outputSvg) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Live-text merge failed.' }
    $flatArguments = @{
        InputSvg = $outputSvg; WorkDir = $internalRoot; OutputAi = $outputAi; OutputPng = $outputPng
        CanonicalCanvas = $canonicalCanvas; TargetPreview = $targetPreview
        TextManifest = $canonicalTextManifest; LiveTextReport = (Join-Path $jobRoot "$baseName-live-text-report.json")
        Placement = $Placement; MaxWidthFraction = $MaxWidthFraction; MaxHeightFraction = $MaxHeightFraction
    DelayMs = $DelayMs; MinBatchSize = $MinBatchSize; MaxBatchSize = $MaxBatchSize
}
& $flatRunner @flatArguments | Out-Null
$flatGeometryCache = Join-Path $internalRoot 'geometry-cache.json'
$textLayerReport = Join-Path $jobRoot "$baseName-live-text-report.json"
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $liveTextValidator, '--manifest', $canonicalTextManifest, '--cache', $flatGeometryCache, '--report', $textLayerReport) | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Flat-science live-text uniqueness gate failed. See $textLayerReport" }
Advance-Job 'RENDERED' $selectedMode
Add-Artifact 'final-ai' $outputAi 'run_cell_lct.ps1'
Add-Artifact 'canonical-qa-render' $outputPng 'run_cell_lct.ps1'
Add-Artifact 'master-svg' $outputSvg 'merge_live_text.py'
Add-Artifact 'vector-report' $vectorReport 'vectorize_local.py'
Add-Artifact 'vector-validation' $vectorValidation 'validate_vector_svg.py'
Add-Artifact 'live-text-report' $textLayerReport 'validate_live_text_layer.py'
$qaReport = Join-Path $jobRoot "$baseName-qa-report.json"
$qaArgs = @('-X', 'utf8', $qaCompare, '--reference', $canonicalPng, '--render', $outputPng, '--report', $qaReport)
if (-not [string]::IsNullOrWhiteSpace($QaThresholds)) {
    $qaArgs += @('--thresholds', (Resolve-Path -LiteralPath $QaThresholds).Path)
}
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $qaArgs | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Flat-science Canonical QA failed. See $qaReport" }
Add-Artifact 'qa-report' $qaReport 'qa_compare.py'
$differencePlan = $null
if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) {
    $differencePlan = Join-Path $jobRoot "$baseName-correction-plan.json"
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $differenceLocalizer, '--reference', $canonicalPng, '--render', $outputPng, '--regions', (Resolve-Path -LiteralPath $SemanticManifest).Path, '--qa-report', $qaReport, '--output', $differencePlan) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Semantic difference localization failed.' }
    Add-Artifact 'correction-plan' $differencePlan 'localize_semantic_differences.py'
}
Advance-Job 'QA_PASSED' $selectedMode
$finalResult = [ordered]@{
    ok = $true; mode = 'draw'; selected_mode = $selectedMode; base_name = $baseName; job_root = $jobRoot
    canonical_canvas = $canonicalCanvas; canonical_png = $canonicalPng; cleaned_png = $cleanedPng
    text_core_mask = $textCoreMask; text_mask = $textMask; text_knockout_report = $textKnockoutReport
    live_text_report = $textLayerReport; cleanup_report = $cleanupReport; mode_report = $modeReport; channel_plan = $channelPlan
    mixed_routing_detected = [bool]$channelDocument.mixed_routing_detected
    font_report = $fontReport; illustrator_font_report = $illustratorFontReport; text_manifest = $canonicalTextManifest
    svg = $outputSvg; vector_svg = $rawSvg; vector_report = $vectorReport; vector_validation = $vectorValidation
    ai = $outputAi; png = $outputPng; target_preview = $targetPreview; qa_report = $qaReport; correction_plan = $differencePlan; work_dir = $internalRoot
    job_state = $jobStatePath; artifact_ledger = $jobLedgerPath; result = $resultPath
}
Complete-Job $finalResult
} catch {
    $failureMessage = $_.Exception.Message
    if ($jobContractInitialized -and -not [string]::IsNullOrWhiteSpace($jobStatePath) -and (Test-Path -LiteralPath $jobStatePath -PathType Leaf)) {
        try { Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $jobContract, 'fail', '--state', $jobStatePath, '--reason', $failureMessage) | Out-Null } catch {}
    }
    throw
}
