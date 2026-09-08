#requires -Version 5.1
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$BaselineAi,
 [Parameter(Mandatory=$true)][string]$MeshDirectory,
 [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'resolve-illustrator.ps1')
$runtime=Resolve-CellLctIllustratorRuntime -RequireRunning
if($null -eq $runtime){throw 'Prepare Illustrator under SKILL.md startup rules first.'}
$baseline=(Resolve-Path -LiteralPath $BaselineAi).Path
$meshRoot=(Resolve-Path -LiteralPath $MeshDirectory).Path
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'Use a fresh candidate output directory; never overwrite an earlier candidate.'}
$index=Get-Content -Raw -LiteralPath (Join-Path $meshRoot 'mesh-index.json') -Encoding UTF8 | ConvertFrom-Json
if($index.schema_version -ne 'native-mesh-index-1.0'){throw 'Invalid mesh index.'}
if($index.mesh_sha256 -and (Get-FileHash -LiteralPath (Join-Path $meshRoot 'mesh-source.eps')).Hash -ne $index.mesh_sha256){throw 'Mesh artifact hash mismatch.'}
if($index.transactional_replacement -and (Get-FileHash -LiteralPath $baseline -Algorithm SHA256).Hash.ToLowerInvariant() -ne $index.baseline_sha256){throw 'Baseline AI hash does not match reviewed replacement plan.'}
New-Item -ItemType Directory -Path $output | Out-Null
$copy=Join-Path $output 'baseline-copy.ai'
Copy-Item -LiteralPath $baseline -Destination $copy
$meshCopy=Join-Path $output 'mesh-import.eps'
Copy-Item -LiteralPath (Join-Path $meshRoot 'mesh-source.eps') -Destination $meshCopy
$config=@{canvas=$index.canvas;objects=$index.objects;mesh_source=$meshCopy;baseline_copy=$copy;output_dir=$output.Replace('\','/');transactional_replacement=[bool]$index.transactional_replacement;preserve_targets=$index.preserve_targets}
$json=$config | ConvertTo-Json -Depth 30 -Compress
$source=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'native_mesh_candidate.jsx') -Encoding UTF8
$app=New-Object -ComObject $runtime.ProgId
$result=$app.DoJavaScript("var CFG = $json;`n$source")
$record=@{operation=$result;baseline_sha256=(Get-FileHash -LiteralPath $baseline).Hash;mesh_sha256=(Get-FileHash -LiteralPath $config.mesh_source).Hash;index_sha256=(Get-FileHash -LiteralPath (Join-Path $meshRoot 'mesh-index.json')).Hash;candidate_sha256=(Get-FileHash -LiteralPath (Join-Path $output 'candidate.ai')).Hash;status='RENDERED_NOT_ACCEPTED';automatic_promotion=$false}
$record | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'render-report.json') -Encoding UTF8
$record | ConvertTo-Json -Compress
