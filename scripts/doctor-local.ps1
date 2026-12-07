#requires -Version 5.1

[CmdletBinding()]
param(
    [switch]$SkipIllustrator,
    [switch]$RequireIllustratorOpen,
    [switch]$RequireReferenceFidelity,
    [switch]$RunProductionCanary,
    [string]$CanaryOutputRoot = '',
    [switch]$Json
)

$ErrorActionPreference = 'Stop'
$checks = @()
$fatal = $false

function Add-Check([string]$Name, [string]$Status, [string]$Message, [bool]$Blocking) {
    $script:checks += [pscustomobject]@{ name = $Name; status = $Status; message = $Message }
    if ($Blocking -and $Status -eq 'FAIL') { $script:fatal = $true }
}

$pythonResolver = Join-Path $PSScriptRoot 'resolve-python.ps1'
$python = $null
if (Test-Path -LiteralPath $pythonResolver -PathType Leaf) {
    try { . $pythonResolver; $python = Resolve-FesilentPython } catch {}
}

if ($null -eq $python) {
    Add-Check 'python' 'FAIL' 'Python 3.11-3.14 is required.' $true
} else {
    $probe = 'import sys,cv2,numpy,PIL,fontTools; v=sys.version_info; assert (3,11)<=v[:2]<(3,15); print(sys.version.split()[0])'
    $version = Invoke-FesilentPython -Runtime $python -Arguments @('-c', $probe) 2>&1
    if ($LASTEXITCODE -eq 0) { Add-Check 'python-runtime' 'PASS' "Python $version and local vector dependencies are available." $true }
    else { Add-Check 'python-runtime' 'FAIL' "Python or local dependencies failed: $version" $true }
}

$requiredFiles = @(
    'vectorize_local.py', 'vectorize-local.ps1', 'merge_live_text.py',
    'prepare_geometry_cache.py', 'run_cell_lct.ps1', 'cell_lct_cached_runtime.jsx',
    'prepare_reference.py', 'route_mode.py', 'build_channel_plan.py', 'job_contract.py',
    'prepare_hybrid_assets.py', 'localize_semantic_differences.py', 'qa_compare.py', 'validate_text_fonts.py',
    'validate_vector_svg.py', 'validate_live_text_layer.py', 'self_test.py', 'resolve-python.ps1', 'text_manifest_contract.py', 'validate-illustrator-fonts.ps1',
    'run_reference_fidelity.ps1', 'reference_fidelity_runtime.jsx',
    'run_hybrid_overlay.ps1', 'export_hybrid_qa.ps1', 'hybrid_qa_runtime.jsx',
    'build_semantic_scene.py', 'apply_semantic_qa.py', 'semantic_edit_qa.py',
    'semantic-editor.ps1', 'semantic_editor.jsx',
    'run_from_image.ps1', 'resolve-illustrator.ps1', 'requirements.txt',
    'compile_native_illustrator_scene.py', 'run_native_illustrator.ps1', 'native_illustrator_runtime.jsx', 'test_native_illustrator_compiler.py',
    'semantic_playback.py', 'validate_native_playback.py', 'prepare_vector_cache.py', 'vector_cache_runtime.jsx', 'run_vector_cache.ps1', 'test_semantic_playback.py',
    'semantic_occlusion.py', 'project_semantic_solids.py',
    'cache_style_stages.jsx', 'test_cache_style_stages.js',
    'produce_semantic_landmarks.py', 'test_semantic_landmarks.py', 'assert_render_equal.py',
    'produce_image_object.py', 'run_image_object.ps1', 'verify_image_object_reopen.ps1', 'assess_image_object.py', 'test_image_object.py',
    'test-native-illustrator-edits.ps1', 'validate_native_edit_cases.py',
    'sample_reference_material.py', 'test_reference_material.py', 'material_canary.py',
    '..\runtime-lock.json', '..\profiles\routing.json'
)
foreach ($file in $requiredFiles) {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot $file) -PathType Leaf) {
        Add-Check "runtime-$file" 'PASS' 'Present.' $true
    } else {
        Add-Check "runtime-$file" 'FAIL' 'Missing.' $true
    }
}

