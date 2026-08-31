param(
    [Parameter(Mandatory = $true)]
    [string]$InputSvg,
    [Parameter(Mandatory = $true)]
    [string]$WorkDir,
    [string]$OutputAi,
    [string]$OutputPng,
    [string]$CanonicalCanvas = '',
    [string]$TargetPreview = '',
    [string]$TextManifest = '',
    [string]$LiveTextReport = '',
    [ValidateRange(1, 50)]
    [int]$MinBatchSize = 20,
    [ValidateRange(1, 50)]
    [int]$MaxBatchSize = 50,
    [ValidateRange(20, 100000)]
    [int]$ComplexPointThreshold = 320,
    [ValidateRange(100, 100000)]
    [int]$MaxBatchPoints = 2200,
    [ValidateRange(0, 1000)]
    [int]$DelayMs = 0,
    [string]$TargetLayerName = '',
    [ValidateSet('center', 'top-center', 'left-center', 'bottom-center', 'bottom-right', 'top-right', 'bottom-left', 'top-left')]
    [string]$Placement = 'center',
    [ValidateRange(0.01, 1.0)]
    [double]$MaxWidthFraction = 0.72,
    [ValidateRange(0.01, 1.0)]
    [double]$MaxHeightFraction = 0.78,
    [ValidateRange(5, 3600)]
    [int]$CheckpointSeconds = 30,
    [ValidateRange(1, 50)]
    [int]$InSessionRetryLimit = 12,
    [string]$TargetDocumentName = '',
    [switch]$SkipAttribution,
    [switch]$PreserveOneToOne,
    [switch]$DryRun,
    [switch]$QuietExistingGroups
)

$ErrorActionPreference = 'Stop'
if ($MinBatchSize -gt $MaxBatchSize) { throw 'MinBatchSize must not exceed MaxBatchSize.' }

$inputPath = (Resolve-Path -LiteralPath $InputSvg).Path
$workPath = [IO.Path]::GetFullPath($WorkDir)
New-Item -ItemType Directory -Force -Path $workPath | Out-Null
$stem = [IO.Path]::GetFileNameWithoutExtension($inputPath)
if ([string]::IsNullOrWhiteSpace($OutputAi)) {
    $OutputAi = Join-Path ([IO.Path]::GetDirectoryName($inputPath)) "${stem}.ai"
}
if ([string]::IsNullOrWhiteSpace($OutputPng)) {
    $OutputPng = Join-Path ([IO.Path]::GetDirectoryName($inputPath)) "${stem}.png"
}
$OutputAi = [IO.Path]::GetFullPath($OutputAi)
$OutputPng = [IO.Path]::GetFullPath($OutputPng)
if (-not [string]::IsNullOrWhiteSpace($CanonicalCanvas)) {
    $CanonicalCanvas = (Resolve-Path -LiteralPath $CanonicalCanvas).Path
    if ([string]::IsNullOrWhiteSpace($TargetPreview)) {
        $TargetPreview = Join-Path ([IO.Path]::GetDirectoryName($OutputPng)) "${stem}-target-preview.png"
    }
    $TargetPreview = [IO.Path]::GetFullPath($TargetPreview)
}
foreach ($outputPath in @($OutputAi, $OutputPng, $TargetPreview) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) }) {
    $directory = [IO.Path]::GetDirectoryName($outputPath)
    if (-not [string]::IsNullOrWhiteSpace($directory)) {
        New-Item -ItemType Directory -Force -Path $directory | Out-Null
    }
}

$existingCachePath = Join-Path $workPath 'geometry-cache.json'
if (Test-Path -LiteralPath $existingCachePath -PathType Leaf) {
    $existingCacheHeader = Get-Content -LiteralPath $existingCachePath -Raw -Encoding UTF8 | ConvertFrom-Json
    $jobSeed = [string]$existingCacheHeader.job_id
} else {
    # The sequential user-facing stem is globally unique. The work-directory
    # leaf is often the shared name "cached-playback" and must never identify
    # an Illustrator root group across separate drawing jobs.
    $jobSeed = $stem
}
$jobId = ($jobSeed -replace '[^A-Za-z0-9_-]', '_').Trim('_')
if ([string]::IsNullOrWhiteSpace($jobId)) { $jobId = 'job' }
if ($jobId.Length -gt 48) { $jobId = $jobId.Substring(0, 48) }

