# -----------------------------------------------------------------------
#  NISDAS User & Lockout Management
#  Interactive PowerShell script for common sign-in fixes
#  Run from C:\dev\nisdassch  ->  .\nisdas-users.ps1
# -----------------------------------------------------------------------

$ErrorActionPreference = 'Continue'   # don't silently die on a non-terminating cmdlet error
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = 'utf-8'

Write-Host 'NISDAS Users script loading...' -ForegroundColor DarkGray

$Root = $PSScriptRoot
if (-not $Root) { $Root = (Get-Location).Path }
Set-Location $Root

function Title($t) {
    Clear-Host
    Write-Host ''
    Write-Host ('=' * 72) -ForegroundColor DarkCyan
    Write-Host ("  NISDAS Users  |  " + $t) -ForegroundColor Cyan
    Write-Host ('=' * 72) -ForegroundColor DarkCyan
    Write-Host ''
}

function Pause-Menu { Write-Host ''; Read-Host 'Press Enter to return to the menu' | Out-Null }

function Get-VenvPython {
    $p = Join-Path $Root '.venv\Scripts\python.exe'
    if (Test-Path $p) { return $p }
    $p2 = Join-Path $Root 'venv\Scripts\python.exe'
    if (Test-Path $p2) { return $p2 }
    return $null
}

function Run-DjangoShell($pythonCode) {
    $py = Get-VenvPython
    if (-not $py) {
        Write-Host "  .venv not found in $Root" -ForegroundColor Red
        Write-Host "  Run NISDAS.bat once first to build the venv." -ForegroundColor Yellow
        return
    }
    # Write a standalone Python script that boots Django, then run it directly.
    # Bypasses manage.py shell (no interactive REPL misparsing multi-line code)
    # and bypasses -c (no cmd.exe splitting on | or "). UTF-8 NO BOM.
    $header = @"
import os, sys, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'nisdas.settings')
sys.path.insert(0, r'$Root')
django.setup()

"@
    $full = $header + $pythonCode

    $tmpPy = Join-Path $env:TEMP ("nisdas_users_" + [guid]::NewGuid().ToString("N") + ".py")
    try {
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($tmpPy, $full, $utf8NoBom)
        & $py $tmpPy
    } finally {
        Remove-Item $tmpPy -ErrorAction SilentlyContinue
    }
}

# --------------------------- Actions ---------------------------

function Invoke-ListUsers {
    Title 'List all users'
    $code = @'
from accounts.models import User
users = User.objects.all().order_by('id')
print()
header = "{:>4} | {:<35} | {:<10} | {:<6} | {}".format("ID", "Email", "Role", "Active", "Super")
print(header)
print('-' * 72)
for u in users:
    role = getattr(u, 'role', '?')
    print("{:>4} | {:<35} | {:<10} | {:<6} | {}".format(u.id, u.email, str(role), str(u.is_active), u.is_superuser))
print()
print("Total: {} user(s)".format(users.count()))
'@
    Run-DjangoShell $code
    Pause-Menu
}

function Invoke-ResetPassword {
    Title 'Reset a user password'
    $email = Read-Host 'Email address of the user to reset (blank to cancel)'
    if ([string]::IsNullOrWhiteSpace($email)) { return }

    Write-Host ''
    Write-Host '  Choose a password:' -ForegroundColor White
    Write-Host '    1  Use default:  NisdasAdmin2026!' -ForegroundColor Gray
    Write-Host '    2  Type a custom password' -ForegroundColor Gray
    $choice = Read-Host 'Pick 1 or 2'

    $pw = 'NisdasAdmin2026!'
    if ($choice -eq '2') {
        $secure = Read-Host 'New password' -AsSecureString
        $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        $pw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        if ([string]::IsNullOrWhiteSpace($pw)) { Write-Host 'Empty password - aborted.' -ForegroundColor Red; Pause-Menu; return }
    }

    # Escape single quotes for safe Python string literal
    $emailQ = $email -replace "'", "\'"
    $pwQ = $pw -replace "'", "\'"

    $code = @"
from accounts.models import User
u = User.objects.filter(email='$emailQ').first()
if not u:
    print('No user found with email $emailQ')
else:
    u.set_password('$pwQ')
    u.is_active = True
    u.save()
    role = getattr(u, 'role', '?')
    print('Reset: {} | role={} | active=True'.format(u.email, role))
    print('New password set.')
"@
    Run-DjangoShell $code
    Write-Host ''
    Write-Host "  Sign in at http://127.0.0.1:5173/" -ForegroundColor Cyan
    Write-Host "  Email: $email" -ForegroundColor Cyan
    if ($choice -ne '2') { Write-Host "  Password: NisdasAdmin2026!" -ForegroundColor Cyan }
    Pause-Menu
}

