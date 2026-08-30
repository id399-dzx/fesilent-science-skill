#requires -Version 5.1

[CmdletBinding()]
param(
    [switch]$SkipIllustrator,
    [switch]$RequireIllustratorOpen,
    [switch]$RequireReferenceFidelity,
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
    'prepare_reference.py', 'route_mode.py', 'qa_compare.py', 'validate_text_fonts.py',
    'validate_vector_svg.py', 'self_test.py', 'resolve-python.ps1', 'text_manifest_contract.py', 'validate-illustrator-fonts.ps1',
    'run_reference_fidelity.ps1', 'reference_fidelity_runtime.jsx',
    'build_semantic_scene.py', 'apply_semantic_qa.py', 'semantic_edit_qa.py',
    'semantic-editor.ps1', 'semantic_editor.jsx',
    'run_from_image.ps1', 'resolve-illustrator.ps1', 'requirements.txt',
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
        Add-Check 'illustrator-open' 'PASS' "$($runningRuntime.DisplayName) is already running." $RequireIllustratorOpen.IsPresent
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
        } catch {
            Add-Check 'reference-fidelity-image-trace' 'FAIL' "Could not inspect Image Trace presets: $($_.Exception.Message)" $RequireReferenceFidelity.IsPresent
        } finally {
            if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
        }
    } elseif ($null -ne $process) {
        Add-Check 'illustrator-open' 'FAIL' 'The running Illustrator version is not supported by this runtime.' $true
    }
    elseif ($RequireIllustratorOpen) { Add-Check 'illustrator-open' 'FAIL' 'Open Illustrator and the target document yourself.' $true }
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