$prepareScript = Join-Path $PSScriptRoot 'prepare_geometry_cache.py'
$liveTextValidator = Join-Path $PSScriptRoot 'validate_live_text_layer.py'
$runtimePath = Join-Path $PSScriptRoot 'cell_lct_cached_runtime.jsx'
$runtimeResolver = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
foreach ($required in @($prepareScript, $liveTextValidator, $runtimePath, $runtimeResolver, $pythonResolver)) {
    if (-not (Test-Path -LiteralPath $required)) { throw "Missing required file: $required" }
}
. $runtimeResolver
. $pythonResolver
$pythonRuntime = Resolve-FesilentPython

$prepareArguments = @(
    '-X', 'utf8', $prepareScript,
    '--input', $inputPath,
    '--output-dir', $workPath,
    '--job-id', $jobId,
    '--min-batch-size', $MinBatchSize,
    '--max-batch-size', $MaxBatchSize,
    '--complex-point-threshold', $ComplexPointThreshold,
    '--max-batch-points', $MaxBatchPoints
)
$prepareOutput = Invoke-FesilentPython -Runtime $pythonRuntime -Arguments $prepareArguments
if ($LASTEXITCODE -ne 0) { throw "Geometry cache preparation failed: $prepareOutput" }

$cachePath = Join-Path $workPath 'geometry-cache.json'
$statePath = Join-Path $workPath 'playback.json'
$resolvedTextManifest = ''
if (-not [string]::IsNullOrWhiteSpace($TextManifest)) {
    $resolvedTextManifest = (Resolve-Path -LiteralPath $TextManifest).Path
    if ([string]::IsNullOrWhiteSpace($LiveTextReport)) { $LiveTextReport = Join-Path $workPath 'live-text-report.json' }
    $LiveTextReport = [IO.Path]::GetFullPath($LiveTextReport)
    $liveTextOutput = Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @(
        '-X', 'utf8', $liveTextValidator, '--manifest', $resolvedTextManifest,
        '--cache', $cachePath, '--report', $LiveTextReport
    )
    if ($LASTEXITCODE -ne 0) { throw "Live-text uniqueness gate failed before Illustrator playback: $liveTextOutput" }
}
$cache = Get-Content -LiteralPath $cachePath -Raw -Encoding UTF8 | ConvertFrom-Json
$state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json

if ($DryRun) {
    Write-Output $prepareOutput
    Write-Output "DRY_RUN|cache=$cachePath|state=$statePath|atoms=$($cache.total_atoms)|batches=$($state.batches.Count)|illustrator_untouched=true"
    exit 0
}

function Save-State([object]$value) {
    $value.updated_at = [DateTime]::UtcNow.ToString('o')
    $temporary = "$statePath.tmp"
    $value | ConvertTo-Json -Depth 12 -Compress | Set-Content -LiteralPath $temporary -Encoding UTF8
    Move-Item -LiteralPath $temporary -Destination $statePath -Force
}

function Assert-IllustratorAlreadyOpen {
    $visible = Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.MainWindowHandle -ne 0 -and ($_.ProcessName -match 'Illustrator' -or $_.MainWindowTitle -match 'Illustrator')
    } | Select-Object -First 1
    if ($null -eq $visible) {
        throw 'AI_NOT_RUNNING|Open Illustrator and the target document yourself; this Skill never starts or controls the Illustrator window.'
    }
}

function ConvertTo-JsJson([object]$value) {
    $json = ConvertTo-Json -InputObject $value -Compress -Depth 20
    return [regex]::Replace($json, '[^\u0000-\u007F]', {
        param($match)
        return ('\u{0:X4}' -f [int][char]$match.Value)
    })
}

function Invoke-CachedRuntime([object]$illustrator, [object]$configuration) {
    $configJson = ConvertTo-JsJson $configuration
    $runtimeJson = (($runtimePath -replace '\\', '/') | ConvertTo-Json -Compress)
    $bootstrap = "var CELL_LCT_CACHED_CONFIG = $configJson; `$`.evalFile(new File($runtimeJson));"
    return [string]$illustrator.DoJavaScript($bootstrap)
}

