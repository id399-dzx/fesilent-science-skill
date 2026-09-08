#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Asset,
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$OutputDir,
    [ValidateSet('progressive','instant')][string]$Mode='progressive',
    [ValidateRange(0,1000)][int]$DelayMs=300,
    [switch]$RecordFrames,
    [switch]$ValidateOnly
)
$ErrorActionPreference='Stop'
function Write-CacheJson([string]$Path,[object]$Value) {
    $temp=$Path+'.'+[Guid]::NewGuid().ToString('N')+'.tmp'
    [IO.File]::WriteAllText($temp,($Value|ConvertTo-Json -Depth 80),[Text.UTF8Encoding]::new($false))
    Move-Item -LiteralPath $temp -Destination $Path -Force
}
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$python=Resolve-FesilentPython
$result=Invoke-FesilentPython -Runtime $python -Arguments @((Join-Path $PSScriptRoot 'prepare_vector_cache.py'),'--asset',$Asset,'--manifest',$Manifest,'--output',$OutputDir)
if($LASTEXITCODE -ne 0){throw 'Vector cache preflight failed'}
$config=($result -join "`n") | ConvertFrom-Json
if($ValidateOnly){$result;exit 0}
Add-Member -InputObject $config -NotePropertyName delay_ms -NotePropertyValue $(if($Mode -eq 'instant'){0}else{$DelayMs})
Add-Member -InputObject $config -NotePropertyName record_frames -NotePropertyValue ([bool]$RecordFrames)
Add-Member -InputObject $config -NotePropertyName playback_mode -NotePropertyValue $Mode
. (Join-Path $PSScriptRoot 'resolve-illustrator.ps1')
$runtime=Resolve-CellLctIllustratorRuntime
if($null -eq $runtime){throw 'No supported Illustrator installation found'}
$app=$null
$output=[IO.Path]::GetFullPath($OutputDir)
try{
    # COM launches the installed application visibly when it is not already running.
    $app=New-Object -ComObject $runtime.ProgId
    $scriptSource=(Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot 'cache_style_stages.jsx'))+"`n"+(Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot 'vector_cache_runtime.jsx'))
    $configJson=($config|ConvertTo-Json -Depth 50 -Compress).Replace([string][char]0x2028,'\u2028').Replace([string][char]0x2029,'\u2029')
    $response=[string]$app.DoJavaScript('var FESILENT_VECTOR_CACHE_CONFIG='+$configJson+";`n"+$scriptSource)
    $separator=$response.IndexOf('|')
    if($separator -lt 0){throw 'Malformed Illustrator cache response'}
    $audit=$response.Substring($separator+1)|ConvertFrom-Json
    $auditPath=Join-Path $output 'transfer-audit.json'
    Write-CacheJson $auditPath $audit
    if(-not $response.StartsWith('OK|')){throw $response}
    Invoke-FesilentPython -Runtime $python -Arguments @((Join-Path $PSScriptRoot 'assert_render_equal.py'),'--before',(Join-Path $output 'baseline.png'),'--after',(Join-Path $output 'final.png'),'--report',(Join-Path $output 'transfer-visual-qa.json'))
    if($LASTEXITCODE -ne 0){throw 'Cache transfer changed canonical rendering; candidate is not accepted'}
    Invoke-FesilentPython -Runtime $python -Arguments @((Join-Path $PSScriptRoot 'assert_render_equal.py'),'--before',(Join-Path $output 'final.png'),'--after',(Join-Path $output 'reopened.png'),'--report',(Join-Path $output 'reopen-visual-qa.json'))
    if($LASTEXITCODE -ne 0){throw 'Save/reopen changed canonical rendering'}
    $artifacts=@()
    foreach($name in @(('source-cache'+[IO.Path]::GetExtension($Asset).ToLowerInvariant()),'native-cache.ai','result.ai','baseline.png','final.png','reopened.png','transfer-visual-qa.json','reopen-visual-qa.json')) {
        $artifactPath=Join-Path $output $name
        $artifacts+=[ordered]@{path=$artifactPath;sha256=(Get-FileHash -LiteralPath $artifactPath -Algorithm SHA256).Hash}
    }
    $summary=[ordered]@{status='TRANSFER_PASSED';reference_fidelity='NOT_ASSESSED';ai=(Join-Path $output 'result.ai');qa=(Join-Path $output 'transfer-visual-qa.json');artifacts=$artifacts}
    Write-CacheJson (Join-Path $output 'transfer-result.json') $summary
    $summary|ConvertTo-Json -Compress
} catch {
    Write-CacheJson (Join-Path $output 'transfer-result.json') ([ordered]@{status='FAILED';error=$_.Exception.Message;reference_fidelity='NOT_ASSESSED'})
    throw
} finally {if($null -ne $app){[Runtime.InteropServices.Marshal]::ReleaseComObject($app)|Out-Null}}