if (-not $SkipIllustrator) {
    . (Join-Path $PSScriptRoot 'resolve-illustrator.ps1')
    $registeredRuntime = Resolve-CellLctIllustratorRuntime
    if ($null -ne $registeredRuntime) {
        Add-Check 'illustrator-runtime' 'PASS' "$($registeredRuntime.DisplayName) / $($registeredRuntime.ProgId) is registered." $true
    } else {
        Add-Check 'illustrator-runtime' 'FAIL' 'A supported Illustrator COM runtime was not found (2026/30.x or 2023/27.x).' $true
    }
    $process = Get-CellLctRunningIllustratorProcess
    $runningRuntime = Resolve-CellLctIllustratorRuntime -RequireRunning
    if ($null -ne $runningRuntime) {
        Add-Check 'illustrator-open' 'PASS' "$($runningRuntime.DisplayName) is already running." ($RequireIllustratorOpen.IsPresent -or $RunProductionCanary.IsPresent)
        $illustrator = $null
        try {
            $illustrator = New-Object -ComObject $runningRuntime.ProgId
            $presetScript = "(function(){try{return app.tracingPresetsList.join('||');}catch(e){return 'ERROR|'+e;}})();"
            $presets = [string]$illustrator.DoJavaScript($presetScript)
            $fontCount = [int][string]$illustrator.DoJavaScript("String(app.textFonts.length);")
            if ($fontCount -gt 0) { Add-Check 'illustrator-font-catalog' 'PASS' "Illustrator exposes $fontCount fonts through app.textFonts." $true }
            else { Add-Check 'illustrator-font-catalog' 'FAIL' 'Illustrator app.textFonts returned no fonts.' $true }
            $localizedHighFidelity = -join @([char]0x9AD8,[char]0x4FDD,[char]0x771F,[char]0x5EA6,[char]0x7167,[char]0x7247)
            $hasHighFidelity = ($presets -match '(?i)High Fidelity Photo') -or ($presets -like "*$localizedHighFidelity*")
            if ($hasHighFidelity) {
                Add-Check 'reference-fidelity-image-trace' 'PASS' 'Illustrator High Fidelity Photo tracing preset is available.' $RequireReferenceFidelity.IsPresent
            } else {
                Add-Check 'reference-fidelity-image-trace' 'FAIL' 'Illustrator High Fidelity Photo tracing preset was not found.' $RequireReferenceFidelity.IsPresent
            }
            if ($RunProductionCanary) {
                $canaryId = [Guid]::NewGuid().ToString('N')
                if ([string]::IsNullOrWhiteSpace($CanaryOutputRoot)) { $canaryRoot = Join-Path ([IO.Path]::GetTempPath()) "fesilent-illustrator-canary-$canaryId" }
                else { $canaryRoot = [IO.Path]::GetFullPath($CanaryOutputRoot) }
                New-Item -ItemType Directory -Force -Path $canaryRoot | Out-Null
                $canaryAi = Join-Path $canaryRoot "canary-$canaryId.ai"; $canaryPng = Join-Path $canaryRoot "canary-$canaryId.png"
                $canaryConfig = [ordered]@{ id = $canaryId; ai = ($canaryAi -replace '\\', '/'); png = ($canaryPng -replace '\\', '/') } | ConvertTo-Json -Compress
                $canaryScript = @"
(function(cfg){
  var original = app.documents.length ? app.activeDocument : null; var canary = null;
  try {
    canary = app.documents.add(DocumentColorSpace.RGB, 64, 64);
    var layer = canary.layers[0]; layer.name = 'FESILENT_CANARY_' + cfg.id;
    var shape = layer.pathItems.rectangle(54, 8, 42, 30); shape.name = 'FESILENT_CANARY_PATH';
    shape.stroked = true; shape.strokeWidth = 2; shape.filled = true;
    var fill = new RGBColor(); fill.red = 52; fill.green = 112; fill.blue = 184; shape.fillColor = fill;
    var text = layer.textFrames.pointText([8, 14]); text.name = 'FESILENT_CANARY_TEXT'; text.contents = 'Aa2'; text.textRange.characterAttributes.size = 10;
    canary.saveAs(new File(cfg.ai), new IllustratorSaveOptions());
    var png = new ExportOptionsPNG24(); png.antiAliasing = true; png.transparency = true; png.artBoardClipping = true; png.horizontalScale = 100; png.verticalScale = 100;
    canary.exportFile(new File(cfg.png), ExportType.PNG24, png);
    var result = {pathItems: layer.pathItems.length, textFrames: layer.textFrames.length, width: canary.width, height: canary.height};
    canary.close(SaveOptions.DONOTSAVECHANGES); canary = null; if (original) original.activate();
    return 'OK|pathItems=' + result.pathItems + '|textFrames=' + result.textFrames + '|width=' + result.width + '|height=' + result.height;
  } catch (error) {
    try { if (canary) canary.close(SaveOptions.DONOTSAVECHANGES); } catch (_) {}
    try { if (original) original.activate(); } catch (_) {} return 'ERROR|' + String(error);
  }
})($canaryConfig);
"@
                $canaryResponse = [string]$illustrator.DoJavaScript($canaryScript)
                if (-not $canaryResponse.StartsWith('OK|')) { throw "Illustrator canary runtime failed: $canaryResponse" }
                $canaryParts = @{}
                foreach ($part in ($canaryResponse -split '\|')) {
                    if ($part -match '^([^=]+)=(.*)$') { $canaryParts[$matches[1]] = $matches[2] }
                }
                if (-not (Test-Path -LiteralPath $canaryAi -PathType Leaf) -or -not (Test-Path -LiteralPath $canaryPng -PathType Leaf)) { throw 'Illustrator canary did not produce both AI and PNG artifacts.' }
                if ([int]$canaryParts.pathItems -lt 1 -or [int]$canaryParts.textFrames -lt 1) { throw 'Illustrator canary lost the native path or live text object.' }
                Add-Check 'illustrator-production-canary' 'PASS' "Native path, live text, AI save, and PNG export passed. Artifacts: $canaryRoot" $true
            }
        } catch {
            if ($RunProductionCanary) { Add-Check 'illustrator-production-canary' 'FAIL' $_.Exception.Message $true }
            else { Add-Check 'reference-fidelity-image-trace' 'FAIL' "Could not inspect Image Trace presets: $($_.Exception.Message)" $RequireReferenceFidelity.IsPresent }
        } finally {
            if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
        }
    } elseif ($null -ne $process) {
        Add-Check 'illustrator-open' 'FAIL' 'The running Illustrator version is not supported by this runtime.' $true
    }
    elseif ($RequireIllustratorOpen -or $RunProductionCanary) { Add-Check 'illustrator-open' 'FAIL' 'Illustrator is not ready. Prepare the application and safe target under SKILL.md startup rules, then rerun this read-only check.' $true }
    else { Add-Check 'illustrator-open' 'WARN' 'Open Illustrator and the target document before drawing.' $false }
}

$productName = 'fesilent' + (-join @([char]0x79D1,[char]0x7814)) + 'skill'
$summary = [pscustomobject]@{ product = $productName; ok = -not $fatal; network_required = $false; checks = $checks }
if ($Json) { $summary | ConvertTo-Json -Depth 5 }
else {
    foreach ($item in $checks) { Write-Output ("{0}|{1}|{2}" -f $item.status, $item.name, $item.message) }
    Write-Output ("DOCTOR_LOCAL_{0}" -f $(if ($fatal) { 'FAIL' } else { 'OK' }))
}
if ($fatal) { exit 1 }
