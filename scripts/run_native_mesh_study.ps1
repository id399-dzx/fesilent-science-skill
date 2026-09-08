#requires -Version 5.1
[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][string]$Canonical,
 [Parameter(Mandatory=$true)][string]$TextMask,
 [Parameter(Mandatory=$true)][string]$Plan,
 [Parameter(Mandatory=$true)][string]$LocalMeshTemplate,
 [Parameter(Mandatory=$true)][string]$BaselineAi,
 [Parameter(Mandatory=$true)][string]$OutputDirectory
)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'resolve-python.ps1')
$python=Resolve-FesilentPython
$output=[IO.Path]::GetFullPath($OutputDirectory)
if(Test-Path -LiteralPath $output){throw 'A mesh study requires a fresh output directory.'}
$mesh=Join-Path $output 'fit';$render=Join-Path $output 'render'
Invoke-FesilentPython -Runtime $python -Arguments @('-X','utf8',(Join-Path $PSScriptRoot 'fit_native_mesh.py'),'--canonical',$Canonical,'--text-mask',$TextMask,'--plan',$Plan,'--template',$LocalMeshTemplate,'--output-dir',$mesh)
if($LASTEXITCODE -ne 0){throw 'Native mesh fitting failed.'}
& (Join-Path $PSScriptRoot 'run_native_mesh_candidate.ps1') -BaselineAi $BaselineAi -MeshDirectory $mesh -OutputDirectory $render
Invoke-FesilentPython -Runtime $python -Arguments @('-X','utf8',(Join-Path $PSScriptRoot 'assess_native_mesh.py'),'--reference',$Canonical,'--plan',$Plan,'--renders',$render)
if($LASTEXITCODE -ne 0){throw "Candidate rejected; baseline is unchanged. See $render/assessment.json"}
Write-Output "Candidate eligible for visual/semantic review, not 1:1 accepted: $render/assessment.json"