function Draw-Attribution([object]$illustrator, [string]$documentName, [object]$placementTransform) {
    $configuration = [ordered]@{
        operation = 'drawAttribution'
        targetDocumentName = $documentName
        rootGroupName = [string]$state.root_group_name
        attributionGroupName = 'CELL_LCT_ATTRIBUTION'
        requireAttribution = -not [bool]$SkipAttribution
        attributionObjectName = 'CELL_LCT_ATTRIBUTION_TEXT'
        attributionText = '小红书：费思量'
        attributionFontFamily = 'Microsoft YaHei'
        attributionColor = @(96, 96, 96)
        targetLayerName = $TargetLayerName
        placementTransform = $placementTransform
    }
    $result = Invoke-CachedRuntime $illustrator $configuration
    if (-not $result.StartsWith('OK|')) { throw "Attribution drawing failed: $result" }
    return $result
}

function Read-ResultValue([string]$result, [string]$key) {
    foreach ($part in ($result -split '\|')) {
        if ($part.StartsWith("$key=")) { return $part.Substring($key.Length + 1) }
    }
    return $null
}

function ConvertFrom-InvariantDouble([string]$value) {
    return [double]::Parse($value, [Globalization.CultureInfo]::InvariantCulture)
}

function Resolve-PlacementTransform([object]$illustrator, [string]$documentName) {
    $configuration = [ordered]@{
        operation = 'resolvePlacement'
        targetDocumentName = $documentName
        viewBox = @($cache.view_box)
        placement = $Placement
        maxWidthFraction = $MaxWidthFraction
        maxHeightFraction = $MaxHeightFraction
        preserveOneToOne = [bool]$PreserveOneToOne
        targetLayerName = $TargetLayerName
    }
    $result = Invoke-CachedRuntime $illustrator $configuration
    if (-not $result.StartsWith('OK|')) { throw "Placement transform resolution failed: $result" }
    $rect = @((Read-ResultValue $result 'artboardRect') -split ',' | ForEach-Object { ConvertFrom-InvariantDouble $_ })
    if ($rect.Count -ne 4) { throw 'Placement transform returned an invalid artboard rectangle.' }
    return [ordered]@{
        artboardIndex = [int](Read-ResultValue $result 'artboardIndex')
        artboardRect = $rect
        scale = ConvertFrom-InvariantDouble (Read-ResultValue $result 'scale')
        originLeft = ConvertFrom-InvariantDouble (Read-ResultValue $result 'originLeft')
        originTop = ConvertFrom-InvariantDouble (Read-ResultValue $result 'originTop')
        viewBox = @($cache.view_box)
        placement = $Placement
        maxWidthFraction = $MaxWidthFraction
        maxHeightFraction = $MaxHeightFraction
        frozenAt = [DateTime]::UtcNow.ToString('o')
    }
}

