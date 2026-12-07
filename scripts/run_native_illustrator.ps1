#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Scene,
    [Parameter(Mandatory = $true)][string]$PlaybackPlan,
    [Parameter(Mandatory = $true)][string]$TextManifest,
    [Parameter(Mandatory = $true)][string]$WorkDir,
    [Parameter(Mandatory = $true)][string]$OutputAi,
    [Parameter(Mandatory = $true)][string]$QaPng,
    [string]$JobId = '',
    [string]$TargetDocumentName = '',
    [string]$EditCases = '',
    [ValidateSet('center', 'top-center', 'left-center', 'bottom-center', 'bottom-right', 'top-right', 'bottom-left', 'top-left')]
    [string]$Placement = 'center',
    [ValidateRange(0.01, 1.0)][double]$MaxWidthFraction = 0.92,
    [ValidateRange(0.01, 1.0)][double]$MaxHeightFraction = 0.94,
    [ValidateRange(0, 1000)][int]$DelayMs = 250,
    [switch]$PreserveOneToOne,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$pythonRuntime = Resolve-FesilentPython
$scenePath = (Resolve-Path -LiteralPath $Scene).Path
$planPath = (Resolve-Path -LiteralPath $PlaybackPlan).Path
$textManifestPath = (Resolve-Path -LiteralPath $TextManifest).Path
$runtimePath = Join-Path $PSScriptRoot 'native_illustrator_runtime.jsx'
$resolverPath = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
foreach ($required in @($runtimePath, $resolverPath)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing native Illustrator runtime file: $required" }
}
$sceneDocument = Get-Content -Raw -LiteralPath $scenePath -Encoding UTF8 | ConvertFrom-Json
$planDocument = Get-Content -Raw -LiteralPath $planPath -Encoding UTF8 | ConvertFrom-Json
if ([string]$sceneDocument.schema_version -ne 'native-illustrator-scene-1.0') { throw 'Unsupported native Illustrator scene schema.' }
if ([string]$planDocument.schema_version -ne 'native-illustrator-playback-1.0') { throw 'Unsupported native Illustrator playback schema.' }
if ([string]$sceneDocument.scene_hash -ne [string]$planDocument.scene_hash) { throw 'Native Illustrator scene and playback plan do not match.' }
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'validate_native_playback.py'), '--scene', $scenePath, '--plan', $planPath) | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Native scene/playback preflight failed before Illustrator execution.' }
$workPath = [IO.Path]::GetFullPath($WorkDir); New-Item -ItemType Directory -Force -Path $workPath | Out-Null
$outputAiPath = [IO.Path]::GetFullPath($OutputAi); $qaPngPath = [IO.Path]::GetFullPath($QaPng)
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $outputAiPath) | Out-Null
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $qaPngPath) | Out-Null
$statePath = Join-Path $workPath 'native-illustrator-state.json'
$auditReportPath = Join-Path $workPath 'native-illustrator-audit.json'
$runtimeHash = (Get-FileHash -LiteralPath $runtimePath -Algorithm SHA256).Hash
$planHash = (Get-FileHash -LiteralPath $planPath -Algorithm SHA256).Hash
$textHash = (Get-FileHash -LiteralPath $textManifestPath -Algorithm SHA256).Hash
$jobId = if ([string]::IsNullOrWhiteSpace($JobId)) { [string]$sceneDocument.scene_id } else { $JobId }
$rootName = 'FESILENT_NATIVE_ILLUSTRATOR_JOB_' + ($jobId -replace '[^A-Za-z0-9_.:-]', '_')

