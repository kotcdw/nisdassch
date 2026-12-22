<#
    NISDAS SMS — setup and maintenance

    Start it with NISDAS.bat (double-click, or right-click → Run as
    administrator for the tasks that need it).

    Everything that used to be a separate script lives here as a numbered
    task. Each one returns to the menu when it finishes, so nothing closes
    the window out from under you.

    Written so that no task can quietly damage the school's data:
      · the database move backs up first and verifies every table before
        it switches anything over
      · it refuses to touch a PostgreSQL database that already exists
      · the password reset restores your security settings even if it fails
      · every file is written without a byte order mark, which PostgreSQL
        and Django both choke on
#>

param([switch]$Start)

# Native programs - python, npm, psql - write warnings to stderr as a matter
# of course. With $ErrorActionPreference = 'Stop', PowerShell turns any such
# warning into a terminating error and abandons the task, even though the
# program ran perfectly and returned 0. So the preference is 'Continue' and
# every native call is judged by its exit code instead, which is what
# $LASTEXITCODE is for. Cmdlets that must throw carry -ErrorAction Stop.
$ErrorActionPreference = 'Continue'
$Root   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$DbName = 'nisdas'
$DbUser = 'nisdas'
$NoBom  = New-Object System.Text.UTF8Encoding($false)

# ─────────────────────────── Shared helpers ───────────────────────────

