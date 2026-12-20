$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    Write-Output "=== Unit Test paper_lab ==="
    python -m unittest discover -s btc_paper_lab -p "test_*.py" -v
    Write-Output "
=== Sanity Check dashboard_feed ==="
    python btc_paper_lab\dashboard_feed.py progress_text
} finally {
    Pop-Location
}