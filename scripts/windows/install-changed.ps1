# STETS - shared by update-main.ps1 (start.bat) and update.ps1 (update.bat).
# Installs only the packages whose files changed, the same way as setup.bat.
# Returns the commands that failed, to be run by hand.
# This file is UTF-8 with BOM: Windows PowerShell 5.1 needs it for the Turkish messages.

function Install-ChangedPackages([string[]]$files) {
    $python = Join-Path $PWD 'backend\.venv\Scripts\python.exe'
    if ($files -like 'backend/requirements*.txt') {
        if (Test-Path $python) {
            Write-Host '    Backend paketleri değişti, kuruluyor...'
            Push-Location backend
            & $python -m pip install -r requirements-dev.txt | Out-Host
            if ($LASTEXITCODE -ne 0) {
                'cd backend && .venv\Scripts\python -m pip install -r requirements-dev.txt'
            }
            Pop-Location
        } else {
            Write-Host '    Backend paketleri değişti, ama backend\.venv yok. Önce scripts\windows\setup.bat çalıştırın.'
        }
    }
    if ($files -match '^frontend/package(-lock)?\.json$') {
        Write-Host '    Frontend paketleri değişti, kuruluyor...'
        Push-Location frontend
        npm.cmd ci | Out-Host
        if ($LASTEXITCODE -ne 0) { 'cd frontend && npm ci' }
        Pop-Location
    }
}
