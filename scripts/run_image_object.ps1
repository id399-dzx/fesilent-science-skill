# Source-bound assisted producer -> visible native Illustrator -> explicit edit tests.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$InputImage,
    [Parameter(Mandatory=$true)][string]$ObjectPlan,
    [Parameter(Mandatory=$true)][string]$OutputRoot,
    [ValidateRange(0,1000)][int]$DelayMs=250
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$pythonRuntime=Resolve-FesilentPython
$root=[IO.Path]::GetFullPath($OutputRoot)
New-Item -ItemType Directory -Force -Path $root | Out-Null
$name=(Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'allocate_shibielujing_name.py'),'--root',$root) | Select-Object -Last 1).Trim()
if($name -notmatch '^shibielujing\d+$'){throw 'Invalid job name'}
$job=Join-Path $root $name
$compiled=Join-Path $job 'compiled'
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'produce_image_object.py'),'--source',(Resolve-Path -LiteralPath $InputImage).Path,'--plan',(Resolve-Path -LiteralPath $ObjectPlan).Path,'--output-dir',$compiled)
if($LASTEXITCODE -ne 0){throw 'Object production failed; fallback is forbidden'}
$scene=Join-Path $compiled 'illustrator-scene.json'
$plan=Join-Path $compiled 'illustrator-playback-plan.json'
$text=Join-Path $compiled 'text-manifest.json'
$doc=Get-Content -Raw -LiteralPath $scene | ConvertFrom-Json
# COM activation uses the registered installed Illustrator. Create a separate
# document; never reuse, resize, or close the user's current document.
$app=New-Object -ComObject Illustrator.Application.30
$targetName=[string]$app.DoJavaScript(('(function(){var d=app.documents.add(DocumentColorSpace.RGB,'+[double]$doc.coordinate_system.width+','+[double]$doc.coordinate_system.height+');app.redraw();return d.name;}());'))
[void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
$ai=Join-Path $job ($name+'.ai');$png=Join-Path $job ($name+'.png')
$result=& (Join-Path $PSScriptRoot 'run_native_illustrator.ps1') -Scene $scene -PlaybackPlan $plan -TextManifest $text -WorkDir (Join-Path $job 'runtime') -OutputAi $ai -QaPng $png -JobId $name -TargetDocumentName $targetName -EditCases (Join-Path $compiled 'edit-cases.json') -PreserveOneToOne -DelayMs $DelayMs
& (Join-Path $PSScriptRoot 'verify_image_object_reopen.ps1') -JobDir $job | Out-Null
Invoke-FesilentPython -Runtime $pythonRuntime -Arguments @((Join-Path $PSScriptRoot 'assess_image_object.py'),'--source',(Resolve-Path -LiteralPath $InputImage).Path,'--plan',(Resolve-Path -LiteralPath $ObjectPlan).Path,'--job-dir',$job) | Out-Null
if($LASTEXITCODE -ne 0){throw 'Object assessment failed'}
$result