function Invoke-ClearLockout {
    Title 'Clear the sign-in lockout counter'
    $code = @'
from django.core.cache import cache
cache.clear()
print('Django cache cleared - lockout counter reset.')
'@
    Run-DjangoShell $code

    Write-Host ''
    Write-Host '  Also flushing Redis container directly ...' -ForegroundColor White
    try {
        $redisName = (docker ps --filter "name=redis" --format "{{.Names}}" | Select-Object -First 1)
        if ($redisName) {
            docker exec $redisName redis-cli FLUSHALL | Out-Host
            Write-Host "  Redis container ($redisName) flushed." -ForegroundColor Green
        } else {
            Write-Host "  No Redis container running (nothing to flush)." -ForegroundColor Gray
        }
    } catch {
        Write-Host "  Could not reach Docker Redis. Django cache was still cleared above." -ForegroundColor Yellow
    }

    Write-Host ''
    Write-Host '  You can sign in again immediately.' -ForegroundColor Green
    Pause-Menu
}

function Invoke-CreateSuperuser {
    Title 'Create a new Super Admin'
    $email = Read-Host 'Email'
    if ([string]::IsNullOrWhiteSpace($email)) { return }
    $name = Read-Host 'Full name'
    if ([string]::IsNullOrWhiteSpace($name)) { return }

    $secure = Read-Host 'Password' -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    $pw = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    if ([string]::IsNullOrWhiteSpace($pw)) { Write-Host 'Empty password - aborted.' -ForegroundColor Red; Pause-Menu; return }

    $emailQ = $email -replace "'", "\'"
    $nameQ = $name -replace "'", "\'"
    $pwQ = $pw -replace "'", "\'"

    $code = @"
from accounts.models import User
if User.objects.filter(email='$emailQ').exists():
    print('A user with that email already exists. Use "Reset password" instead.')
else:
    u = User.objects.create_superuser(email='$emailQ', password='$pwQ', full_name='$nameQ')
    if hasattr(u, 'role'):
        try:
            u.role = 'head'
            u.save()
        except Exception as e:
            print('(Could not set role=head: {})'.format(e))
    print('Created: {} | superuser=True | active={}'.format(u.email, u.is_active))
"@
    Run-DjangoShell $code
    Pause-Menu
}

function Invoke-ShowOne {
    Title 'Show full details of one user'
    $email = Read-Host 'Email (blank to cancel)'
    if ([string]::IsNullOrWhiteSpace($email)) { return }
    $emailQ = $email -replace "'", "\'"

    $code = @"
from accounts.models import User
u = User.objects.filter(email='$emailQ').first()
if not u:
    print('No user found with that email.')
else:
    print()
    print('ID            : {}'.format(u.id))
    print('Email         : {}'.format(u.email))
    print('Full name     : {}'.format(getattr(u, 'full_name', '-')))
    print('Role          : {}'.format(getattr(u, 'role', '-')))
    print('Active        : {}'.format(u.is_active))
    print('Staff         : {}'.format(u.is_staff))
    print('Superuser     : {}'.format(u.is_superuser))
    print('Last login    : {}'.format(u.last_login))
    print('Date joined   : {}'.format(u.date_joined))
    try:
        from accounts.models_totp import TOTPDevice
        t = TOTPDevice.objects.filter(user=u).first()
        if t:
            print('2FA enrolled  : {}'.format(t.confirmed))
    except Exception:
        pass
"@
    Run-DjangoShell $code
    Pause-Menu
}

function Invoke-Seed {
    Title 'Seed the database with initial data'
    $py = Get-VenvPython
    if (-not $py) {
        Write-Host "  .venv not found." -ForegroundColor Red
        Pause-Menu; return
    }
    Write-Host "  Running migrations first ..." -ForegroundColor White
    & $py manage.py migrate
    Write-Host ""
    Write-Host "  Running seed_initial_data (creates head@nisdas.edu.gh / nisdas2026) ..." -ForegroundColor White
    & $py manage.py seed_initial_data
    Write-Host ""
    Write-Host "  Done. Sign in with:" -ForegroundColor Green
    Write-Host "    Email    : head@nisdas.edu.gh" -ForegroundColor Cyan
    Write-Host "    Password : nisdas2026" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "  Change the password straight after sign-in (option 3 in this menu)." -ForegroundColor Yellow
    Pause-Menu
}

# --------------------------- Menu loop ---------------------------

function Show-Menu {
    Title 'Main menu'
    Write-Host '    1  List all users' -ForegroundColor White
    Write-Host '    2  Show one user in detail' -ForegroundColor White
    Write-Host '    3  Reset a user password' -ForegroundColor White
    Write-Host '    4  Create a new Super Admin' -ForegroundColor White
    Write-Host '    5  Clear the sign-in lockout counter' -ForegroundColor White
    Write-Host '    6  Seed database (migrate + create head@nisdas.edu.gh)' -ForegroundColor White
    Write-Host ''
    Write-Host '    Q  Quit' -ForegroundColor DarkGray
    Write-Host ''
}

while ($true) {
    Show-Menu
    $choice = Read-Host 'Pick an option'
    switch ($choice.ToLower()) {
        '1' { Invoke-ListUsers }
        '2' { Invoke-ShowOne }
        '3' { Invoke-ResetPassword }
        '4' { Invoke-CreateSuperuser }
        '5' { Invoke-ClearLockout }
        '6' { Invoke-Seed }
        'q' { Write-Host 'Goodbye.' -ForegroundColor DarkCyan; break }
        default { Write-Host 'Unknown option.' -ForegroundColor Red; Start-Sleep -Seconds 1 }
    }
    if ($choice.ToLower() -eq 'q') { break }
}