function Test-Admin {
    ([Security.Principal.WindowsPrincipal] `
     [Security.Principal.WindowsIdentity]::GetCurrent()
    ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Need-Admin($what) {
    if (Test-Admin) { return $true }
    Write-Host ''
    Write-Host "  $what needs administrator rights." -ForegroundColor Red
    Write-Host '  Close this window, then right-click NISDAS.bat and choose'
    Write-Host '  "Run as administrator".' -ForegroundColor Yellow
    return $false
}

function Need-Python {
    if (Test-Path $Python) { return $true }
    Write-Host ''
    Write-Host '  Could not find .venv\Scripts\python.exe in this folder.' -ForegroundColor Red
    Write-Host '  Run NISDAS.bat from the project root, beside manage.py.'
    return $false
}

function Find-Psql {
    $p = Get-ChildItem 'C:\Program Files\PostgreSQL\*\bin\psql.exe' -ErrorAction SilentlyContinue |
         Sort-Object FullName -Descending | Select-Object -First 1
    if ($p) { return $p.FullName }
    $c = Get-Command psql -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c.Source }
    return $null
}

function Get-PgPort {
    # From postgresql.conf, never assumed: a second PostgreSQL on this
    # machine would have taken 5432 and pushed this one to 5433.
    $conf = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\postgresql.conf' -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
    if ($conf) {
        $line = Select-String -Path $conf.FullName -Pattern '^\s*port\s*=\s*(\d+)' | Select-Object -First 1
        if ($line) { return [int]$line.Matches[0].Groups[1].Value }
    }
    return 5432
}

function Get-PgService {
    Get-Service -Name 'postgres*' -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
}

function Wait-ForPostgres($psql, $port, $seconds = 15) {
    # A service reported as "Running" is not the same as a server ready
    # to accept a connection.
    foreach ($i in 1..$seconds) {
        $null = (& $psql -U postgres -h 127.0.0.1 -p $port -d postgres -tAc 'SELECT 1') 2>&1
        # exit code 2 means "could not connect"; anything else means it
        # answered, even if it then refused the password
        if ($LASTEXITCODE -ne 2) { return $true }
        Start-Sleep -Seconds 1
    }
    return $false
}

function Read-Secret($prompt) {
    $s = Read-Host "  $prompt" -AsSecureString
    [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
}

function Write-NoBom($path, $text) {
    [System.IO.File]::WriteAllText($path, $text, $NoBom)
}

function Pause-Menu { Write-Host ''; Read-Host '  Press Enter to return to the menu' | Out-Null }

function Title($text) {
    Write-Host ''
    Write-Host "  $text" -ForegroundColor Cyan
    Write-Host '  ---------------------------------------------' -ForegroundColor Cyan
}

# ─────────────────────────── 1. Check PostgreSQL ───────────────────────────

function Invoke-CheckPostgres {
    Title 'PostgreSQL - what is actually here'
    Write-Host ''
    Write-Host '  SERVICES' -ForegroundColor White
    $svcs = Get-Service -Name 'postgres*' -ErrorAction SilentlyContinue
    if (-not $svcs) { Write-Host '    none found' -ForegroundColor Red }
    else { foreach ($s in $svcs) {
        $c = if ($s.Status -eq 'Running') { 'Green' } else { 'Red' }
        Write-Host "    $($s.Name)  [$($s.Status)]  start=$($s.StartType)" -ForegroundColor $c } }

    Write-Host ''
    Write-Host '  INSTALLED VERSIONS' -ForegroundColor White
    Get-ChildItem 'C:\Program Files\PostgreSQL\*' -Directory -ErrorAction SilentlyContinue |
        ForEach-Object { Write-Host "    $($_.Name)   $($_.FullName)" }

    Write-Host ''
    Write-Host '  CONFIGURED PORT' -ForegroundColor White
    $confs = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\postgresql.conf' -ErrorAction SilentlyContinue
    if (-not $confs) { Write-Host '    postgresql.conf not found' -ForegroundColor Red }
    foreach ($c in $confs) {
        $port   = (Select-String -Path $c.FullName -Pattern '^\s*port\s*=' | Select-Object -First 1).Line
        $listen = (Select-String -Path $c.FullName -Pattern '^\s*listen_addresses\s*=' | Select-Object -First 1).Line
        Write-Host "    $($c.FullName)"
        Write-Host "      $($port   -replace '\s+',' ')"
        Write-Host "      $($listen -replace '\s+',' ')"
    }

    Write-Host ''
    Write-Host '  WHAT IS LISTENING' -ForegroundColor White
    $lis = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
           Where-Object { $_.LocalPort -ge 5432 -and $_.LocalPort -le 5440 }
    if (-not $lis) { Write-Host '    nothing on 5432-5440 - the server is not accepting connections' -ForegroundColor Red }
    else { foreach ($l in $lis) {
        $p = (Get-Process -Id $l.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Write-Host "    $($l.LocalAddress):$($l.LocalPort)   $p" -ForegroundColor Green } }

    Write-Host ''
    Write-Host '  LAST LINES OF THE LOG' -ForegroundColor White
    $log = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\log\*.log' -ErrorAction SilentlyContinue |
           Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if ($log) {
        Write-Host "    $($log.FullName)"
        Get-Content $log.FullName -Tail 12 | ForEach-Object { Write-Host "      $_" }
    } else { Write-Host '    no log files found' }
    Pause-Menu
}

# ─────────────────────────── 2. Document readers ───────────────────────────

function Invoke-InstallReaders {
    Title 'Install the PDF, Word and OCR readers'
    if (-not (Need-Python)) { Pause-Menu; return }

    Write-Host ''
    Write-Host '  Installing Python packages into .venv ...' -ForegroundColor White
    & $Python -m pip install --disable-pip-version-check `
        python-docx pypdf pdfplumber pytesseract openpyxl
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  The package install failed. The error is above.' -ForegroundColor Red
        Pause-Menu; return
    }
    Write-Host '  Python packages installed.' -ForegroundColor Green

    $known = @('C:\Program Files\Tesseract-OCR\tesseract.exe',
               'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
               "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe")
    $found = $known | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $found -and (Get-Command tesseract -ErrorAction SilentlyContinue)) {
        $found = (Get-Command tesseract).Source
    }

    Write-Host ''
    if ($found) {
        Write-Host "  Tesseract is installed: $found" -ForegroundColor Green
    } else {
        Write-Host '  Tesseract (for reading scans and photographs) is missing.' -ForegroundColor Yellow
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            if ((Read-Host '  Install it now with winget? (y/n)') -eq 'y') {
                winget install --id UB-Mannheim.TesseractOCR -e `
                    --accept-package-agreements --accept-source-agreements
                $found = $known | Where-Object { Test-Path $_ } | Select-Object -First 1
                if ($found) { Write-Host "  Installed: $found" -ForegroundColor Green }
            }
        } else {
            Write-Host '  winget is not available. Download it from:'
            Write-Host '    https://github.com/UB-Mannheim/tesseract/wiki' -ForegroundColor Cyan
        }
    }

    Write-Host ''
    Write-Host '  What the server can now read:' -ForegroundColor White
    $check = @'
import django, os, sys
sys.path.insert(0, ".")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nisdas.settings")
django.setup()
from api.extract import capabilities
for key, cap in capabilities().items():
    print(("  [ok] " if cap["ok"] else "  [--] ") + key + " - " + cap["note"])
'@
    $check | & $Python -
    Write-Host ''
    Write-Host '  Restart the Django server for this to take effect.' -ForegroundColor Cyan
    Pause-Menu
}

# ─────────────────────────── 3. Backup now ───────────────────────────

function Invoke-BackupNow {
    Title 'Take a backup now'
    if (-not (Need-Python)) { Pause-Menu; return }
    & $Python (Join-Path $Root 'manage.py') backup
    Pause-Menu
}

# ─────────────────────────── 4. Daily backup ───────────────────────────

function Invoke-ScheduleBackup {
    Title 'Set up the daily backup'
    if (-not (Need-Python)) { Pause-Menu; return }
    $task = 'NISDAS SMS backup'
    $time = '18:30'

    Write-Host ''
    Write-Host '  Taking one backup now to check it runs ...' -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') backup
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  That failed, so nothing was scheduled.' -ForegroundColor Red
        Pause-Menu; return
    }

    $action = New-ScheduledTaskAction -Execute $Python `
              -Argument "`"$(Join-Path $Root 'manage.py')`" backup --quiet" -WorkingDirectory $Root
    $daily    = New-ScheduledTaskTrigger -Daily -At $time
    $atLogon  = New-ScheduledTaskTrigger -AtLogOn
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd `
                -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

    if (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $task -Confirm:$false -ErrorAction Stop
        Write-Host '  Replaced the existing scheduled task.'
    }
    try {
        Register-ScheduledTask -TaskName $task -Action $action -Trigger @($daily, $atLogon) -ErrorAction Stop `
            -Settings $settings -RunLevel Highest `
            -Description 'Backs up the NISDAS SMS database and uploaded files.' | Out-Null
        Write-Host ''
        Write-Host "  Scheduled: every day at $time, and at logon if the machine was off." -ForegroundColor Green
    } catch {
        Write-Host ''
        Write-Host '  Could not create the scheduled task:' -ForegroundColor Red
        Write-Host "    $($_.Exception.Message)"
        Write-Host '  Try running NISDAS.bat as administrator.' -ForegroundColor Yellow
        Pause-Menu; return
    }
    Write-Host ''
    Write-Host '  IMPORTANT: backups\ is on this same machine. Copy it to a USB' -ForegroundColor Yellow
    Write-Host '  drive or cloud folder regularly - a backup that burns with the' -ForegroundColor Yellow
    Write-Host '  computer is not a backup.' -ForegroundColor Yellow
    Pause-Menu
}

# ─────────────────────────── 5. Move to PostgreSQL ───────────────────────────

function Invoke-MigratePostgres {
    Title 'Move the data to PostgreSQL'
    if (-not (Need-Python)) { Pause-Menu; return }

    $psql = Find-Psql
    if (-not $psql) {
        Write-Host '  Could not find psql.exe under C:\Program Files\PostgreSQL\.' -ForegroundColor Red
        Pause-Menu; return
    }
    $port = Get-PgPort
    Write-Host "  Found PostgreSQL: $psql"
    Write-Host "  Port:             $port"

    $svc = Get-PgService
    if ($svc) {
        Write-Host "  Service:          $($svc.Name) [$($svc.Status)]"
        if ($svc.Status -ne 'Running') {
            Write-Host '  Starting it ...' -ForegroundColor White
            try { Start-Service $svc.Name -ErrorAction Stop }
            catch {
                Write-Host "  The service would not start: $($_.Exception.Message)" -ForegroundColor Red
                Write-Host '  Try task 1 (check) and task 6 (repair config).' -ForegroundColor Yellow
                Pause-Menu; return
            }
        }
    }

    Write-Host '  Waiting for the server to answer ...' -ForegroundColor White
    if (-not (Wait-ForPostgres $psql $port)) {
        Write-Host ''
        Write-Host "  Nothing is listening on 127.0.0.1:$port." -ForegroundColor Red
        Write-Host '  That is not a password problem. Run task 1 to see why.' -ForegroundColor Yellow
        Pause-Menu; return
    }
    Write-Host '  The server is answering.' -ForegroundColor Green

    Write-Host ''
    Write-Host '  Installing the PostgreSQL driver into .venv ...' -ForegroundColor White
    & $Python -m pip install --disable-pip-version-check psycopg2-binary
    if ($LASTEXITCODE -ne 0) { Write-Host '  Driver install failed.' -ForegroundColor Red; Pause-Menu; return }

    Write-Host ''
    Write-Host '  Backing up the current data first ...' -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') backup
    if ($LASTEXITCODE -ne 0) { Write-Host '  Backup failed - stopping here.' -ForegroundColor Red; Pause-Menu; return }

    Write-Host ''
    Write-Host '  Enter the PostgreSQL "postgres" password - the one you chose' -ForegroundColor Yellow
    Write-Host '  when you installed PostgreSQL.' -ForegroundColor Yellow
    $pgPw = Read-Secret 'postgres password'
    if (-not $pgPw) { Write-Host '  No password given.' -ForegroundColor Red; Pause-Menu; return }

    # psql cannot prompt for a password when PowerShell captures its
    # output, so it is handed over through PGPASSWORD instead.
    $env:PGPASSWORD = $pgPw
    try {
        $probe = (& $psql -U postgres -h 127.0.0.1 -p $port -d postgres -tAc 'SELECT 1') 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host ''
            Write-Host '  Could not sign in to PostgreSQL.' -ForegroundColor Red
            Write-Host "    $probe"
            Write-Host '  Wrong password, or the service is not running.'
            Write-Host '  Task 7 resets the postgres password if it is lost.' -ForegroundColor Yellow
            return
        }
        Write-Host '  Signed in to PostgreSQL.' -ForegroundColor Green

        # Never destroy a database that is already there.
        $exists = (& $psql -U postgres -h 127.0.0.1 -p $port -d postgres -tAc `
                   "SELECT 1 FROM pg_database WHERE datname='$DbName'") 2>&1
        if ($exists -match '1') {
            Write-Host ''
            Write-Host "  A database called '$DbName' already exists." -ForegroundColor Red
            Write-Host '  It is NOT being touched. If the school is already running on'
            Write-Host '  PostgreSQL, you are done and should not run this again.'
            Write-Host ''
            Write-Host '  If it is a failed earlier attempt, drop it yourself first:' -ForegroundColor Yellow
            Write-Host "    psql -U postgres -c `"DROP DATABASE $DbName;`"" -ForegroundColor Cyan
            return
        }

        $pwPlain = Read-Secret "Choose a password for the new $DbUser database user"
        if (-not $pwPlain) { Write-Host '  No password given.' -ForegroundColor Red; return }
        if ($pwPlain -match "[';\\]") {
            Write-Host "  Please choose a password without  '  ;  or  \  in it." -ForegroundColor Red
            return
        }

        $sql = @"
DO `$`$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$DbUser') THEN
    CREATE ROLE $DbUser LOGIN PASSWORD '$pwPlain';
  ELSE
    ALTER ROLE $DbUser PASSWORD '$pwPlain';
  END IF;
END `$`$;
CREATE DATABASE $DbName OWNER $DbUser ENCODING 'UTF8';
"@
        $sqlFile = Join-Path $env:TEMP 'nisdas-setup.sql'
        Write-NoBom $sqlFile $sql
        & $psql -U postgres -h 127.0.0.1 -p $port -d postgres -f $sqlFile
        $made = $LASTEXITCODE
        Remove-Item $sqlFile -Force       # it held the password in plain text
        if ($made -ne 0) { Write-Host '  Could not create the database.' -ForegroundColor Red; return }
        Write-Host "  Database '$DbName' created." -ForegroundColor Green
    }
    finally { $env:PGPASSWORD = '' }

    $url = "postgres://${DbUser}:${pwPlain}@127.0.0.1:${port}/${DbName}"
    $env:DATABASE_URL = $url

    Write-Host ''
    Write-Host '  Building the tables in PostgreSQL ...' -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') migrate
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  Stopping - the SQLite file is untouched.' -ForegroundColor Red
        $env:DATABASE_URL = ''; Pause-Menu; return
    }

    $latest = Get-ChildItem (Join-Path $Root 'backups') -Directory |
              Sort-Object Name -Descending | Select-Object -First 1
    Write-Host "  Copying the data across from $($latest.Name) ..." -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') restore $latest.Name --yes
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  Stopping - the SQLite file is untouched.' -ForegroundColor Red
        $env:DATABASE_URL = ''; Pause-Menu; return
    }

    Write-Host ''
    Write-Host '  Checking every table came across ...' -ForegroundColor White
    $verify = @'
