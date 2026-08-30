#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Manifest,
    [Parameter(Mandatory = $true)]
    [string]$Report
)

$ErrorActionPreference = 'Stop'
$manifestPath = (Resolve-Path -LiteralPath $Manifest).Path
$reportPath = [IO.Path]::GetFullPath($Report)
$resolver = Join-Path $PSScriptRoot 'resolve-illustrator.ps1'
if (-not (Test-Path -LiteralPath $resolver -PathType Leaf)) { throw "Missing Illustrator resolver: $resolver" }
. $resolver
$runtime = Resolve-CellLctIllustratorRuntime -RequireRunning
if ($null -eq $runtime) { throw 'AI_NOT_RUNNING|Illustrator must already be open for authoritative font validation.' }

$manifestDocument = Get-Content -Raw -LiteralPath $manifestPath -Encoding UTF8 | ConvertFrom-Json
$requirements = @()
foreach ($element in @($manifestDocument.text_elements)) {
    $runs = if (@($element.runs).Count -gt 0) { @($element.runs) } else { @($element) }
    for ($runIndex = 0; $runIndex -lt $runs.Count; $runIndex++) {
        $run = $runs[$runIndex]
        $requirements += [ordered]@{
            id = [string]$element.id
            run = $runIndex
            family = [string]$(if ($run.font_family) { $run.font_family } else { $element.font_family })
            postscript = [string]$(if ($run.font_postscript_name) { $run.font_postscript_name } else { $element.font_postscript_name })
            weight = [string]$(if ($run.font_weight) { $run.font_weight } else { $element.font_weight })
            style = [string]$(if ($run.font_style) { $run.font_style } else { $element.font_style })
        }
    }
}

$configuration = [ordered]@{ requirements = $requirements }
$configJson = $configuration | ConvertTo-Json -Compress -Depth 8
$configJson = [regex]::Replace($configJson, '[^\u0000-\u007F]', {
    param($match)
    return ('\u{0:X4}' -f [int][char]$match.Value)
})
$script = @"
(function(){
  var requirements=FESILENT_FONT_PROBE_CONFIG.requirements||[];
  var missing=[];
  function lower(value){return String(value||'').toLowerCase();}
  function styleMatches(font,requirement){
    var label=lower(font.style||font.name);
    var weight=lower(requirement.weight||'normal');
    var style=lower(requirement.style||'normal');
    var numeric=parseInt(weight,10);
    var wantsBold=weight.indexOf('bold')>=0||(!isNaN(numeric)&&numeric>=600);
    var wantsItalic=style.indexOf('italic')>=0||style.indexOf('oblique')>=0;
    var hasBold=label.indexOf('bold')>=0||label.indexOf('semibold')>=0;
    var hasItalic=label.indexOf('italic')>=0||label.indexOf('oblique')>=0;
    return wantsBold===hasBold&&wantsItalic===hasItalic;
  }
  for(var r=0;r<requirements.length;r+=1){
    var requirement=requirements[r],found=false;
    for(var f=0;f<app.textFonts.length;f+=1){
      var font=app.textFonts[f];
      if(requirement.postscript){
        if(String(font.name)===String(requirement.postscript)){found=true;break;}
      }else if(lower(font.family)===lower(requirement.family)&&styleMatches(font,requirement)){found=true;break;}
    }
    if(!found)missing.push(r);
  }
  return 'OK|missing='+missing.join(',')+'|total='+requirements.length;
}());
"@

$illustrator = $null
try {
    $illustrator = New-Object -ComObject $runtime.ProgId
    $bootstrap = "var FESILENT_FONT_PROBE_CONFIG = $configJson; $script"
    $result = [string]$illustrator.DoJavaScript($bootstrap)
    if (-not $result.StartsWith('OK|')) { throw "Illustrator font probe failed: $result" }
    $missingText = (($result -split '\|') | Where-Object { $_.StartsWith('missing=') } | Select-Object -First 1).Substring(8)
    $missingIndexes = if ([string]::IsNullOrWhiteSpace($missingText)) { @() } else { @($missingText -split ',' | ForEach-Object { [int]$_ }) }
    $failures = @($missingIndexes | ForEach-Object {
        $requirement = $requirements[$_]
        [ordered]@{ id = $requirement.id; run = $requirement.run; reason = 'illustrator-font-missing'; font_family = $requirement.family; font_postscript_name = $requirement.postscript }
    })
    $reportDocument = [ordered]@{
        schema_version = '1.0'; status = $(if ($failures.Count -eq 0) { 'PASS' } else { 'FAIL' })
        authority = 'Illustrator app.textFonts'; illustrator_version = [string]$illustrator.Version
        required_runs = $requirements.Count; failures = $failures
    }
    $directory = [IO.Path]::GetDirectoryName($reportPath)
    if ($directory) { New-Item -ItemType Directory -Force -Path $directory | Out-Null }
    $reportDocument | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $reportPath -Encoding UTF8
    $reportDocument | ConvertTo-Json -Compress -Depth 8
    if ($failures.Count -gt 0) { throw "Illustrator is missing $($failures.Count) required font run(s). See $reportPath" }
} finally {
    if ($null -ne $illustrator) { [Runtime.InteropServices.Marshal]::ReleaseComObject($illustrator) | Out-Null }
}
