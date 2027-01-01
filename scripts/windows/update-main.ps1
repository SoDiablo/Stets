# STETS - start.bat step 1: bring a clean local main up to date with origin/main.
# Never switches branches and never discards, stashes or rewrites anything.
# Exit codes: 0 = nothing changed, go on | 10 = updated (start.bat restarts itself)
#             11 = updated, but a package install failed
# This file is UTF-8 with BOM: Windows PowerShell 5.1 needs it for the Turkish messages.

$oldEncoding = [Console]::OutputEncoding
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

function Update-Main {
    Write-Host '[1/7] Güncelleme: origin/main kontrol ediliyor...'
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Host '    UYARI: git bulunamadı; güncelleme atlandı.'
        return 0
    }
    git rev-parse --is-inside-work-tree 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host '    UYARI: Bu klasör bir git deposu değil; güncelleme atlandı.'
        return 0
    }

    git fetch origin --prune | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host '    UYARI: GitHub''a ulaşılamadı (neden yukarıda). Yerel kodla devam ediliyor.'
        return 0
    }

    $branch = git branch --show-current
    if ($branch -ne 'main') {
        if (-not $branch) { $branch = '(dalsız: detached HEAD)' }
        Write-Host "    Şu an $branch dalındasınız; main güncellemesi atlandı."
        Write-Host "    origin/main bu daldan $(git rev-list --count HEAD..origin/main) commit ileride."
        return 0
    }

    $changes = @(git status --porcelain)
    if ($changes.Count -gt 0) {
        Write-Host '    UYARI: Kaydedilmemiş yerel değişiklikler var; güncelleme atlandı:'
        $changes | Select-Object -First 10 | ForEach-Object { Write-Host "      $_" }
        if ($changes.Count -gt 10) { Write-Host "      ... ve $($changes.Count - 10) dosya daha" }
        return 0
    }

    $old = git rev-parse HEAD
    git pull --ff-only --quiet origin main | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Write-Host '    UYARI: main ileri sarılamadı (neden yukarıda). Yerel kodla devam ediliyor.'
        return 0
    }
    $new = git rev-parse HEAD
    if ($old -eq $new) {
        Write-Host '    Zaten güncel.'
        return 0
    }
    Write-Host "    $(git rev-list --count "$old..$new") yeni commit alındı."
    Write-Host "      Eski: $(git log -1 --format='%h %s' $old)"
    Write-Host "      Yeni: $(git log -1 --format='%h %s' $new)"

    # Install only what changed, the same way as setup.bat.
    $files = @(git diff --name-only $old $new)
    $failed = @()
    $python = Join-Path $PWD 'backend\.venv\Scripts\python.exe'
    if (($files -like 'backend/requirements*.txt') -and (Test-Path $python)) {
        Write-Host '    Backend paketleri değişti, kuruluyor...'
        Push-Location backend
        & $python -m pip install -r requirements-dev.txt | Out-Host
        if ($LASTEXITCODE -ne 0) {
            $failed += 'cd backend && .venv\Scripts\python -m pip install -r requirements-dev.txt'
        }
        Pop-Location
    }
    if ($files -match '^frontend/package(-lock)?\.json$') {
        Write-Host '    Frontend paketleri değişti, kuruluyor...'
        Push-Location frontend
        npm.cmd ci | Out-Host
        if ($LASTEXITCODE -ne 0) { $failed += 'cd frontend && npm ci' }
        Pop-Location
    }
    if ($files -match '^backend/app/(demo/|seed\.py$)') {
        Write-Host '    Demo verisi değişti. Yeni demo verisi için scripts\windows\reset-demo.bat çalıştırın (yerel veriyi siler).'
    }
    if ($failed) {
        Write-Host '    HATA: Paket kurulumu başarısız. Açık STETS pencerelerini kapatıp şunu çalıştırın:'
        $failed | ForEach-Object { Write-Host "      $_" }
        return 11
    }
    return 10
}

$code = Update-Main
[Console]::OutputEncoding = $oldEncoding
exit $code