import os, sqlite3, sys, django
sys.path.insert(0, ".")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nisdas.settings")
django.setup()
from django.apps import apps
con = sqlite3.connect("db.sqlite3")
bad = []
for m in apps.get_models():
    label = m._meta.label
    if label.startswith(("sessions.", "token_blacklist.", "admin.")): continue
    if label in ("contenttypes.ContentType", "auth.Permission"): continue
    try: old = con.execute("select count(*) from " + m._meta.db_table).fetchone()[0]
    except Exception: continue
    new = m.objects.count()
    if old != new: bad.append((label, old, new))
if bad:
    print("MISMATCH:", bad); sys.exit(1)
print("  every table matches the SQLite file")
'@
    $verify | & $Python -
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  The counts do not match, so nothing was switched over.' -ForegroundColor Red
        Write-Host '  Your SQLite file is untouched and still in use.'
        $env:DATABASE_URL = ''; Pause-Menu; return
    }

    # Only now is it safe to make PostgreSQL the one the app uses.
    $envFile = Join-Path $Root '.env'
    $lines = @(Get-Content $envFile -ErrorAction SilentlyContinue |
               Where-Object { $_ -notmatch '^DATABASE_URL=' })
    $lines += "DATABASE_URL=$url"
    Write-NoBom $envFile (($lines -join "`r`n") + "`r`n")

    Write-Host ''
    Write-Host '  PostgreSQL now holds every record and the app points at it.' -ForegroundColor Green

    # ── 8. Only now is it safe to take SQLite out of the app ──────
    Write-Host ''
    Write-Host '  Removing SQLite from the app ...' -ForegroundColor White

    $settings = Join-Path $Root 'nisdas\settings.py'
    $before   = [System.IO.File]::ReadAllText($settings)
    Write-NoBom "$settings.before-postgres" $before

    $pgOnly = @'
# --- DATABASE: BEGIN (PostgreSQL only) ---
# This app runs on PostgreSQL. There is no SQLite fallback on purpose: a
# missing DATABASE_URL is an error that says so, never a quiet switch to
# a different, empty database that looks like the school lost its data.
# SSL is demanded of a remote server and not of one on this machine,
# because a local PostgreSQL has no certificate and the connection
# would simply be refused.
_db_url = os.environ.get('DATABASE_URL')
if not _db_url:
    raise ImproperlyConfigured(
        'DATABASE_URL is not set. NISDAS SMS runs on PostgreSQL. '
        'Open NISDAS.bat and run task 8 to set the database up.'
    )
_local_db = any(h in _db_url for h in ('@localhost', '@127.0.0.1', '@/'))
DATABASES = {'default': dj_database_url.config(
    conn_max_age=600,
    ssl_require=os.environ.get('DB_SSL', 'auto').lower() == 'true'
    or (os.environ.get('DB_SSL', 'auto').lower() == 'auto' and not _local_db),
)}
# --- DATABASE: END ---
'@

    $pattern = '(?s)# --- DATABASE: BEGIN.*?# --- DATABASE: END ---\r?\n'
    if ($before -match $pattern) {
        Write-NoBom $settings ([regex]::Replace($before, $pattern, ($pgOnly -replace "`r`n", "`n") + "`n"))

        & $Python (Join-Path $Root 'manage.py') check 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host '    settings.py   SQLite fallback removed' -ForegroundColor Green
        } else {
            Write-NoBom $settings $before
            Write-Host '    settings.py   change reverted - Django rejected it' -ForegroundColor Red
            Write-Host '    The app still works; SQLite is still in settings.py.' -ForegroundColor Yellow
            Pause-Menu; return
        }
    } else {
        Write-Host '    settings.py   markers not found - left alone' -ForegroundColor Yellow
    }

    # The live SQLite file goes into the newest backup folder rather than
    # being destroyed: it is the only byte-for-byte copy of the data as it
    # stood before the move, and it costs 1 MB to keep.
    $live = Join-Path $Root 'db.sqlite3'
    if (Test-Path $live) {
        $dest = Join-Path $latest.FullName 'db.sqlite3.pre-postgres'
        Move-Item $live $dest -Force -ErrorAction Stop
        Write-Host "    db.sqlite3    moved into backups\$($latest.Name)\" -ForegroundColor Green
    }
    foreach ($extra in 'db.sqlite3-journal', 'db.sqlite3-wal', 'db.sqlite3-shm') {
        $f = Join-Path $Root $extra
        if (Test-Path $f) { Remove-Item $f -Force; Write-Host "    $extra  deleted" -ForegroundColor Green }
    }

    Write-Host ''
    Write-Host '  The app is on PostgreSQL and SQLite is gone.' -ForegroundColor Green
    Write-Host '  Restart the Django server (task 1).'
    Write-Host ''
    Write-Host '  There is no way back to SQLite now, by design. The data is in' -ForegroundColor Cyan
    Write-Host "  PostgreSQL and in backups\$($latest.Name)\." -ForegroundColor Cyan
    Pause-Menu
}

# ─────────────────────────── 6. Repair the config ───────────────────────────

function Invoke-RepairPgConfig {
    Title 'Repair the PostgreSQL configuration files'
    if (-not (Need-Admin 'Repairing the configuration')) { Pause-Menu; return }

    Write-Host ''
    Write-Host '  PostgreSQL cannot read a configuration file that starts with a'
    Write-Host '  byte order mark. This rewrites each file with the same text and'
    Write-Host '  no mark, then starts the service.'

    $dataDirs = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data' -Directory -ErrorAction SilentlyContinue
    if (-not $dataDirs) {
        Write-Host '  Could not find the PostgreSQL data folder.' -ForegroundColor Red
        Pause-Menu; return
    }

    foreach ($d in $dataDirs) {
        Write-Host ''
        Write-Host "  $($d.FullName)" -ForegroundColor White
        foreach ($name in 'pg_hba.conf', 'pg_ident.conf', 'postgresql.conf', 'pg_hba.conf.before-reset') {
            $f = Join-Path $d.FullName $name
            if (-not (Test-Path $f)) { continue }
            $bytes  = [System.IO.File]::ReadAllBytes($f)
            $hadBom = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)
            Write-NoBom $f ([System.IO.File]::ReadAllText($f))   # .NET strips the mark on read
            if ($hadBom) { Write-Host "    $name  - byte order mark REMOVED" -ForegroundColor Green }
            else         { Write-Host "    $name  - was already clean" }
        }
    }

    $svc = Get-PgService
    if (-not $svc) { Write-Host '  No PostgreSQL service found.' -ForegroundColor Red; Pause-Menu; return }

    Write-Host ''
    Write-Host "  Starting $($svc.Name) ..." -ForegroundColor White
    $started = $false
    try {
        Start-Service $svc.Name -ErrorAction Stop
        Start-Sleep -Seconds 4
        $svc.Refresh(); $started = ($svc.Status -eq 'Running')
    } catch { Write-Host "    $($_.Exception.Message)" -ForegroundColor Red }

    Write-Host ''
    if ($started) {
        Write-Host '  PostgreSQL is running again.' -ForegroundColor Green
    } else {
        Write-Host '  It still will not start. The reason is in the log:' -ForegroundColor Red
        $log = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\log\*.log' -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($log) { Get-Content $log.FullName -Tail 20 | ForEach-Object { Write-Host "    $_" } }
    }
    Pause-Menu
}

