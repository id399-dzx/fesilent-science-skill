[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$JobDir)
$ErrorActionPreference='Stop'
$job=(Resolve-Path -LiteralPath $JobDir).Path
$name=Split-Path -Leaf $job
$ai=Join-Path $job ($name+'.ai')
$compiled=Join-Path $job 'compiled'
$state=Get-Content -Raw -LiteralPath (Join-Path $job 'runtime/native-illustrator-state.json') | ConvertFrom-Json
$copy=Join-Path $job ('reopen-'+[Guid]::NewGuid().ToString('N')+'.ai')
Copy-Item -LiteralPath $ai -Destination $copy
$app=New-Object -ComObject Illustrator.Application.30
$doc=$null
try {
    $doc=$app.Open($copy)
    $config=@{operation='qa-export';scenePath=(Join-Path $compiled 'illustrator-scene.json');planPath=(Join-Path $compiled 'illustrator-playback-plan.json');textManifestPath=(Join-Path $compiled 'text-manifest.json');targetDocumentName=[string]$doc.Name;jobId=$name;rootName=('FESILENT_NATIVE_ILLUSTRATOR_JOB_'+$name);transform=$state.transform;qaPngPath=(Join-Path $job 'reopened.png')}
    $source=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'native_illustrator_runtime.jsx')
    $json=$config|ConvertTo-Json -Depth 30 -Compress
    $result=[string]$app.DoJavaScript(('var FESILENT_NATIVE_ILLUSTRATOR_CONFIG='+$json+";`n"+$source))
    if(-not $result.StartsWith('OK|')){throw $result}
    # Exporting the saved native group also proves named native structure survived.
} finally {
    if($null -ne $doc){$doc.Close(2)}
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)
}
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$python=Resolve-FesilentPython
Invoke-FesilentPython -Runtime $python -Arguments @((Join-Path $PSScriptRoot 'assert_render_equal.py'),'--before',(Join-Path $job ($name+'.png')),'--after',(Join-Path $job 'reopened.png'),'--report',(Join-Path $job 'reopen-qa.json'))
if($LASTEXITCODE -ne 0){throw 'Saved file reopen changed rendering'}
