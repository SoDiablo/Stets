# STETS - update.bat: bring this folder to the latest origin/main.
# Never discards, resets, cleans or overwrites anything; local changes are stashed only after a yes.
# Exit codes: 0 = up to date, or cancelled by the user | 1 = stopped, the reason is printed
# This file is UTF-8 with BOM: Windows PowerShell 5.1 needs it for the Turkish messages.

. "$PSScriptRoot\install-changed.ps1"

$oldEncoding = [Console]::OutputEncoding
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
$stashed = $false

function Exit-Update([int]$code) {
    if ($script:stashed) {
        Write-Host ''
        Write-Host 'Saklanan değişiklikleriniz duruyor. Görmek ve geri almak için:'
        Write-Host '  git stash list'
        if ($branch -and $branch -ne 'main') { Write-Host "  git switch $branch" }
        Write-Host '  git stash pop'
    }
    [Console]::OutputEncoding = $oldEncoding
    exit $code
}

function Stop-Update([string]$reason, [string[]]$commands) {
    Write-Host ''
    Write-Host "HATA: $reason"
    if ($commands) {
        Write-Host '      Elle çalıştırın:'
        $commands | ForEach-Object { Write-Host "        $_" }
    }
    Exit-Update 1
}

# "" when there is no input at all, so every question falls back to its safe default.
function Read-Answer([string]$question) {
    Write-Host "    $question " -NoNewline
    "$(Read-Host)".Trim()
}

$unknown = @($args | Where-Object { $_ -notin '--yes-stash', '--reset-demo' })
if ($unknown) {
    Stop-Update "Bilinmeyen seçenek: $unknown" 'scripts\windows\update.bat [--yes-stash] [--reset-demo]'
}

# ---------------------------------------------------------------- [1/6] Git + fetch
Write-Host '[1/6] Git ve GitHub kontrol ediliyor...'
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Stop-Update 'git bulunamadı. Git for Windows kurun, sonra betiği yeniden çalıştırın.'
}
# A copy without .git inside another repository would otherwise update that one.
$prefix = git rev-parse --show-prefix 2>$null
if ($LASTEXITCODE -ne 0 -or $prefix) {
    Stop-Update 'Bu klasör STETS git deposunun kökü değil. Depoyu git clone ile indirin.'
}
git fetch origin --prune | Out-Host
if ($LASTEXITCODE -ne 0) {
    Stop-Update 'GitHub''a ulaşılamadı (neden yukarıda). İnternet bağlantınızı kontrol edin. Hiçbir şey değişmedi.' 'git fetch origin --prune'
}

# ---------------------------------------------------------------- [2/6] Where we are
Write-Host '[2/6] Şu anki durum:'
$start = git rev-parse HEAD
$branch = git branch --show-current
Write-Host "    Dal:    $(if ($branch) { $branch } else { '(dalsız: detached HEAD)' })"
Write-Host "    Commit: $(git log -1 --format='%h %s')"
Write-Host "    origin/main $(git rev-list --count HEAD..origin/main) commit ileride."

# ---------------------------------------------------------------- [3/6] Local changes
Write-Host '[3/6] Yerel değişiklikler kontrol ediliyor...'
git rev-parse --quiet --verify MERGE_HEAD 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    Stop-Update 'Yarım kalmış bir birleştirme (merge) var. Önce onu tamamlayın veya iptal edin.' 'git status'
}
$changes = @(git -c core.quotepath=false status --porcelain)
$files = @()
if ($changes) {
    Write-Host '    Kaydedilmemiş değişiklikler var:'
    $changes | ForEach-Object { Write-Host "      $_" }
    $answer = if ($args -contains '--yes-stash') { 's' } else {
        Read-Answer '[S] güvenle sakla (git stash)  [I] iptal et (varsayılan I):'
    }
    if ($answer -ne 's') {
        Write-Host '    İptal edildi. Hiçbir şey değişmedi.'
        Exit-Update 0
    }
    $files = @(git diff --name-only HEAD)
    git stash push --include-untracked -m "update.bat $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Stop-Update 'Değişiklikler saklanamadı (neden yukarıda).' 'git status', 'git stash list'
    }
    $stashed = $true
    Write-Host '    Saklandı. Listelemek için: git stash list   Geri almak için: git stash pop'
} else {
    Write-Host '    Yerel değişiklik yok.'
}

# ---------------------------------------------------------------- [4/6] Switch to main
Write-Host '[4/6] main dalı kontrol ediliyor...'
git show-ref --verify --quiet refs/heads/main
if ($LASTEXITCODE -eq 0) {
    $ahead = @(git log --format='%h %s' origin/main..refs/heads/main)
    if ($ahead) {
        Write-Host "    Yerel main dalında GitHub'da olmayan $($ahead.Count) commit var:"
        $ahead | ForEach-Object { Write-Host "      $_" }
        Stop-Update 'main ileri sarılamaz; birleştirme yapılmadı. Bu commitleri yeni bir dala alın, sonra betiği yeniden çalıştırın.' 'git switch -c main-yedek main', 'git branch -f main origin/main'
    }
}
if ($branch -eq 'main') {
    Write-Host '    Zaten main dalındasınız.'
} else {
    # Git overwrites ignored files without asking unless told not to (also in step 5).
    git switch --no-overwrite-ignore main | Out-Host
    if ($LASTEXITCODE -ne 0) { Stop-Update 'main dalına geçilemedi (neden yukarıda).' 'git switch --no-overwrite-ignore main' }
}

# ---------------------------------------------------------------- [5/6] Fast-forward
Write-Host '[5/6] main güncelleniyor...'
$old = git rev-parse HEAD
# The same as `git pull --ff-only` after the fetch above; pull cannot protect ignored files.
git merge --ff-only --no-overwrite-ignore --quiet origin/main | Out-Host
if ($LASTEXITCODE -ne 0) {
    Stop-Update 'main güncellenemedi (neden yukarıda).' 'git merge --ff-only --no-overwrite-ignore origin/main'
}
$new = git rev-parse HEAD
if ($old -eq $new) {
    Write-Host '    Zaten güncel.'
} else {
    Write-Host "    $(git rev-list --count "$old..$new") yeni commit alındı."
    Write-Host "      Eski: $(git log -1 --format='%h %s' $old)"
    Write-Host "      Yeni: $(git log -1 --format='%h %s' $new)"
}

# ---------------------------------------------------------------- [6/6] Packages + demo data
Write-Host '[6/6] Paketler ve demo verisi...'
# From the commit this folder was on, which may be another branch, plus the files just stashed.
$files += @(git diff --name-only $start $new)
$failed = @(Install-ChangedPackages $files)
if ($failed) {
    Stop-Update 'Kod güncellendi, ama paket kurulumu başarısız. Açık STETS pencerelerini kapatın.' $failed
}
$reset = $args -contains '--reset-demo'
if (-not $reset) {
    $reset = (Read-Answer 'Demo verisini sıfırlamak ister misiniz? (yerel veriyi siler) [E/H] (varsayılan H):') -eq 'e'
}
if ($reset) {
    & "$PSScriptRoot\reset-demo.bat" /Y | Out-Host
    if ($LASTEXITCODE -ne 0) {
        Stop-Update 'Demo verisi sıfırlanamadı (neden yukarıda).' 'scripts\windows\reset-demo.bat'
    }
}

Write-Host ''
Write-Host "Güncel: $(git log -1 --format='%h %s')"
Write-Host 'Başlatmak için: scripts\windows\start.bat'
Exit-Update 0