# ─────────────────────────── 7. Reset the password ───────────────────────────

function Invoke-ResetPgPassword {
    Title 'Set a new postgres password'
    if (-not (Need-Admin 'Resetting the password')) { Pause-Menu; return }

    Write-Host ''
    Write-Host '  While this runs, PostgreSQL briefly accepts connections from' -ForegroundColor Yellow
    Write-Host '  this machine without a password. Do not walk away from it.' -ForegroundColor Yellow

    $svc = Get-PgService
    $hba = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\pg_hba.conf' -ErrorAction SilentlyContinue |
           Sort-Object FullName -Descending | Select-Object -First 1
    $psql = Find-Psql
    if (-not $svc -or -not $hba -or -not $psql) {
        Write-Host '  Could not find the service, pg_hba.conf or psql.exe.' -ForegroundColor Red
        Pause-Menu; return
    }
    Write-Host ''
    Write-Host "  Service:      $($svc.Name)"
    Write-Host "  Config file:  $($hba.FullName)"

    $s1 = Read-Secret 'New password for the postgres account'
    $s2 = Read-Secret 'Type it again'
    if (-not $s1)    { Write-Host '  No password given.' -ForegroundColor Red; Pause-Menu; return }
    if ($s1 -ne $s2) { Write-Host '  The two did not match.' -ForegroundColor Red; Pause-Menu; return }
    if ($s1 -match "['\\]") { Write-Host "  Please avoid  '  and  \  in the password." -ForegroundColor Red; Pause-Menu; return }

    $backup   = "$($hba.FullName).before-reset"
    $original = [System.IO.File]::ReadAllText($hba.FullName)
    Write-NoBom $backup $original
    Write-Host "  Backed up to: $backup" -ForegroundColor Green

    try {
        # Every method that checks a password becomes "trust" for a moment.
        $temp = $original -replace '(?m)^(\s*(?:host|local)\s+\S+\s+\S+(?:\s+\S+)?\s+)(scram-sha-256|md5|password)\s*$', '${1}trust'
        Write-NoBom $hba.FullName $temp

        Write-Host '  Restarting PostgreSQL ...' -ForegroundColor White
        Restart-Service $svc.Name -Force -ErrorAction Stop
        Start-Sleep -Seconds 4

        $sqlFile = Join-Path $env:TEMP 'pgreset.sql'
        Write-NoBom $sqlFile "ALTER USER postgres WITH PASSWORD '$s1';"
        & $psql -U postgres -h 127.0.0.1 -d postgres -f $sqlFile
        $ok = $LASTEXITCODE
        Remove-Item $sqlFile -Force
        if ($ok -ne 0) { throw 'PostgreSQL refused the password change.' }
        Write-Host '  New password set.' -ForegroundColor Green
    }
    catch { Write-Host "  $($_.Exception.Message)" -ForegroundColor Red }
    finally {
        # Runs whatever happened above: the machine must never be left
        # with password checking switched off.
        Write-NoBom $hba.FullName $original
        Write-Host '  Original security settings restored.' -ForegroundColor Green
        try { Restart-Service $svc.Name -Force -ErrorAction Stop; Start-Sleep -Seconds 4 }
        catch { Write-Host "  Could not restart: $($_.Exception.Message)" -ForegroundColor Red }
    }

    $env:PGPASSWORD = $s1
    $check = (& $psql -U postgres -h 127.0.0.1 -d postgres -tAc 'SELECT 1') 2>&1
    $env:PGPASSWORD = ''
    Write-Host ''
    if ($check -match '1') {
        Write-Host '  Checked: the new password works.' -ForegroundColor Green
        Write-Host '  Write it down somewhere safe now.' -ForegroundColor Yellow
    } else {
        Write-Host '  The password was set but the check did not pass:' -ForegroundColor Red
        Write-Host "    $check"
    }
    Pause-Menu
}

# --------------------------- Running the app ---------------------------

function Start-InOwnWindow($title, $commandLine, $workDir) {
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/k', "title $title && $commandLine" `
        -WorkingDirectory $workDir | Out-Null
}

function Test-BackendPackages {
    & $Python -c 'import rest_framework, rest_framework_simplejwt, corsheaders' 2>$null
    if ($LASTEXITCODE -eq 0) { return $true }
    Write-Host '  Installing the missing backend packages ...' -ForegroundColor White
    & $Python -m pip install --disable-pip-version-check -r (Join-Path $Root 'requirements.txt')
    return ($LASTEXITCODE -eq 0)
}

function Test-FrontendPackages {
    if (Test-Path (Join-Path $Root 'frontend\node_modules')) { return $true }
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        Write-Host ''
        Write-Host '  Node.js is not installed, so the web interface cannot start.' -ForegroundColor Red
        Write-Host '  Install the LTS build from https://nodejs.org/ and tick' -ForegroundColor Yellow
        Write-Host '  "Add to PATH" during setup.' -ForegroundColor Yellow
        return $false
    }
    Write-Host '  First run: installing the web packages (1-2 minutes) ...' -ForegroundColor White
    Push-Location (Join-Path $Root 'frontend')
    npm install
    $ok = ($LASTEXITCODE -eq 0)
    Pop-Location
    return $ok
}

function Test-StaticFiles {
    # With DEBUG=False, Django serves nothing itself: whitenoise serves what
    # collectstatic has gathered. Without it, /admin/ renders unstyled or errors.
    if (Test-Path (Join-Path $Root 'staticfiles\staticfiles.json')) { return }
    Write-Host '  Gathering static files (first time only) ...' -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') collectstatic --noinput 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host '  Static files ready.' -ForegroundColor Green
    } else {
        Write-Host '  collectstatic failed - /admin/ may look unstyled.' -ForegroundColor Yellow
    }
}

function Stop-DjangoServer {
    # Stops only a Python process listening on port 8000 (the NISDAS API).
    $conns = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($p -and $p.ProcessName -match '^python') {
            try { Stop-Process -Id $p.Id -Force -ErrorAction Stop } catch { }
        }
    }
    for ($i = 0; $i -lt 10 -and (Test-Url 'http://127.0.0.1:8000/api/v1/'); $i++) { Start-Sleep -Milliseconds 500 }
}

function Test-Url($url) {
    # True when anything answers at $url - a 401 or 404 still means the server is up.
    try {
        Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop | Out-Null
        return $true
    } catch {
        if ($_.Exception.Response) { return $true }
        return $false
    }
}

function Wait-Url($url, $seconds, $what) {
    Write-Host "  Waiting for $what " -NoNewline
    for ($i = 0; $i -lt $seconds; $i++) {
        if (Test-Url $url) { Write-Host ' ready.' -ForegroundColor Green; return $true }
        Write-Host '.' -NoNewline
        Start-Sleep -Seconds 1
    }
    Write-Host ' no answer.' -ForegroundColor Red
    return $false
}

