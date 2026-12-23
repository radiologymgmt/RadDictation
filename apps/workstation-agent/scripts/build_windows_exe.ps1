<#
.SYNOPSIS
  Build a self-contained single-file Windows EXE for Option 2 (RadDictation Local OCR Agent)
  suitable for 1-click user download or Intune / GPO clinic IT distribution.
#>
$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"

& $Python -m pip install --quiet pyinstaller rapidocr-onnxruntime
& $Python -m PyInstaller `
  --onefile `
  --name "RadDictation-OCR-Agent" `
  --paths (Join-Path $RepoRoot "packages\event-schemas\python") `
  --paths (Join-Path $RepoRoot "apps\workstation-agent\src") `
  --collect-all rapidocr_onnxruntime `
  --distpath (Join-Path $RepoRoot "apps\workstation-agent\dist") `
  (Join-Path $RepoRoot "apps\workstation-agent\src\radscribe_agent\main.py")

Write-Host "Built standalone Windows executable at apps\workstation-agent\dist\RadDictation-OCR-Agent.exe"
