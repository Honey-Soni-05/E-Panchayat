param(
  [string]$Docx = "E-Panchayat-Paper.docx",
  [string]$Pdf  = "E-Panchayat-Research-Paper.pdf"
)
$ErrorActionPreference = "Stop"

# Resolve beside this script, so the pipeline works wherever it is copied.
$dir = if ($PSScriptRoot) { $PSScriptRoot } else { (Get-Location).Path }

# Plain [string], not whatever Join-Path hands back: Word COM through
# Windows PowerShell 5.1 rejects a PSObject where it wants an Object.
[string]$docxPath = [System.IO.Path]::Combine($dir, $Docx)
[string]$pdfPath  = [System.IO.Path]::Combine($dir, $Pdf)
if (-not (Test-Path $docxPath)) { throw "no such docx: $docxPath" }
if (Test-Path $pdfPath) { Remove-Item $pdfPath -Force }

$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($docxPath, $false, $true)   # no revisions, read-only
  $d.ExportAsFixedFormat($pdfPath, 17)               # 17 = wdExportFormatPDF
  $d.Close(0)
} finally {
  $w.Quit()
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($w) | Out-Null
}
if (-not (Test-Path $pdfPath)) { throw "export produced no pdf" }
"{0}  ({1:N0} bytes)" -f $pdfPath, (Get-Item $pdfPath).Length