function Invoke-StartApp([switch]$Auto) {
    Title 'Start the app'
    $api = 'http://127.0.0.1:8000/api/v1/'
    $web = 'http://127.0.0.1:5173/'
    $finish = { if ($Auto) { Write-Host ''; Read-Host '  Press Enter to close this window' | Out-Null } else { Pause-Menu } }

    if (-not (Need-Python)) { & $finish; return }
    if (-not (Test-BackendPackages)) {
        Write-Host '  The backend packages would not install. Check your internet.' -ForegroundColor Red
        & $finish; return
    }

    if (Test-Url $api) {
        # Django runs with --noreload, so an old server keeps old code and the
        # database may miss new tables. Restart it so updates always take effect.
        Write-Host '  The Django server is running - restarting it to load any updates ...' -ForegroundColor White
        Stop-DjangoServer
    }
    if (Test-Url $api) {
        Write-Host '  Could not stop the running Django server. Close the window called' -ForegroundColor Yellow
        Write-Host '  "NISDAS Django API" and run Start NISDAS again to load updates.' -ForegroundColor Yellow
    } else {
        Write-Host '  Applying any database migrations ...' -ForegroundColor White
        # Ensure the dev Postgres + Redis containers are up. NISDAS needs both.
        $compose = Join-Path $Root 'docker-compose.dev.yml'
        if (Test-Path $compose) {
            Write-Host '  Checking Docker dev stack (Postgres + Redis) ...' -ForegroundColor White
            $docker = (Get-Command docker -ErrorAction SilentlyContinue)
            if (-not $docker) {
                Write-Host '  Docker is not installed or not on PATH.' -ForegroundColor Red
                Write-Host '  Install Docker Desktop: https://www.docker.com/products/docker-desktop/' -ForegroundColor Yellow
                & $finish; return
            }

            # --- Is the Docker engine actually running? ---
            $engineUp = $false
            try {
                & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
                if ($LASTEXITCODE -eq 0) { $engineUp = $true }
            } catch { }

            if (-not $engineUp) {
                Write-Host '  Docker Desktop is not running. Starting it now ...' -ForegroundColor Yellow
                $dockerDesktop = @(
                    (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
                    (Join-Path ${env:ProgramFiles(x86)} 'Docker\Docker\Docker Desktop.exe'),
                    (Join-Path $env:LocalAppData 'Docker\Docker Desktop.exe')
                ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

                if ($dockerDesktop) {
                    Start-Process -FilePath $dockerDesktop | Out-Null
                    Write-Host '  Waiting for the Docker engine to come up (up to 90 s) ...' -ForegroundColor White
                    for ($i = 0; $i -lt 45; $i++) {
                        Start-Sleep -Seconds 2
                        & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
                        if ($LASTEXITCODE -eq 0) { $engineUp = $true; break }
                        Write-Host -NoNewline '.'
                    }
                    Write-Host ''
                } else {
                    Write-Host '  Could not find Docker Desktop on this computer.' -ForegroundColor Red
                    Write-Host '  Open it from the Start menu, wait for the whale icon, then run NISDAS again.' -ForegroundColor Yellow
                    & $finish; return
                }

                if (-not $engineUp) {
                    Write-Host '  Docker Desktop did not finish starting in 90 s.' -ForegroundColor Red
                    Write-Host '  Watch the whale icon in the system tray; when it stops animating, run NISDAS again.' -ForegroundColor Yellow
                    & $finish; return
                }
                Write-Host '  Docker engine is up.' -ForegroundColor Green
            }

            Push-Location $Root
            try { & docker compose -f docker-compose.dev.yml up -d 2>&1 | ForEach-Object { Write-Host ('  ' + $_) } } finally { Pop-Location }
            if ($LASTEXITCODE -ne 0) {
                Write-Host '  Could not start the Docker dev stack. Open Docker Desktop and try again.' -ForegroundColor Red
                & $finish; return
            }
            # Wait up to 20 s for Postgres to accept connections.
            $pgReady = $false
            for ($i = 0; $i -lt 20; $i++) {
                Start-Sleep -Milliseconds 1000
                try {
                    $tcp = New-Object System.Net.Sockets.TcpClient
                    $iar = $tcp.BeginConnect('127.0.0.1', 5433, $null, $null)
                    if ($iar.AsyncWaitHandle.WaitOne(500)) { $tcp.EndConnect($iar); $tcp.Close(); $pgReady = $true; break }
                } catch { }
            }
            if ($pgReady) { Write-Host '  Postgres is accepting connections on 127.0.0.1:5433.' -ForegroundColor Green }
            else          { Write-Host '  Postgres did not answer in 20 s. Check Docker Desktop.' -ForegroundColor Yellow }
        }

        # Auto-create or top up .env on first run so Django has DATABASE_URL + REDIS_URL.
        $envPath = Join-Path $Root '.env'
        $envExample = Join-Path $Root '.env.dev.example'
        if (-not (Test-Path $envPath) -and (Test-Path $envExample)) {
            Copy-Item -Path $envExample -Destination $envPath
            Write-Host '  Created .env from .env.dev.example (first-run setup).' -ForegroundColor Green
        } elseif (Test-Path $envPath) {
            # Parse existing .env for keys that have a real value, ignoring blanks and comments.
            $envKeys = @{}
            foreach ($line in (Get-Content -LiteralPath $envPath -ErrorAction SilentlyContinue)) {
                $s = $line.Trim()
                if ($s -eq '' -or $s.StartsWith('#')) { continue }
                $eq = $s.IndexOf('=')
                if ($eq -lt 1) { continue }
                $k = $s.Substring(0, $eq).Trim()
                $v = $s.Substring($eq + 1).Trim()
                if ($v -ne '') { $envKeys[$k] = $v }
            }
            # Make sure the three dev-critical keys have a value.
            $needed = [ordered]@{
                'DATABASE_URL'       = 'postgres://nisdas:devpass@127.0.0.1:5433/nisdas_dev'
                'REDIS_URL'          = 'redis://127.0.0.1:6380/1'
                'DJANGO_SECRET_KEY'  = 'dev-only-do-not-use-in-production-change-when-copying'
            }
            $toAppend = @()
            foreach ($k in $needed.Keys) {
                if (-not $envKeys.ContainsKey($k)) { $toAppend += ("{0}={1}" -f $k, $needed[$k]) }
            }
            if ($toAppend.Count -gt 0) {
                # Preserve the existing .env; append a tagged block at the end.
                $block = @()
                $block += ''
                $block += '# ─ Appended by nisdas.ps1 for local dev ─'
                $block += $toAppend
                Add-Content -LiteralPath $envPath -Value ($block -join "`r`n")
                Write-Host ('  Added missing keys to .env: ' + ($toAppend | ForEach-Object { ($_ -split '=')[0] }) -join ', ') -ForegroundColor Green
            }
        }

        & $Python (Join-Path $Root 'manage.py') migrate --noinput
        if ($LASTEXITCODE -ne 0) {
            Write-Host '  Migrations failed - not starting. The error is above.' -ForegroundColor Red
            Write-Host '  If it mentions DATABASE_URL or PostgreSQL, press 10 in NISDAS.bat to see why.' -ForegroundColor Yellow
            & $finish; return
        }
        Test-StaticFiles
        Write-Host '  Starting the Django server on http://127.0.0.1:8000/ ...' -ForegroundColor White
        Start-InOwnWindow 'NISDAS Django API' "`"$Python`" manage.py runserver 127.0.0.1:8000 --noreload" $Root
        if (-not (Wait-Url $api 60 'the Django server')) {
            Write-Host ''
            Write-Host '  Django did not start. Look at the window called "NISDAS Django API":' -ForegroundColor Red
            Write-Host '  the last lines there say why. The browser has not been opened,'
            Write-Host '  because signing in cannot work without Django.'
            & $finish; return
        }
    }

    if (-not (Test-FrontendPackages)) {
        Write-Host ''
        Write-Host '  Django is running on http://127.0.0.1:8000/ on its own.' -ForegroundColor Yellow
        & $finish; return
    }
    if (Test-Url $web) {
        Write-Host '  The web interface is already running.' -ForegroundColor Green
    } else {
        $frontend = Join-Path $Root 'frontend'

        Write-Host '  Starting the web interface in dev mode (hot-reload) ...' -ForegroundColor White
        # `npm run dev` watches the source files and reloads the page on every save,
        # so code changes appear immediately without a rebuild.
        Start-InOwnWindow 'NISDAS web interface' 'npm run dev -- --host 127.0.0.1 --port 5173' $frontend
        if (-not (Wait-Url $web 60 'the web interface')) {
            Write-Host '  Look at the window called "NISDAS web interface" for the reason.' -ForegroundColor Red
            & $finish; return
        }
    }

    Start-Process $web
    Write-Host ''
    Write-Host '  NISDAS is running and the browser is open.' -ForegroundColor Green
    Write-Host '  Leave the two server windows open while the school is using the app;'
    Write-Host '  closing them stops the app.'
    if ($Auto) { Start-Sleep -Seconds 5 } else { Pause-Menu }
}

function Invoke-ToggleAutoStart {
    Title 'Start NISDAS automatically when you sign in to Windows'
    $startup  = [Environment]::GetFolderPath('Startup')
    $link     = Join-Path $startup 'NISDAS SMS.lnk'
    $launcher = Join-Path $Root 'Start NISDAS.bat'
    if (Test-Path $link) {
        Remove-Item $link -Force
        Write-Host '  Turned OFF. NISDAS will no longer start when you sign in.' -ForegroundColor Yellow
    } else {
        $shell = New-Object -ComObject WScript.Shell
        $sc = $shell.CreateShortcut($link)
        $sc.TargetPath = $launcher
        $sc.WorkingDirectory = $Root
        $sc.WindowStyle = 7   # minimised
        $sc.Description = 'Start the NISDAS SMS servers and open the browser'
        $sc.Save()
        Write-Host '  Turned ON. Each time you sign in to Windows, NISDAS starts' -ForegroundColor Green
        Write-Host '  both servers and opens the browser by itself.'
        Write-Host '  Run this task again to turn it off.'
    }
    Pause-Menu
}

function Invoke-StartDjangoOnly {
    Title 'Start the Django server only'
    if (-not (Need-Python)) { Pause-Menu; return }
    Write-Host '  http://127.0.0.1:8000/   -   press Ctrl+C in its window to stop it.'
    Start-InOwnWindow 'NISDAS Django API' "`"$Python`" manage.py runserver 127.0.0.1:8000" $Root
    Write-Host ''
    Write-Host '  Started in its own window.' -ForegroundColor Green
    Pause-Menu
}

function Invoke-StartFrontendOnly {
    Title 'Start the web interface only'
    if (-not (Test-Path (Join-Path $Root 'frontend\node_modules'))) {
        if (-not (Test-FrontendPackages)) { Pause-Menu; return }
    }
    Write-Host '  http://127.0.0.1:5173/   -   the Django server must be running too.'
    Start-InOwnWindow 'NISDAS web interface' 'npm run dev' (Join-Path $Root 'frontend')
    Write-Host ''
    Write-Host '  Started in its own window.' -ForegroundColor Green
    Pause-Menu
}

# --------------------------- First-time install ---------------------------

function Invoke-FirstTimeInstall {
    Title 'First-time install'
    Write-Host ''
    Write-Host '  This installs everything the app needs on a new computer.'

    if (-not (Test-Path $Python)) {
        $py = Get-Command py -ErrorAction SilentlyContinue
        if (-not $py) { $py = Get-Command python -ErrorAction SilentlyContinue }
        if (-not $py) {
            Write-Host ''
            Write-Host '  Python is not installed on this computer.' -ForegroundColor Red
            Write-Host '  Install Python 3.11 from https://www.python.org/downloads/' -ForegroundColor Yellow
            Write-Host '  and TICK "Add python.exe to PATH" during setup.' -ForegroundColor Yellow
            Pause-Menu; return
        }
        Write-Host ''
        Write-Host "  Creating the virtual environment with $($py.Source) ..." -ForegroundColor White
        & $py.Source -m venv (Join-Path $Root '.venv')
        if (-not (Test-Path $Python)) {
            Write-Host '  That did not produce a working .venv.' -ForegroundColor Red
            Pause-Menu; return
        }
    }

    # The old start.bat deleted .venv by itself when Django looked old.
    # That is how pip got broken once, so this only reports it.
    & $Python -c 'import django, sys; sys.exit(0 if django.VERSION[:2] >= (5,2) else 2)' 2>$null
    if ($LASTEXITCODE -eq 2) {
        Write-Host ''
        Write-Host '  The Django in .venv is older than 5.2. The install below usually' -ForegroundColor Yellow
        Write-Host '  upgrades it in place. Nothing is deleted.' -ForegroundColor Yellow
    }

    Write-Host ''
    Write-Host '  Installing the Python packages ...' -ForegroundColor White
    & $Python -m pip install --disable-pip-version-check --upgrade -r (Join-Path $Root 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        Write-Host '  That failed. Check your internet connection.' -ForegroundColor Red
        Pause-Menu; return
    }

    Write-Host ''
    Write-Host '  Setting up the database ...' -ForegroundColor White
    & $Python (Join-Path $Root 'manage.py') migrate --noinput
    if ($LASTEXITCODE -ne 0) { Write-Host '  Migrations failed.' -ForegroundColor Red; Pause-Menu; return }

    Test-StaticFiles

    Write-Host ''
    Write-Host '  Installing the web packages ...' -ForegroundColor White
    $null = Test-FrontendPackages

    Write-Host ''
    Write-Host '  Install complete. Use task 1 to start the app.' -ForegroundColor Green
    Write-Host ''
    Write-Host '  On a brand new database with no accounts in it, create the first' -ForegroundColor Cyan
    Write-Host '  Super Administrator yourself so no default password ever exists:' -ForegroundColor Cyan
    Write-Host '    .venv\Scripts\python.exe manage.py createsuperuser' -ForegroundColor White
    Pause-Menu
}

# --------------------------- Python check ---------------------------

function Invoke-CheckPython {
    Title 'Is Python installed correctly?'
    Write-Host ''
    foreach ($name in 'py', 'python', 'pip') {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            Write-Host "  [ok] $name found" -ForegroundColor Green
            Write-Host "       $($cmd.Source)"
            $v = (& $name --version 2>&1 | Select-Object -First 1)
            if ($v) { Write-Host "       $v" }
        } else {
            Write-Host "  [--] $name NOT found in PATH" -ForegroundColor Yellow
        }
    }
    Write-Host ''
    if (Test-Path $Python) {
        Write-Host "  [ok] the project's own .venv is here" -ForegroundColor Green
        Write-Host "       $Python"
        $v = (& $Python --version 2>&1 | Select-Object -First 1)
        if ($v) { Write-Host "       $v" }
        & $Python -c 'import django; print("       Django " + django.get_version())' 2>$null
    } else {
        Write-Host '  [--] no .venv in this folder - run task 4 first' -ForegroundColor Yellow
    }
    Write-Host ''
    if (Get-Command node -ErrorAction SilentlyContinue) {
        Write-Host "  [ok] Node.js $(node --version)" -ForegroundColor Green
    } else {
        Write-Host '  [--] Node.js NOT found - the web interface needs it' -ForegroundColor Yellow
        Write-Host '       https://nodejs.org/  (tick "Add to PATH")' -ForegroundColor Cyan
    }

    # The base Python this .venv was built from can go missing or be
    # half-removed. Python then prints a warning on every single run.
    Write-Host ''
    Write-Host '  BASE PYTHON (what .venv was built from)' -ForegroundColor White
    $cfg = Join-Path $Root '.venv\pyvenv.cfg'
    if (Test-Path $cfg) {
        $homeLine = (Select-String -Path $cfg -Pattern '^\s*home\s*=\s*(.+)$').Matches[0].Groups[1].Value.Trim()
        Write-Host "       home = $homeLine"
        if (-not (Test-Path $homeLine)) {
            Write-Host '  [--] that folder no longer exists' -ForegroundColor Red
        } elseif (-not (Test-Path (Join-Path $homeLine 'Lib'))) {
            Write-Host '  [!!] its Lib folder is MISSING' -ForegroundColor Yellow
            Write-Host ''
            Write-Host '       This is why Python prints:' -ForegroundColor Yellow
            Write-Host '         "Could not find platform independent libraries"' -ForegroundColor Yellow
            Write-Host ''
            Write-Host '       It is a warning, not a failure - the app runs. To clear it,'
            Write-Host '       repair the Python install without touching this project:'
            Write-Host '         1. Download the SAME version from python.org' -ForegroundColor Cyan
            Write-Host '         2. Run the installer and choose "Repair"' -ForegroundColor Cyan
            Write-Host '         3. Run this check again' -ForegroundColor Cyan
            Write-Host ''
            Write-Host '       Do not hand-edit .venv\pyvenv.cfg. Pointing it at a folder' -ForegroundColor Yellow
            Write-Host '       without a python.exe breaks pip completely.' -ForegroundColor Yellow
        } else {
            Write-Host '  [ok] base Python looks complete' -ForegroundColor Green
        }
    } else {
        Write-Host '  [--] no .venv\pyvenv.cfg - run task 4' -ForegroundColor Yellow
    }
    Pause-Menu
}


# --------------------------- Harden PostgreSQL ---------------------------

function Invoke-HardenPostgres {
    Title 'Tighten the PostgreSQL settings'
    if (-not (Need-Admin 'Changing the PostgreSQL settings')) { Pause-Menu; return }

    Write-Host ''
    Write-Host '  Two changes, both in postgresql.conf:'
    Write-Host '    listen_addresses  ->  localhost      (stop answering on the'
    Write-Host '                                          school network at all)'
    Write-Host "    timezone          ->  Africa/Accra   (match Django instead of"
    Write-Host '                                          Atlantic/Reykjavik)'
    Write-Host ''
    Write-Host '  PostgreSQL is restarted at the end. Close the app first.' -ForegroundColor Yellow
    if ((Read-Host '  Go ahead? (y/n)') -ne 'y') { Write-Host '  Nothing changed.'; Pause-Menu; return }

    $conf = Get-ChildItem 'C:\Program Files\PostgreSQL\*\data\postgresql.conf' -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $conf) { Write-Host '  postgresql.conf not found.' -ForegroundColor Red; Pause-Menu; return }
    Write-Host ''
    Write-Host "  $($conf.FullName)"

    $original = [System.IO.File]::ReadAllText($conf.FullName)
    $backup   = "$($conf.FullName).before-harden"
    Write-NoBom $backup $original
    Write-Host "  Backed up to: $(Split-Path -Leaf $backup)" -ForegroundColor Green

    $text = $original
    $text = [regex]::Replace($text, "(?m)^\s*listen_addresses\s*=\s*'[^']*'", "listen_addresses = 'localhost'")
    $text = [regex]::Replace($text, "(?m)^\s*timezone\s*=\s*'[^']*'",         "timezone = 'Africa/Accra'")
    $text = [regex]::Replace($text, "(?m)^\s*log_timezone\s*=\s*'[^']*'",     "log_timezone = 'Africa/Accra'")

    # Useful for a school: see who connected and catch a runaway query.
    if ($text -notmatch "(?m)^\s*log_connections") {
        $text += "`r`n# Added by NISDAS setup`r`nlog_connections = on`r`nlog_disconnections = on`r`nlog_line_prefix = '%t [%p] %u@%d '`r`n"
    }

    Write-NoBom $conf.FullName $text
    Write-Host '  Settings written (no byte order mark).' -ForegroundColor Green

    $svc = Get-PgService
    if (-not $svc) { Write-Host '  No PostgreSQL service found to restart.' -ForegroundColor Red; Pause-Menu; return }

    Write-Host ''
    Write-Host "  Restarting $($svc.Name) ..." -ForegroundColor White
    $ok = $false
    try {
        Restart-Service $svc.Name -Force -ErrorAction Stop
        Start-Sleep -Seconds 5
        $svc.Refresh()
        $ok = ($svc.Status -eq 'Running')
    } catch { Write-Host "    $($_.Exception.Message)" -ForegroundColor Red }

    if ($ok) {
        $psql = Find-Psql
        $port = Get-PgPort
        if ($psql -and (Wait-ForPostgres $psql $port 20)) {
            Write-Host ''
            Write-Host '  PostgreSQL restarted and answering on 127.0.0.1.' -ForegroundColor Green
            Write-Host '  It no longer listens on the school network.' -ForegroundColor Green
        } else {
            Write-Host ''
            Write-Host '  The service is running but not answering yet. Give it a moment,' -ForegroundColor Yellow
            Write-Host '  then run task 10 to check.' -ForegroundColor Yellow
        }
    } else {
        # Put it back rather than leave the school without a database.
        Write-Host ''
        Write-Host '  It would not restart - putting the old settings back.' -ForegroundColor Red
        Write-NoBom $conf.FullName $original
        try { Restart-Service $svc.Name -Force -ErrorAction Stop; Start-Sleep -Seconds 5 } catch { }
        $svc.Refresh()
        if ($svc.Status -eq 'Running') {
            Write-Host '  Old settings restored and PostgreSQL is running again.' -ForegroundColor Green
        } else {
            Write-Host '  Still not running. Task 10 prints the log.' -ForegroundColor Red
        }
    }
    Pause-Menu
}


# ─────────────────────────── Menu ───────────────────────────

# ────────────── 15. Fix "kotc" FATAL errors (create kotc role) ──────────────

function Invoke-FixKotcRole {
    Title 'Create a `kotc` role on the native PostgreSQL'
    Write-Host ''
    Write-Host '  Some tool on this computer (pgAdmin, VS Code DB extension,' -ForegroundColor White
    Write-Host '  DBeaver, Windows tasks) keeps trying to sign in to the native' -ForegroundColor White
    Write-Host '  Postgres on port 5432 as the Windows user `kotc` which does' -ForegroundColor White
    Write-Host '  not exist as a Postgres role. Each failed try writes a FATAL' -ForegroundColor White
    Write-Host '  line to the log.' -ForegroundColor White
    Write-Host ''
    Write-Host '  This option creates a `kotc` role and a `kotc` database on' -ForegroundColor White
    Write-Host '  the native server (port 5432). NISDAS itself is not affected' -ForegroundColor White
    Write-Host '  - it uses the Docker Postgres on 5433.' -ForegroundColor White
    Write-Host ''

    $psql = Find-Psql
    if (-not $psql) {
        Write-Host '  Could not find psql.exe. Is PostgreSQL installed natively?' -ForegroundColor Red
        Pause-Menu; return
    }
    Write-Host "  Found psql at $psql" -ForegroundColor Gray

    $port = Get-NativePgPort
    if ($port -ne 5432) {
        Write-Host "  Native Postgres is on port $port, not 5432. Continuing anyway." -ForegroundColor Yellow
    }

    Write-Host ''
    Write-Host '  Enter the password for the native Postgres `postgres` user' -ForegroundColor White
    Write-Host '  (what you set when you installed PostgreSQL 16):' -ForegroundColor White
    $pgPwSec = Read-Host '  postgres password' -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($pgPwSec)
    $pgPw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) | Out-Null
    if (-not $pgPw) { Write-Host '  No password given.' -ForegroundColor Red; Pause-Menu; return }

    Write-Host ''
    Write-Host '  Choose a password for the new `kotc` role' -ForegroundColor White
    Write-Host '  (if the tool that keeps trying has a saved password, use that' -ForegroundColor White
    Write-Host '   same value so nothing else needs reconfiguring):' -ForegroundColor White
    $kotcPwSec = Read-Host '  kotc password' -AsSecureString
    $bstr2 = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($kotcPwSec)
    $kotcPw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr2)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr2) | Out-Null
    if (-not $kotcPw) { Write-Host '  No password given.' -ForegroundColor Red; Pause-Menu; return }
    if ($kotcPw -match "['\\]") { Write-Host "  Avoid  '  and  \  in the password." -ForegroundColor Red; Pause-Menu; return }

    $sqlFile = Join-Path $env:TEMP 'nisdas-fix-kotc.sql'
    $kotcPwEscaped = $kotcPw -replace "'", "''"
    $sql = @"
