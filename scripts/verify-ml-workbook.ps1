$ErrorActionPreference = 'Stop'
$excel = New-Object -ComObject Excel.Application
$excel.Visible = $false
$excel.DisplayAlerts = $false
try {
    $book = $excel.Workbooks.Open((Join-Path (Get-Location) 'outputs/ml-program-report/program-report.xlsx'), 0, $true)
    $sheet = $book.Worksheets.Item(1)
    if ($sheet.Range('B13').Value2 -ne 24220) { throw 'Native recalculated total differs from fixed QA snapshot' }
    if ($sheet.ChartObjects().Count -ne 3) { throw 'Reference charts missing' }
    $sheet.ChartObjects().Item(1).Chart.Export((Join-Path (Get-Location) 'artifacts/ui-review/ml-excel-chart.png')) | Out-Null
    Write-Output "Native Excel opened read-only: $($book.Worksheets.Count) sheets, three charts, B13=$($sheet.Range('B13').Value2)"
    $book.Close($false)
} finally { $excel.Quit(); [System.Runtime.InteropServices.Marshal]::ReleaseComObject($excel) | Out-Null }