function Get-ExistingBatchGroups([object]$illustrator, [string]$documentName) {
    $configuration = [ordered]@{
        documentName = $documentName
        rootGroupName = [string]$state.root_group_name
        groupNames = @($state.batches | ForEach-Object { [string]$_.group_name })
    }
    $payload = ConvertTo-JsJson $configuration
    $script = @"
(function(){
  var c=$payload;
  function namedGroup(container,name){
    for(var i=0;i<container.groupItems.length;i+=1){
      try{var item=container.groupItems[i];if(item&&item.name===name){return item;}}catch(ignore){}
    }
    return null;
  }
  var doc=null;
  for(var d=0;d<app.documents.length;d+=1){if(app.documents[d].name===c.documentName){doc=app.documents[d];break;}}
  if(doc===null){return 'ERROR|TARGET_DOCUMENT_MISSING';}
  var root=namedGroup(doc,c.rootGroupName);
  if(root===null){return '';}
  var found=[];
  for(var i=0;i<c.groupNames.length;i+=1){
    if(namedGroup(root,c.groupNames[i])!==null){found.push(c.groupNames[i]);}
  }
  return found.join('|LCTSEP|');
}());
"@
    $result = [string]$illustrator.DoJavaScript($script)
    if ($result.StartsWith('ERROR|')) { throw $result }
    if ([string]::IsNullOrWhiteSpace($result)) { return @() }
    return @($result -split '\|LCTSEP\|' | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
}

function Save-AiCheckpoint([object]$illustrator, [string]$documentName) {
    $configuration = [ordered]@{
        operation = 'save'
        targetDocumentName = $documentName
        outputAi = ($OutputAi -replace '\\', '/')
    }
    $result = Invoke-CachedRuntime $illustrator $configuration
    if (-not $result.StartsWith('OK|')) { throw "AI checkpoint failed: $result" }
    $updatedName = Read-ResultValue $result 'documentName'
    return $(if ([string]::IsNullOrWhiteSpace($updatedName)) { $documentName } else { $updatedName })
}

function Export-FinalPng([object]$illustrator, [string]$documentName, [string]$path) {
    $configuration = [ordered]@{
        operation = 'export'
        targetDocumentName = $documentName
        outputPng = ($path -replace '\\', '/')
    }
    $result = Invoke-CachedRuntime $illustrator $configuration
    if (-not $result.StartsWith('OK|')) { throw "Final PNG export failed: $result" }
}

function Export-CanonicalQa([object]$illustrator, [string]$canonicalCanvasPath, [string]$qaOutputPath) {
    $canvas = Get-Content -Raw -LiteralPath $canonicalCanvasPath -Encoding UTF8 | ConvertFrom-Json
    $width = [double]$canvas.width
    $height = [double]$canvas.height
    if ($width -le 0 -or $height -le 0) { throw 'Canonical QA canvas dimensions must be positive.' }
    if ([math]::Abs([double]$cache.view_box[2] - $width) -gt 0.001 -or [math]::Abs([double]$cache.view_box[3] - $height) -gt 0.001) {
        throw "Canonical QA canvas differs from SVG viewBox: canvas=${width}x${height}, viewBox=$($cache.view_box[2])x$($cache.view_box[3])."
    }
    $qaDocumentName = $null
    $qaRootName = "CELL_LCT_CANONICAL_QA_$jobId"
    try {
        $createResult = Invoke-CachedRuntime $illustrator ([ordered]@{
            operation = 'createQaDocument'; canonicalWidth = $width; canonicalHeight = $height
        })
        if (-not $createResult.StartsWith('OK|')) { throw "Canonical QA document creation failed: $createResult" }
        $qaDocumentName = Read-ResultValue $createResult 'documentName'
        $qaTransform = [ordered]@{
            artboardIndex = 0; artboardRect = @(0, $height, $width, 0); scale = 1
            originLeft = 0; originTop = $height
        }
        foreach ($batchState in $state.batches) {
            $atoms = @()
            foreach ($atomIndex in $batchState.atom_indices) { $atoms += $cache.atoms[[int]$atomIndex] }
            $payload = [ordered]@{ viewBox = $cache.view_box; atoms = $atoms }
            [IO.File]::WriteAllText($batchPayloadPath, (ConvertTo-JsJson $payload), [Text.UTF8Encoding]::new($false))
            $drawResult = Invoke-CachedRuntime $illustrator ([ordered]@{
                operation = 'draw'; batchJsonPath = ($batchPayloadPath -replace '\\', '/')
                targetDocumentName = $qaDocumentName; rootGroupName = $qaRootName
                batchGroupName = [string]$batchState.group_name; attributionGroupName = 'CELL_LCT_QA_NO_ATTRIBUTION'
                delayMs = 0; targetLayerName = ''; placementTransform = $qaTransform
            })
            if (-not $drawResult.StartsWith('OK|')) { throw "Canonical QA batch failed: $drawResult" }
        }
        $exportResult = Invoke-CachedRuntime $illustrator ([ordered]@{
            operation = 'exportAndCloseQa'; targetDocumentName = $qaDocumentName
            rootGroupName = $qaRootName; outputPng = ($qaOutputPath -replace '\\', '/')
        })
        if (-not $exportResult.StartsWith('OK|')) { throw "Canonical QA export failed: $exportResult" }
        $qaDocumentName = $null
    } finally {
        if (-not [string]::IsNullOrWhiteSpace($qaDocumentName)) {
            try {
                Invoke-CachedRuntime $illustrator ([ordered]@{ operation = 'closeQa'; targetDocumentName = $qaDocumentName }) | Out-Null
            } catch {}
        }
    }
}

function Normalize-RootStackAndRemoveOrphans([object]$illustrator, [string]$documentName) {
    $configuration = [ordered]@{
        documentName = $documentName
        rootGroupName = [string]$state.root_group_name
        targetLayerName = $TargetLayerName
        batchGroupNames = @($state.batches | ForEach-Object { [string]$_.group_name })
        attributionGroupName = 'CELL_LCT_ATTRIBUTION'
    }
    $payload = ConvertTo-JsJson $configuration
    $script = @"
(function(){
  var c=$payload;
  function namedGroup(container,name){
    for(var i=0;i<container.groupItems.length;i+=1){
      try{var item=container.groupItems[i];if(item&&item.name===name){return item;}}catch(ignore){}
    }
    return null;
  }
  var doc=null;
  for(var d=0;d<app.documents.length;d+=1){if(app.documents[d].name===c.documentName){doc=app.documents[d];break;}}
  if(doc===null){return 'ERROR|TARGET_DOCUMENT_MISSING';}
  var root=namedGroup(doc,c.rootGroupName);
  if(root===null){return 'ERROR|ROOT_GROUP_MISSING';}
  var layer=null;
  if(c.targetLayerName){
    try{layer=doc.layers.getByName(c.targetLayerName);}catch(ignoreLayer){}
  }
  if(layer===null&&root.parent&&root.parent.typename==='Layer'){layer=root.parent;}
  if(layer===null){return 'ERROR|TARGET_LAYER_MISSING';}

  // Later source batches must remain above earlier batches. Rebuilding this
  // order also repairs any batch moved during a retry or a visual QA check.
  for(var b=0;b<c.batchGroupNames.length;b+=1){
    var batch=namedGroup(root,c.batchGroupNames[b]);
    if(batch!==null&&batch.parent===root){batch.zOrder(ZOrderMethod.BRINGTOFRONT);}
  }
  var attribution=namedGroup(root,c.attributionGroupName);
  if(c.requireAttribution){
    if(attribution===null){return 'ERROR|ATTRIBUTION_GROUP_MISSING';}
    attribution.zOrder(ZOrderMethod.BRINGTOFRONT);
  }

  // Existing artwork is immutable. Never remove, hide, rename, or replace
  // any page item outside this job's root group.
  app.redraw();
  return 'OK|removed=0|existing_artwork_preserved=true';
}());
"@
    $result = [string]$illustrator.DoJavaScript($script)
    if (-not $result.StartsWith('OK|')) { throw "Final stack normalization failed: $result" }
}

function Assert-CompleteArtwork([object]$illustrator, [string]$documentName) {
    $batchExpectations = @()
    foreach ($batchState in $state.batches) {
        $paintNames = @()
        foreach ($atomIndex in $batchState.atom_indices) {
            $atom = $cache.atoms[[int]$atomIndex]
            if (@($atom.paintParts).Count -le 1) {
                $paintNames += [string]$atom.objectName
            } else {
                for ($paintIndex = 0; $paintIndex -lt @($atom.paintParts).Count; $paintIndex++) {
                    $paintNames += "$([string]$atom.objectName)_P$paintIndex"
                }
            }
        }
        $batchExpectations += [ordered]@{
            groupName = [string]$batchState.group_name
            paintNames = $paintNames
        }
    }
    $configuration = [ordered]@{
        documentName = $documentName
        rootGroupName = [string]$state.root_group_name
        batches = $batchExpectations
        attributionGroupName = 'CELL_LCT_ATTRIBUTION'
        attributionObjectName = 'CELL_LCT_ATTRIBUTION_TEXT'
        requireAttribution = -not [bool]$SkipAttribution
    }
    $payload = ConvertTo-JsJson $configuration
    $script = @"
(function(){
  var c=$payload;
  function namedGroup(container,name){
    for(var i=0;i<container.groupItems.length;i+=1){
      try{var item=container.groupItems[i];if(item&&item.name===name){return item;}}catch(ignore){}
    }
    return null;
  }
  function namedArtwork(container,name){
    var group=namedGroup(container,name);if(group!==null){return group;}
    var collections=[container.pathItems,container.compoundPathItems,container.textFrames];
    for(var q=0;q<collections.length;q+=1){
      for(var i=0;i<collections[q].length;i+=1){
        try{var item=collections[q][i];if(item&&item.name===name){return item;}}catch(ignore){}
      }
    }
    return null;
  }
  var doc=null;
  for(var d=0;d<app.documents.length;d+=1){if(app.documents[d].name===c.documentName){doc=app.documents[d];break;}}
  if(doc===null){return 'ERROR|TARGET_DOCUMENT_MISSING';}
  var root=namedGroup(doc,c.rootGroupName);
  if(root===null){return 'ERROR|ROOT_GROUP_MISSING';}
  var attribution=namedGroup(root,c.attributionGroupName);
  if(c.requireAttribution){
    if(attribution===null){return 'ERROR|ATTRIBUTION_GROUP_MISSING';}
    if(namedArtwork(attribution,c.attributionObjectName)===null){return 'ERROR|ATTRIBUTION_TEXT_MISSING';}
  }
  var missing=0;
  for(var b=0;b<c.batches.length;b+=1){
    var batch=namedGroup(root,c.batches[b].groupName);
    if(batch===null){missing+=c.batches[b].paintNames.length;continue;}
    for(var a=0;a<c.batches[b].paintNames.length;a+=1){
      if(namedArtwork(batch,c.batches[b].paintNames[a])===null){missing+=1;}
    }
  }
  return 'OK|missing='+missing+'|placed='+root.placedItems.length+'|raster='+root.rasterItems.length;
}());
"@
    $result = [string]$illustrator.DoJavaScript($script)
    if (-not $result.StartsWith('OK|missing=0|placed=0|raster=0')) {
        throw "QA_FAILED|$result"
    }
}

Assert-IllustratorAlreadyOpen
$illustrator = $null
$batchPayloadPath = Join-Path $workPath 'current-batch.json'
try {
    # The process check prevents COM from being used as an Illustrator launcher.
    # Keep this one COM proxy for the complete drawing session.
    $illustratorRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
    if ($null -eq $illustratorRuntime) {
        throw 'AI_VERSION_UNSUPPORTED|Open a supported Illustrator version (2026/30.x or 2023/27.x).'
    }
    $illustrator = New-Object -ComObject $illustratorRuntime.ProgId
    if ([version]$illustrator.Version -lt [version]"$($illustratorRuntime.Major).0") {
        throw "Unsupported Illustrator connection; expected $($illustratorRuntime.DisplayName), connected version is $($illustrator.Version)."
    }
    if ($illustrator.Documents.Count -lt 1) {
        throw 'AI_DOCUMENT_REQUIRED|Open the target Illustrator document yourself before drawing.'
    }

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
    # The requested live attribution is the first visible object for every
    # drawing job. The runtime call is idempotent, so resume never duplicates it.
    if ($null -eq $state.placement_transform) {
        $state.placement_transform = Resolve-PlacementTransform $illustrator $targetDocumentName
        Save-State $state
    }
    if (-not $SkipAttribution) { Draw-Attribution $illustrator $targetDocumentName $state.placement_transform | Out-Null }
    $existingGroups = @(Get-ExistingBatchGroups $illustrator $targetDocumentName)
    $lastCheckpoint = [DateTime]::UtcNow
    $hasCheckpoint = Test-Path -LiteralPath $OutputAi
    $continued = $false

    foreach ($batchState in $state.batches) {
        $groupExists = $existingGroups -contains [string]$batchState.group_name
        if ([bool]$batchState.completed -and $groupExists) {
            $continued = $true
            if (-not $QuietExistingGroups) {
                Write-Output "SKIP|batch=$($batchState.index)|group=$($batchState.group_name)|reason=completed_group_is_immutable"
            }
            continue
        }
        if ([bool]$batchState.completed -and -not $groupExists) {
            $batchState.completed = $false
            $batchState.completed_at = $null
            $batchState.last_error = 'Recorded complete but the immutable batch group is missing.'
            Save-State $state
        }

        $atoms = @()
        foreach ($atomIndex in $batchState.atom_indices) {
            $atoms += $cache.atoms[[int]$atomIndex]
        }
        $payload = [ordered]@{ viewBox = $cache.view_box; atoms = $atoms }
        $utf8NoBom = New-Object Text.UTF8Encoding($false)
        [IO.File]::WriteAllText($batchPayloadPath, (ConvertTo-JsJson $payload), $utf8NoBom)

        $configuration = [ordered]@{
            operation = 'draw'
            batchJsonPath = ($batchPayloadPath -replace '\\', '/')
            targetDocumentName = $targetDocumentName
            rootGroupName = [string]$state.root_group_name
            batchGroupName = [string]$batchState.group_name
            attributionGroupName = 'CELL_LCT_ATTRIBUTION'
            placement = $Placement
            maxWidthFraction = $MaxWidthFraction
            maxHeightFraction = $MaxHeightFraction
            delayMs = $DelayMs
            targetLayerName = $TargetLayerName
            placementTransform = $state.placement_transform
        }
        $result = $null
        for ($sessionAttempt = 1; $sessionAttempt -le $InSessionRetryLimit; $sessionAttempt++) {
            $batchState.attempts = [int]$batchState.attempts + 1
            $batchState.last_error = $null
            Save-State $state
            $result = Invoke-CachedRuntime $illustrator $configuration
            if ($result.StartsWith('OK|')) { break }

            $batchState.last_error = $result
            Save-State $state
            $unrecoverable = $result -match 'TARGET_DOCUMENT_MISSING|AI_DOCUMENT_REQUIRED|Unsupported operation'
            if ($unrecoverable -or $sessionAttempt -ge $InSessionRetryLimit) { break }
            Start-Sleep -Milliseconds 80
        }
        if (-not $result.StartsWith('OK|')) {
            $completed = @($state.batches | Where-Object { $_.completed }).Count
            Write-Output "RESUME_REQUIRED|failed_batch=$($batchState.index)|completed=$completed/$($state.batches.Count)|state=$statePath|existing_artwork_preserved=true"
            exit 2
        }

        $batchState.completed = $true
        $batchState.completed_at = [DateTime]::UtcNow.ToString('o')
        $batchState.last_error = $null
        Save-State $state
        $existingGroups += [string]$batchState.group_name
        Write-Output "DONE|batch=$($batchState.index)|group=$($batchState.group_name)|$result"

        $checkpointDue = -not $hasCheckpoint -or ([DateTime]::UtcNow - $lastCheckpoint).TotalSeconds -ge $CheckpointSeconds
        if ($checkpointDue) {
            $targetDocumentName = Save-AiCheckpoint $illustrator $targetDocumentName
            $lastCheckpoint = [DateTime]::UtcNow
            $hasCheckpoint = $true
        }
    }

    $completedCount = @($state.batches | Where-Object { $_.completed }).Count
    if ($completedCount -ne $state.batches.Count) { throw "QA_FAILED|completed=$completedCount/$($state.batches.Count)" }
    Normalize-RootStackAndRemoveOrphans $illustrator $targetDocumentName
    Assert-CompleteArtwork $illustrator $targetDocumentName
    $targetDocumentName = Save-AiCheckpoint $illustrator $targetDocumentName
    if ([string]::IsNullOrWhiteSpace($CanonicalCanvas)) {
        Export-FinalPng $illustrator $targetDocumentName $OutputPng
    } else {
        Export-FinalPng $illustrator $targetDocumentName $TargetPreview
        Export-CanonicalQa $illustrator $CanonicalCanvas $OutputPng
    }
    if (-not (Test-Path -LiteralPath $OutputAi) -or -not (Test-Path -LiteralPath $OutputPng)) {
        throw 'QA_FAILED|The expected AI or final PNG file is missing.'
    }
    $mode = if ($continued) { 'continued' } else { 'fresh' }
    Write-Output "CELL_LCT_COMPLETE|cache=$cachePath|ai=$OutputAi|png=$OutputPng|target_preview=$TargetPreview|batches=$completedCount/$($state.batches.Count)|mode=$mode|illustrator_window_untouched=true"
} finally {
    if (Test-Path -LiteralPath $batchPayloadPath) {
        Remove-Item -LiteralPath $batchPayloadPath -Force -ErrorAction SilentlyContinue
    }
    if ($null -ne $illustrator) {
        [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null
    }
}
