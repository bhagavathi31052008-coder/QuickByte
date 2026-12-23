$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$submission = Join-Path $root "08_Final_Submission"
$output = Join-Path $submission "QuickBite_Final_KPI_Dashboard.xlsx"
$sourceCsv = Join-Path $submission "Pivot_Source.csv"

$python = "C:\Users\bhagavathi.T\AppData\Local\Programs\Python\Python311\python.exe"
New-Item -ItemType Directory -Force -Path $submission | Out-Null
& $python (Join-Path $root "build_native_pivot_final.py")
$existingOutput = Get-Item $output -ErrorAction SilentlyContinue
if ($existingOutput) { Remove-Item -LiteralPath $output -Force }
$excel = $null
$workbook = $null

try {
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false

    $workbook = $excel.Workbooks.Add()
    $workbook.Worksheets.Item(1).Name = "Dashboard"

    $csvWorkbook = $excel.Workbooks.Open($sourceCsv)
    $csvSheet = $csvWorkbook.Worksheets.Item(1)
    $csvSheet.Copy([Type]::Missing, $workbook.Worksheets.Item("Dashboard"))
    $sourceSheet = $workbook.Worksheets.Item("Pivot_Source")
    $sourceSheet.Name = "Cleaned_Orders"
    $csvWorkbook.Close($false)
    $csvWorkbook = $null

    $lastRow = $sourceSheet.UsedRange.Rows.Count
    $lastColumn = $sourceSheet.UsedRange.Columns.Count
    $lastColLetter = $sourceSheet.Cells.Item(1, $lastColumn).Address($false, $false).Split('$')[0]
    $sourceRange = $sourceSheet.Range("A1:${lastColLetter}$lastRow")

    $pivotSpecs = @(
        @{
            Sheet = "Pivot_Monthly"
            Title = "1. Monthly Performance"
            Destination = "A4"
            Row = "order_month"
            Fields = @(
                @{Name="order_id"; Function=-4112; Caption="Count of Orders"},
                @{Name="net_revenue"; Function=-4157; Caption="Sum of Net Revenue"},
                @{Name="delivery_minutes"; Function=-4106; Caption="Average Delivery Minutes"}
            )
        },
        @{
            Sheet = "Pivot_City"
            Title = "2. City Performance"
            Destination = "A4"
            Row = "restaurant_city"
            Fields = @(
                @{Name="order_id"; Function=-4112; Caption="Count of Orders"},
                @{Name="is_late"; Function=-4157; Caption="Sum of Late Deliveries"},
                @{Name="delivery_minutes"; Function=-4106; Caption="Average Delivery Minutes"}
            )
        },
        @{
            Sheet = "Pivot_Status"
            Title = "3. Order Status"
            Destination = "A4"
            Row = "status"
            Fields = @(
                @{Name="order_id"; Function=-4112; Caption="Count of Orders"},
                @{Name="net_revenue"; Function=-4157; Caption="Sum of Net Revenue"}
            )
        },
        @{
            Sheet = "Pivot_Vehicle"
            Title = "4. Vehicle Performance"
            Destination = "A4"
            Row = "vehicle_type"
            Fields = @(
                @{Name="order_id"; Function=-4112; Caption="Count of Orders"},
                @{Name="is_late"; Function=-4157; Caption="Sum of Late Deliveries"},
                @{Name="delivery_minutes"; Function=-4106; Caption="Average Delivery Minutes"}
            )
        },
        @{
            Sheet = "Pivot_Coupon"
            Title = "5. Coupon Performance"
            Destination = "A4"
            Row = "coupon_code"
            Fields = @(
                @{Name="order_id"; Function=-4112; Caption="Count of Orders"},
                @{Name="net_revenue"; Function=-4157; Caption="Sum of Net Revenue"},
                @{Name="rating"; Function=-4106; Caption="Average Rating"}
            )
        }
    )

    foreach ($spec in $pivotSpecs) {
        $existing = $workbook.Worksheets | Where-Object { $_.Name -eq $spec.Sheet }
        if ($existing) {
            $existing.Delete()
        }

        $sheet = $workbook.Worksheets.Add()
        $sheet.Name = $spec.Sheet
        $sheet.Range("A1").Value2 = $spec.Title
        $sheet.Range("A1").Font.Bold = $true
        $sheet.Range("A1").Font.Size = 16
        $sheet.Range("A2").Value2 = "Native Excel PivotTable; source: Cleaned_Orders (14,673 orders)"
        $sheet.Range("A2").Font.Italic = $true

        $cache = $workbook.PivotCaches().Create(
            1,
            $sourceRange
        )
        $pivotTable = $cache.CreatePivotTable(
            $sheet.Range($spec.Destination),
            "$($spec.Sheet)_Table"
        )

        $pivotTable.PivotFields($spec.Row).Orientation = 1

        foreach ($field in $spec.Fields) {
            $pivotField = $pivotTable.PivotFields($field.Name)
            $pivotField.Orientation = 4
            $pivotField.Function = $field.Function
            $pivotField.Caption = $field.Caption
        }

        $pivotTable.RowAxisLayout(0)
        $pivotTable.ColumnGrand = $true
        $pivotTable.RowGrand = $true
        $sheet.Columns.AutoFit()
    }

    $workbook.SaveAs(
        $output,
        51
    )
}
finally {
    if ($workbook) {
        $workbook.Close($false)
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($workbook)
    }
    if ($excel) {
        $excel.Quit()
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($excel)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}

Write-Host "Native PivotTable workbook saved: $output"