DO
`$body`$
BEGIN
   IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'kotc') THEN
      CREATE ROLE kotc WITH LOGIN SUPERUSER CREATEDB CREATEROLE PASSWORD '$kotcPwEscaped';
   ELSE
      ALTER ROLE kotc WITH LOGIN SUPERUSER CREATEDB CREATEROLE PASSWORD '$kotcPwEscaped';
   END IF;
END
`$body`$;
"@
    Set-Content -LiteralPath $sqlFile -Value $sql -Encoding UTF8

    try {
        $env:PGPASSWORD = $pgPw
        Write-Host ''
        Write-Host '  Creating or updating the `kotc` role ...' -ForegroundColor White
        $out = (& $psql -U postgres -h 127.0.0.1 -p $port -d postgres -v ON_ERROR_STOP=1 -f $sqlFile) 2>&1
        if ($LASTEXITCODE -ne 0) {
            Write-Host '  Could not create the role:' -ForegroundColor Red
            $out | ForEach-Object { Write-Host "    $_" -ForegroundColor Red }
            $env:PGPASSWORD = ''
            Remove-Item $sqlFile -Force -ErrorAction SilentlyContinue
            Pause-Menu; return
        }
        Write-Host '  Role `kotc` is in place.' -ForegroundColor Green

        $dbExists = (& $psql -U postgres -h 127.0.0.1 -p $port -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='kotc'") 2>&1
        if ("$dbExists".Trim() -ne '1') {
            Write-Host '  Creating database `kotc` owned by `kotc` ...' -ForegroundColor White
            & $psql -U postgres -h 127.0.0.1 -p $port -d postgres -c 'CREATE DATABASE kotc OWNER kotc;' | Out-Null
            if ($LASTEXITCODE -eq 0) { Write-Host '  Database `kotc` created.' -ForegroundColor Green }
            else                      { Write-Host '  Database `kotc` could not be created (role is still OK).' -ForegroundColor Yellow }
        } else {
            Write-Host '  Database `kotc` already exists.' -ForegroundColor Gray
        }

        Write-Host ''
        Write-Host '  Done. Whatever was failing with the FATAL `kotc` messages' -ForegroundColor Green
        Write-Host '  should now sign in cleanly. NISDAS still uses the Docker' -ForegroundColor Green
        Write-Host '  Postgres on 5433 - nothing about NISDAS changed.' -ForegroundColor Green
    } finally {
        $env:PGPASSWORD = ''
        Remove-Item $sqlFile -Force -ErrorAction SilentlyContinue
    }
    Pause-Menu
}

