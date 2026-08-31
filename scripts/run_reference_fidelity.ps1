#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$CleanedImage,

    [Parameter(Mandatory = $true)]
    [string]$CanonicalCanvas,

    [Parameter(Mandatory = $true)]
    [string]$TextManifest,

    [Parameter(Mandatory = $true)]
    [string]$JobRoot,

    [string]$SemanticManifest = '',

    [string]$OutputAi,
    [string]$QaPng,
    [string]$TargetPreview,
    [string]$TracingPreset = '',
    [string]$TargetDocumentName = '',

    [ValidateRange(1, 50)]
    [int]$BatchSize = 20,

    [ValidateRange(0.01, 1.0)]
    [double]$MaxWidthFraction = 0.92,

    [ValidateRange(0.01, 1.0)]
    [double]$MaxHeightFraction = 0.94,

    [ValidateRange(0, 5000)]
    [int]$DelayMs = 0,

    [switch]$PreserveOneToOne
)

$ErrorActionPreference = 'Stop'
$runtimeResolver = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
$runtimePath = Join-Path $PSScriptRoot 'reference_fidelity_runtime.jsx'
$sceneBuilder = Join-Path $PSScriptRoot 'build_semantic_scene.py'
$qaCompare = Join-Path $PSScriptRoot 'qa_compare.py'
$semanticQaGate = Join-Path $PSScriptRoot 'apply_semantic_qa.py'
$semanticEditQa = Join-Path $PSScriptRoot 'semantic_edit_qa.py'
$liveTextValidator = Join-Path $PSScriptRoot 'validate_live_text_layer.py'
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
foreach ($required in @($runtimeResolver, $runtimePath, $sceneBuilder, $qaCompare, $semanticQaGate, $semanticEditQa, $liveTextValidator, $pythonResolver)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing runtime file: $required" }
}
. $runtimeResolver
. $pythonResolver
$pythonRuntime = Resolve-FesilentPython

$cleanedPath = (Resolve-Path -LiteralPath $CleanedImage).Path
$canvasPath = (Resolve-Path -LiteralPath $CanonicalCanvas).Path
$manifestPath = (Resolve-Path -LiteralPath $TextManifest).Path
$jobPath = [IO.Path]::GetFullPath($JobRoot)
New-Item -ItemType Directory -Force -Path $jobPath | Out-Null
$stem = Split-Path -Leaf $jobPath
if ([string]::IsNullOrWhiteSpace($OutputAi)) { $OutputAi = Join-Path $jobPath "$stem.ai" }
if ([string]::IsNullOrWhiteSpace($QaPng)) { $QaPng = Join-Path $jobPath "$stem-qa.png" }
if ([string]::IsNullOrWhiteSpace($TargetPreview)) { $TargetPreview = Join-Path $jobPath "$stem-target-preview.png" }
$OutputAi = [IO.Path]::GetFullPath($OutputAi)
$QaPng = [IO.Path]::GetFullPath($QaPng)
$TargetPreview = [IO.Path]::GetFullPath($TargetPreview)
$nativeCache = Join-Path $jobPath "$stem-native-cache.ai"
$nativeIndex = Join-Path $jobPath "$stem-native-index.json"
$playback = Join-Path $jobPath "$stem-native-playback.json"
$semanticScene = Join-Path $jobPath "$stem-semantic-scene.json"
$playbackPlan = Join-Path $jobPath "$stem-playback-plan.json"
$semanticQaPng = Join-Path $jobPath "$stem-semantic-qa.png"
$semanticQaReport = Join-Path $jobPath "$stem-semantic-qa-report.json"
$semanticEditQaPng = Join-Path $jobPath "$stem-semantic-edit-qa.png"
$semanticEditQaReport = Join-Path $jobPath "$stem-semantic-edit-qa-report.json"
$liveTextReport = Join-Path $jobPath "$stem-live-text-report.json"
$resultJson = Join-Path $jobPath "$stem-reference-result.json"
$semanticManifestPath = ''
if (-not [string]::IsNullOrWhiteSpace($SemanticManifest)) { $semanticManifestPath = (Resolve-Path -LiteralPath $SemanticManifest).Path }

$resolvedRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
if ($null -eq $resolvedRuntime) { throw 'Illustrator 2026 or the validated 2023 fallback must already be open.' }
$illustrator = $null
try {
    $illustrator = New-Object -ComObject $resolvedRuntime.ProgId
    if ($illustrator.Documents.Count -lt 1) { throw 'An open Illustrator target document is required.' }
    if ([string]::IsNullOrWhiteSpace($TargetDocumentName)) {
        $targetDocumentName = [string]$illustrator.ActiveDocument.Name
    } else {
        $matchingDocumentName = $null; $matchingDocumentCount = 0
        for ($documentIndex = 1; $documentIndex -le $illustrator.Documents.Count; $documentIndex++) {
            $candidateName = [string]$illustrator.Documents.Item($documentIndex).Name
            if ($candidateName -eq $TargetDocumentName) { $matchingDocumentName = $candidateName; $matchingDocumentCount++ }
        }
        if ($matchingDocumentCount -ne 1) { throw "TARGET_DOCUMENT_IDENTITY_ERROR|Expected exactly one open document named $TargetDocumentName." }
        $targetDocumentName = $matchingDocumentName
    }
    $jobId = ($stem -replace '[^A-Za-z0-9_-]', '_')
    $highFidelityZh = -join ([char[]](0x9AD8, 0x4FDD, 0x771F, 0x5EA6, 0x7167, 0x7247))
    $highColorZh = '[' + (-join ([char[]](0x9AD8, 0x8272))) + ']'
    $attributionZh = -join ([char[]](0x5C0F, 0x7EA2, 0x4E66, 0xFF1A, 0x8D39, 0x601D, 0x91CF))
    $configuration = [ordered]@{
        operation = 'build-cache'
        cleanedImage = ($cleanedPath -replace '\\', '/')
        canonicalCanvas = ($canvasPath -replace '\\', '/')
        textManifest = ($manifestPath -replace '\\', '/')
        nativeCacheAi = ($nativeCache -replace '\\', '/')
        nativeIndex = ($nativeIndex -replace '\\', '/')
        playback = ($playback -replace '\\', '/')
        semanticScene = ($semanticScene -replace '\\', '/')
        playbackPlan = ($playbackPlan -replace '\\', '/')
        semanticQaPng = ($semanticQaPng -replace '\\', '/')
        semanticEditQaPng = ($semanticEditQaPng -replace '\\', '/')
        outputAi = ($OutputAi -replace '\\', '/')
        qaPng = ($QaPng -replace '\\', '/')
        targetPreview = ($TargetPreview -replace '\\', '/')
        resultJson = ($resultJson -replace '\\', '/')
        targetDocumentName = $targetDocumentName
        tracingPreset = $TracingPreset
        tracingPresetCandidates = @($highFidelityZh, $highColorZh, 'High Fidelity Photo', 'High Color', 'High Fidelity Photo (Enhanced)')
        cacheRootName = "FESILENT_NATIVE_CACHE_$jobId"
        targetRootName = "FESILENT_REFERENCE_JOB_$jobId"
        contentGroupName = "FESILENT_REFERENCE_CONTENT_$jobId"
        attributionGroupName = "FESILENT_ATTRIBUTION_GROUP_$jobId"
        attributionObjectName = "FESILENT_ATTRIBUTION_$jobId"
        attributionText = $attributionZh
        attributionColor = '#666666'
        batchSize = $BatchSize
        maxWidthFraction = $MaxWidthFraction
        maxHeightFraction = $MaxHeightFraction
        delayMs = $DelayMs
        preserveOneToOne = [bool]$PreserveOneToOne
    }
    $runtimeJson = (($runtimePath -replace '\\', '/') | ConvertTo-Json -Compress)
    function Invoke-ReferenceRuntime([string]$Operation) {
        $configuration.operation = $Operation
        $configJson = $configuration | ConvertTo-Json -Compress -Depth 8
        $configJson = [regex]::Replace($configJson, '[^\u0000-\u007F]', {
            param($match)
            return ('\u{0:x4}' -f [int][char]$match.Value)
        })
        $bootstrap = "var FESILENT_REFERENCE_CONFIG = $configJson; String(`$`.evalFile(new File($runtimeJson)));"
        $runtimeResult = [string]$illustrator.DoJavaScript($bootstrap)
        if (-not $runtimeResult.StartsWith('OK|')) { throw "Reference-fidelity $Operation failed: $runtimeResult" }
        return $runtimeResult
    }

    $cacheParts = @(@($nativeCache, $nativeIndex, $QaPng) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf })
    if ($cacheParts.Count -notin @(0, 3)) { throw 'Native cache is incomplete; use a new job directory.' }
    if ($cacheParts.Count -eq 0) { Invoke-ReferenceRuntime 'build-cache' | Out-Null }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @(
        '-X', 'utf8', $liveTextValidator, '--manifest', $manifestPath,
        '--cache', $nativeIndex, '--report', $liveTextReport
    ) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Native live-text uniqueness gate failed before playback. See $liveTextReport" }
    $nativeIndexHeader = Get-Content -Raw -LiteralPath $nativeIndex -Encoding UTF8 | ConvertFrom-Json
    if ([string]$nativeIndexHeader.schema_version -ne '2.0' -or @($nativeIndexHeader.transfer_batches).Count -lt 1) {
        throw 'Native cache predates semantic render-node separation; use a new job directory.'
    }
    if (Test-Path -LiteralPath $playback -PathType Leaf) {
        $playbackHeader = Get-Content -Raw -LiteralPath $playback -Encoding UTF8 | ConvertFrom-Json
        if ([string]$playbackHeader.schema_version -ne '2.0') { throw 'Playback state predates semantic batch separation; use a new job directory.' }
    }
    $sceneArgs = @('-X', 'utf8', $sceneBuilder, '--native-index', $nativeIndex, '--canonical-canvas', $canvasPath, '--scene', $semanticScene, '--playback-plan', $playbackPlan, '--batch-size', $BatchSize)
    if (-not [string]::IsNullOrWhiteSpace($semanticManifestPath)) { $sceneArgs += @('--semantic-manifest', $semanticManifestPath) }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $sceneArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Semantic scene construction failed.' }
    Invoke-ReferenceRuntime 'semantic-qa' | Out-Null
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $qaCompare, '--reference', $QaPng, '--render', $semanticQaPng, '--report', $semanticQaReport, '--regions', $semanticScene) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Semantic grouping comparison could not be measured.' }
    Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @('-X', 'utf8', $semanticQaGate, '--scene', $semanticScene, '--qa-report', $semanticQaReport) | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Semantic grouping safety gate failed.' }
    $sceneDocument = Get-Content -Raw -LiteralPath $semanticScene -Encoding UTF8 | ConvertFrom-Json
    $memberIds = @{}
    foreach ($membership in @($sceneDocument.memberships)) { $memberIds[[string]$membership.semantic_object_id] = $true }
    $semanticEditCandidate = @($sceneDocument.objects | Where-Object {
        $id = [string]$_.id
        $bbox = @($_.bbox)
        $id -notin @('figure', 'editable_text', 'shared_elements', 'uncertain') -and
        [string]$_.type -ne 'panel' -and $memberIds.ContainsKey($id) -and
        $bbox.Count -eq 4 -and [double]$bbox[2] -gt 0 -and [double]$bbox[3] -gt 0
    } | Sort-Object { -([double]$_.bbox[2] * [double]$_.bbox[3]) } | Select-Object -First 1)
    $semanticEditObjectId = ''
    if ($semanticEditCandidate.Count -gt 0) {
        $semanticEditObjectId = [string]$semanticEditCandidate[0].id
        $configuration.semanticEditObjectId = $semanticEditObjectId
        Invoke-ReferenceRuntime 'semantic-edit-qa' | Out-Null
        Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @(
            '-X', 'utf8', $semanticEditQa, '--baseline', $semanticQaPng, '--edited', $semanticEditQaPng,
            '--scene', $semanticScene, '--semantic-object-id', $semanticEditObjectId, '--report', $semanticEditQaReport
        ) | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Semantic edit behavior QA failed for $semanticEditObjectId. See $semanticEditQaReport" }
    } else {
        [ordered]@{
            schema_version = '1.0'; status = 'SKIP'; reason = 'No non-system semantic object with a positive bbox and native membership was available.'
        } | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $semanticEditQaReport -Encoding UTF8
    }
    Invoke-ReferenceRuntime 'playback' | Out-Null
    foreach ($expected in @($nativeCache, $nativeIndex, $semanticScene, $playbackPlan, $semanticQaPng, $semanticQaReport, $semanticEditQaReport, $playback, $OutputAi, $QaPng, $resultJson)) {
        if (-not (Test-Path -LiteralPath $expected -PathType Leaf)) { throw "Reference-fidelity output is missing: $expected" }
    }
    $result = Get-Content -Raw -LiteralPath $resultJson -Encoding UTF8 | ConvertFrom-Json
    $result | Add-Member -NotePropertyName semantic_edit_qa_png -NotePropertyValue $(if (Test-Path -LiteralPath $semanticEditQaPng) { $semanticEditQaPng } else { $null }) -Force
    $result | Add-Member -NotePropertyName semantic_edit_qa_report -NotePropertyValue $semanticEditQaReport -Force
    $result | Add-Member -NotePropertyName semantic_edit_object_id -NotePropertyValue $semanticEditObjectId -Force
    $result | Add-Member -NotePropertyName live_text_report -NotePropertyValue $liveTextReport -Force
    $result | ConvertTo-Json -Compress -Depth 8
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}