function Write-AtomicJson([string]$Path, [object]$Value) {
    $temporary = Join-Path (Split-Path -Parent $Path) ('.' + [IO.Path]::GetFileName($Path) + '.' + [Guid]::NewGuid().ToString('N') + '.tmp')
    $json = $Value | ConvertTo-Json -Depth 40
    [IO.File]::WriteAllText($temporary, $json + "`n", [Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temporary -Destination $Path -Force
}
function ConvertTo-NativeJsJson([object]$Value) {
    return ($Value | ConvertTo-Json -Compress -Depth 40).Replace([string][char]0x2028, '\u2028').Replace([string][char]0x2029, '\u2029')
}
function Invoke-NativeRuntime([object]$Illustrator, [object]$Configuration) {
    $bootstrap = 'var FESILENT_NATIVE_ILLUSTRATOR_CONFIG = ' + (ConvertTo-NativeJsJson $Configuration) + ";`n" + $script:runtimeSource
    return [string]$Illustrator.DoJavaScript($bootstrap)
}
function Get-PlacementTransform([double[]]$Rect, [double]$Width, [double]$Height) {
    $left = $Rect[0]; $top = $Rect[1]; $right = $Rect[2]; $bottom = $Rect[3]
    $availableWidth = [Math]::Abs($right - $left); $availableHeight = [Math]::Abs($top - $bottom)
    $scale = if ($PreserveOneToOne) { 1.0 } else { [Math]::Min(($availableWidth * $MaxWidthFraction) / $Width, ($availableHeight * $MaxHeightFraction) / $Height) }
    if ($scale -le 0) { throw 'Could not calculate a positive native Illustrator placement scale.' }
    $drawWidth = $Width * $scale; $drawHeight = $Height * $scale
    $originLeft = $left + ($availableWidth - $drawWidth) / 2; $originTop = $top - ($availableHeight - $drawHeight) / 2
    if ($Placement -like '*left*') { $originLeft = $left }
    elseif ($Placement -like '*right*') { $originLeft = $right - $drawWidth }
    if ($Placement -like 'top*') { $originTop = $top }
    elseif ($Placement -like 'bottom*') { $originTop = $bottom + $drawHeight }
    return [ordered]@{ scale = $scale; origin_left = $originLeft; origin_top = $originTop }
}

if ($DryRun) {
    [ordered]@{ ok = $true; mode = 'native-illustrator-dry-run'; scene = $scenePath; plan = $planPath; actions = @($planDocument.actions).Count; illustrator_untouched = $true } | ConvertTo-Json -Compress
    exit 0
}

. $resolverPath
$runtimeSource = Get-Content -Raw -LiteralPath $runtimePath -Encoding UTF8
$illustrator = $null
try {
    $illustratorRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
    if ($null -eq $illustratorRuntime) { throw 'Open a supported Illustrator version and the target document before native drawing.' }
    $illustrator = New-Object -ComObject $illustratorRuntime.ProgId
    if ($illustrator.Documents.Count -lt 1) { throw 'Illustrator has no open target document.' }
    $target = $null
    if ([string]::IsNullOrWhiteSpace($TargetDocumentName)) { $target = $illustrator.ActiveDocument; $resolvedTargetName = [string]$target.Name }
    else {
        $resolvedTargetName = $TargetDocumentName; $found = $false
        for ($index = 1; $index -le $illustrator.Documents.Count; $index++) {
            $candidate = $illustrator.Documents.Item($index)
            if ([string]$candidate.Name -eq $resolvedTargetName) { $found = $true; $target = $candidate; break }
        }
        if (-not $found) { throw "Target Illustrator document is not open: $resolvedTargetName" }
    }
    $artboardIndex = [int]$target.Artboards.GetActiveArtboardIndex()
    $sameNameCount = 0
    for ($di = 1; $di -le $illustrator.Documents.Count; $di++) {
        $docName = [string]$illustrator.Documents.Item($di).Name
        if ($docName -eq $resolvedTargetName) { $sameNameCount++ }
        if ($docName -eq [IO.Path]::GetFileName($outputAiPath) -and $docName -ne $resolvedTargetName) { throw 'Output AI basename is already open in another document. Choose a unique output basename.' }
    }
    if ($sameNameCount -ne 1) { throw 'Target document name is ambiguous; use a uniquely named target.' }
    $rect = @($target.Artboards.Item($artboardIndex + 1).ArtboardRect | ForEach-Object { [double]$_ })
    $canvasWidth = [double]$sceneDocument.coordinate_system.width; $canvasHeight = [double]$sceneDocument.coordinate_system.height
    $transform = Get-PlacementTransform -Rect $rect -Width $canvasWidth -Height $canvasHeight
    if (Test-Path -LiteralPath $statePath -PathType Leaf) {
        $state = Get-Content -Raw -LiteralPath $statePath -Encoding UTF8 | ConvertFrom-Json
        if ([string]$state.runtime_sha256 -ne $runtimeHash) { throw 'Runtime changed or legacy resume state: use a fresh job/document, preserving the previous attempt.' }
        if ([string]$state.plan_sha256 -ne $planHash -or [string]$state.text_sha256 -ne $textHash) { throw 'Playback plan or text changed: use a fresh job; completed action IDs cannot be reused.' }
        if ([string]$state.status -eq 'GROUPING_FAILED') { throw 'Grouping invariant previously failed. Use a reviewed scene and fresh job/document; do not bless the mutated grouping by retrying.' }
        if ([string]$state.scene_hash -ne [string]$sceneDocument.scene_hash) { throw 'Resume state belongs to another native Illustrator scene.' }
        if ([string]$state.target_document_name -ne $resolvedTargetName) { throw 'Resume target document identity changed.' }
        if ([int]$state.artboard_index -ne $artboardIndex -or (@($state.artboard_rect) -join '|') -ne ($rect -join '|')) { throw 'Target artboard changed after native Illustrator playback began.' }
        $transform = $state.transform
    } else {
        $state = [ordered]@{
            schema_version = 'native-illustrator-state-1.0'; scene_hash = [string]$sceneDocument.scene_hash; runtime_sha256 = $runtimeHash
            plan_sha256 = $planHash; text_sha256 = $textHash
            target_document_name = $resolvedTargetName; artboard_index = $artboardIndex; artboard_rect = $rect
            transform = $transform; completed_actions = @(); attempts = @{}; last_error = $null; status = 'RENDERING'
        }
        Write-AtomicJson $statePath $state
    }
    $attribution = [ordered]@{ left = $rect[2] - 100; top = $rect[3] + 14 }
    $state.status = 'RENDERING'
    $baseConfig = [ordered]@{
        jobId = $jobId; targetDocumentName = $resolvedTargetName; rootName = $rootName
        scenePath = ($scenePath -replace '\\', '/'); planPath = ($planPath -replace '\\', '/')
        textManifestPath = ($textManifestPath -replace '\\', '/'); auditReportPath = ($auditReportPath -replace '\\', '/')
        transform = $transform; attribution = $attribution; canvas = [ordered]@{ width = $canvasWidth; height = $canvasHeight }
    }
    foreach ($action in @($planDocument.actions)) {
        $actionId = [string]$action.id
        if (@($state.completed_actions) -contains $actionId) { continue }
        if (-not $state.attempts.PSObject.Properties[$actionId]) { Add-Member -InputObject $state.attempts -NotePropertyName $actionId -NotePropertyValue 0 }
        $state.attempts.$actionId = [int]$state.attempts.$actionId + 1
        try {
            $grouping = [string]$action.action -eq 'group-safe-contiguous'
            if ($grouping) {
                $beforeConfig = [ordered]@{}; foreach ($property in $baseConfig.GetEnumerator()) { $beforeConfig[$property.Key] = $property.Value }
                $beforeConfig.operation = 'qa-export'
                $beforeConfig.qaPngPath = Join-Path $workPath ($actionId + '-before.png')
                $beforeResponse = Invoke-NativeRuntime $illustrator $beforeConfig
                if (-not $beforeResponse.StartsWith('OK|')) { throw $beforeResponse }
            }
            $configuration = [ordered]@{}; foreach ($property in $baseConfig.GetEnumerator()) { $configuration[$property.Key] = $property.Value }
            $configuration.operation = 'action'; $configuration.actionId = $actionId
            $response = Invoke-NativeRuntime $illustrator $configuration
            if (-not $response.StartsWith('OK|')) { throw "Native Illustrator action failed: $response" }
            if ($grouping) {
                $afterConfig = [ordered]@{}; foreach ($property in $beforeConfig.GetEnumerator()) { $afterConfig[$property.Key] = $property.Value }
                $afterConfig.qaPngPath = Join-Path $workPath ($actionId + '-after.png')
                $afterResponse = Invoke-NativeRuntime $illustrator $afterConfig
                if (-not $afterResponse.StartsWith('OK|')) { throw $afterResponse }
                Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'assert_render_equal.py'), '--before', $beforeConfig.qaPngPath, '--after', $afterConfig.qaPngPath, '--report', (Join-Path $workPath ($actionId + '-visual-invariant.json'))) | Out-Null
                if ($LASTEXITCODE -ne 0) { throw 'Physical grouping changed canonical rendering. Do not resume this group; review scene ordering first.' }
            }
            $state.completed_actions = @($state.completed_actions) + $actionId; $state.last_error = $null; Write-AtomicJson $statePath $state
            if ($DelayMs -gt 0) { Start-Sleep -Milliseconds $DelayMs }
        } catch {
            $state.last_error = $_.Exception.Message; $state.status = if ($grouping) { 'GROUPING_FAILED' } else { 'FAILED' }; Write-AtomicJson $statePath $state; throw
        }
    }
    $saveConfig = [ordered]@{}; foreach ($property in $baseConfig.GetEnumerator()) { $saveConfig[$property.Key] = $property.Value }
    $saveConfig.operation = 'save'; $saveConfig.outputAiPath = ($outputAiPath -replace '\\', '/')
    $qaConfig = [ordered]@{}; foreach ($property in $baseConfig.GetEnumerator()) { $qaConfig[$property.Key] = $property.Value }
    $qaConfig.operation = 'qa-export'; $qaConfig.qaPngPath = ($qaPngPath -replace '\\', '/')
    $qaResponse = Invoke-NativeRuntime $illustrator $qaConfig
    if (-not $qaResponse.StartsWith('OK|')) { throw "Native Illustrator canonical QA export failed: $qaResponse" }
    # SaveAs changes Document.name. Export the actual bound target before that
    # rename, then record the new identity for an idempotent completed-job resume.
    $saveResponse = Invoke-NativeRuntime $illustrator $saveConfig
    if (-not $saveResponse.StartsWith('OK|')) { throw "Native Illustrator save failed: $saveResponse" }
    $state.target_document_name = [IO.Path]::GetFileName($outputAiPath)
    Write-AtomicJson $statePath $state
    $reopenQaReport = $null
    if ($sceneDocument.occlusions -or @($sceneDocument.objects | Where-Object { $_.provenance.method -eq 'parametric-projection' }).Count -gt 0) {
        # Reopen a uniquely named copy so an open user document is never closed or edited.
        $savedCopy = Join-Path $workPath ('reopen-' + [Guid]::NewGuid().ToString('N') + '.ai')
        Copy-Item -LiteralPath $outputAiPath -Destination $savedCopy
        $qaConfig.savedCopyPath = $savedCopy
        $qaConfig.auditReportPath = Join-Path $workPath 'reopened-native-audit.json'
        $qaConfig.qaPngPath = Join-Path $workPath 'reopened.png'
        $reopened = Invoke-NativeRuntime $illustrator $qaConfig
        if (-not $reopened.StartsWith('OK|')) { throw "Native Illustrator saved copy audit failed: $reopened" }
        $reopenQaReport = Join-Path $workPath 'reopen-visual-invariant.json'
        Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'assert_render_equal.py'), '--before', $qaPngPath, '--after', $qaConfig.qaPngPath, '--report', $reopenQaReport) | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'Saving and reopening changed the canonical rendering.' }
    }
    $editQaStatus = 'NOT_RUN'
    if (-not [string]::IsNullOrWhiteSpace($EditCases)) {
        & (Join-Path $PSScriptRoot 'test-native-illustrator-edits.ps1') -Scene $scenePath -PlaybackPlan $planPath -TextManifest $textManifestPath -PlaybackState $statePath -TargetDocumentName $state.target_document_name -JobId $jobId -EditCases $EditCases -OutputDir (Join-Path $workPath 'edit-qa') | Out-Null
        $editQaStatus = 'PASS'
    }
    if (-not (Test-Path -LiteralPath $outputAiPath -PathType Leaf) -or -not (Test-Path -LiteralPath $qaPngPath -PathType Leaf) -or -not (Test-Path -LiteralPath $auditReportPath -PathType Leaf)) { throw 'Native Illustrator runtime did not produce all required artifacts.' }
    $state.status = 'COMPLETED'; $state.last_error = $null; Write-AtomicJson $statePath $state
    [ordered]@{ ok = $true; mode = 'native-illustrator'; ai = $outputAiPath; qa_png = $qaPngPath; scene = $scenePath; playback_plan = $planPath; playback_state = $statePath; audit_report = $auditReportPath; edit_qa_status = $editQaStatus; reopen_qa_report = $reopenQaReport; illustrator_window_untouched = $true } | ConvertTo-Json -Compress
} catch {
    if ($null -ne $state) {
        if ([string]$state.status -ne 'GROUPING_FAILED') { $state.status = 'FAILED' }
        $state.last_error = $_.Exception.Message
        Write-AtomicJson $statePath $state
    }
    throw
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}