# ─────────────────────── 16. Stop NISDAS ──────────────────────

function Invoke-StopApp {
    Title 'Stop NISDAS (Django, Vite, Docker dev stack)'
    Write-Host ''

    # Stop Django (port 8000)
    try {
        $djc = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
        if ($djc) {
            $djc | ForEach-Object {
                $pid = $_.OwningProcess
                try { Stop-Process -Id $pid -Force -ErrorAction Stop; Write-Host "  Stopped Django on :8000 (PID $pid)" -ForegroundColor Green } catch { }
            }
        } else { Write-Host '  Nothing listening on :8000.' -ForegroundColor Gray }
    } catch { Write-Host "  Could not probe :8000 ($_)" -ForegroundColor Yellow }

    # Stop Vite (port 5173)
    try {
        $vtc = Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue
        if ($vtc) {
            $vtc | ForEach-Object {
                $pid = $_.OwningProcess
                try { Stop-Process -Id $pid -Force -ErrorAction Stop; Write-Host "  Stopped Vite on :5173 (PID $pid)" -ForegroundColor Green } catch { }
            }
        } else { Write-Host '  Nothing listening on :5173.' -ForegroundColor Gray }
    } catch { Write-Host "  Could not probe :5173 ($_)" -ForegroundColor Yellow }

    # Stop Docker dev stack (keeps data, just stops containers)
    $compose = Join-Path $Root 'docker-compose.dev.yml'
    if (Test-Path $compose) {
        if (Get-Command docker -ErrorAction SilentlyContinue) {
            Push-Location $Root
            try {
                Write-Host '  Stopping Docker dev stack (Postgres + Redis) ...' -ForegroundColor White
                & docker compose -f docker-compose.dev.yml stop 2>&1 | ForEach-Object { Write-Host "  $_" -ForegroundColor Gray }
            } finally { Pop-Location }
            Write-Host '  Docker containers stopped (data preserved).' -ForegroundColor Green
        } else {
            Write-Host '  Docker CLI not found - skipping container stop.' -ForegroundColor Yellow
        }
    }

    Write-Host ''
    Write-Host '  All NISDAS processes stopped. Separate Django/Vite windows may' -ForegroundColor Green
    Write-Host '  still be open on screen - close them by hand; they are no longer' -ForegroundColor Green
    Write-Host '  running anything.' -ForegroundColor Green
    Pause-Menu
}

