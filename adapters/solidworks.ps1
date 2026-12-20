# Assisted export of an already reconstructed, active SOLIDWORKS part.
# Run in Windows PowerShell 5.1. No import, document close, or save of the source.
param([Parameter(Mandatory)][string] $OutputRoot,
      [Parameter(Mandatory)][ValidatePattern('^[0-9]{3}-(stl|npy|xyz|scan)$')][string] $CaseId,
      [Parameter(Mandatory)][string] $ExpectedTitle)
$ErrorActionPreference = 'Stop'
$app = [Runtime.InteropServices.Marshal]::GetActiveObject("SldWorks.Application")
$doc = $app.ActiveDoc
if ($null -eq $doc -or $doc.GetTitle() -ne $ExpectedTitle) {throw "Check active document title"}
$folder = Join-Path $OutputRoot $CaseId
$null = New-Item -ItemType Directory -Path $folder
$target = Join-Path (Resolve-Path $folder).Path 'model.step'
$doc.ClearSelection2($true)
[int] $errors = 0
[int] $warnings = 0
$ok = $doc.Extension.SaveAs($target, 0, 1, $null, [ref] $errors, [ref] $warnings)
if (-not $ok -or $errors -ne 0 -or -not (Test-Path -LiteralPath $target)) {
    if (Test-Path -LiteralPath $target) {Rename-Item -LiteralPath $target -NewName 'failed-export.step'}
    throw "STEP export failed ($errors)"
}
Write-Output "Assisted export $target. Warning flags $warnings"