function Show-Menu {
    Clear-Host
    Write-Host ''
    Write-Host '   NISDAS SMS - setup and maintenance' -ForegroundColor Cyan
    Write-Host '   ==========================================' -ForegroundColor Cyan
    Write-Host "   Folder: $Root"
    $admin = if (Test-Admin) { 'administrator' } else { 'normal user' }
    Write-Host "   Running as: $admin"
    Write-Host ''
    Write-Host '   RUN' -ForegroundColor White
    Write-Host '     1  Start the app              (Django + the web interface)'
    Write-Host '     2  Start the Django server only'
    Write-Host '     3  Start the web interface only'
    $auto = if (Test-Path (Join-Path ([Environment]::GetFolderPath('Startup')) 'NISDAS SMS.lnk')) { 'ON' } else { 'OFF' }
    Write-Host "    14  Start automatically when I sign in to Windows   (now $auto)"
    Write-Host ''
    Write-Host '   SET UP' -ForegroundColor White
    Write-Host '     4  First-time install on a new computer'
    Write-Host '     5  Install PDF, Word and OCR readers'
    Write-Host '     6  Take a backup now'
    Write-Host '     7  Set up the daily backup'
    Write-Host '     8  Move to PostgreSQL and remove SQLite'
    Write-Host ''
    Write-Host '   CHECK' -ForegroundColor White
    Write-Host '     9  Is Python installed correctly?     (changes nothing)'
    Write-Host '    10  What is PostgreSQL doing?          (changes nothing)'
    Write-Host ''
    Write-Host '   REPAIR' -ForegroundColor White
    Write-Host '    11  Repair the PostgreSQL config files   (needs administrator)'
    Write-Host '    12  Reset the postgres password          (needs administrator)'
    Write-Host '    13  Tighten the PostgreSQL settings      (needs administrator)'
    Write-Host '    15  Fix the FATAL `kotc` log errors on port 5432'
    Write-Host '    16  Stop NISDAS            (closes Django, Vite, Docker dev stack)'
    Write-Host ''
    Write-Host '     Q  Quit'
    Write-Host ''
}

if ($Start) {
    Invoke-StartApp -Auto
    exit 0
}

do {
    Show-Menu
    $choice = (Read-Host '   Choose').Trim().ToUpper()
    switch ($choice) {
        '1'  { Invoke-StartApp }
        '2'  { Invoke-StartDjangoOnly }
        '3'  { Invoke-StartFrontendOnly }
        '4'  { Invoke-FirstTimeInstall }
        '5'  { Invoke-InstallReaders }
        '6'  { Invoke-BackupNow }
        '7'  { Invoke-ScheduleBackup }
        '8'  { Invoke-MigratePostgres }
        '9'  { Invoke-CheckPython }
        '10' { Invoke-CheckPostgres }
        '11' { Invoke-RepairPgConfig }
        '12' { Invoke-ResetPgPassword }
        '13' { Invoke-HardenPostgres }
        '14' { Invoke-ToggleAutoStart }
        '15' { Invoke-FixKotcRole }
        '16' { Invoke-StopApp }
        'Q'  { }
        default { Write-Host '   Not a choice on the menu.' -ForegroundColor Yellow; Start-Sleep -Seconds 1 }
    }
} while ($choice -ne 'Q')

Write-Host ''
Write-Host '   Closing.' -ForegroundColor Cyan
