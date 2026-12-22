<#
    deploy.ps1 — reusable VPS deploy toolkit
    ────────────────────────────────────────
    Works with any Linux VPS (Hostinger, DigitalOcean, Linode, Contabo,
    Vultr, Oracle Cloud, AWS Lightsail, Azure VM) and any ordinary web app
    (Docker Compose, Django, Vue/React SPA, Node, PHP, static site).

    Copy this file to any project folder, then double-click
    "Deploy to VPS.bat" or run from PowerShell:
        powershell -ExecutionPolicy Bypass -File .\deploy.ps1

    Configuration is per-project and lives next to this script as
    `deploy.config.json`. That file is .gitignored by default.
#>

$ErrorActionPreference = 'Stop'

$Script:Root = (Get-Location).Path
$Script:ConfigPath = Join-Path $Script:Root 'deploy.config.json'
$Script:Config = $null

# ── UI helpers ────────────────────────────────────────────
function Title($text) {
    Clear-Host
    Write-Host ''
    Write-Host '  ─────────────────────────────────────────────' -ForegroundColor Cyan
    Write-Host "   $text" -ForegroundColor Cyan
    Write-Host '  ─────────────────────────────────────────────' -ForegroundColor Cyan
    Write-Host ''
}
function Ok($t)   { Write-Host "  ✓ $t" -ForegroundColor Green }
function Warn($t) { Write-Host "  ⚠ $t" -ForegroundColor Yellow }
function Err($t)  { Write-Host "  ✗ $t" -ForegroundColor Red }
function Info($t) { Write-Host "    $t" -ForegroundColor White }
function Dim($t)  { Write-Host "    $t" -ForegroundColor DarkGray }
function Pause-Menu { Write-Host ''; Read-Host '  Press Enter to continue' | Out-Null }

function Ask($prompt, $default = '') {
    $display = if ($default) { "$prompt [$default]" } else { $prompt }
    $answer = Read-Host "  $display"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $default }
    return $answer.Trim()
}
function Ask-Choice($prompt, [string[]] $options, $default = 1) {
    Write-Host "  $prompt" -ForegroundColor White
    for ($i = 0; $i -lt $options.Count; $i++) {
        Write-Host "    $($i + 1). $($options[$i])" -ForegroundColor Gray
    }
    $raw = Read-Host "  Pick [1-$($options.Count)] (default $default)"
    if ([string]::IsNullOrWhiteSpace($raw)) { $raw = $default }
    $n = [int]$raw
    if ($n -lt 1 -or $n -gt $options.Count) { return $options[$default - 1] }
    return $options[$n - 1]
}

# ── Config IO ─────────────────────────────────────────────
function Load-Config {
    if (Test-Path $Script:ConfigPath) {
        try {
            $Script:Config = Get-Content $Script:ConfigPath -Raw | ConvertFrom-Json
            return $true
        } catch {
            Warn "deploy.config.json is not valid JSON. Will reconfigure."
            return $false
        }
    }
    return $false
}
function Save-Config {
    $Script:Config | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $Script:ConfigPath -Encoding UTF8
    Ok "Saved $Script:ConfigPath"
}

# ── Project auto-detect ───────────────────────────────────
function Detect-AppType {
    $signals = @()
    if (Test-Path (Join-Path $Script:Root 'docker-compose.prod.yml')) { $signals += 'docker' }
    if (Test-Path (Join-Path $Script:Root 'docker-compose.yml'))      { $signals += 'docker' }
    if (Test-Path (Join-Path $Script:Root 'manage.py'))               { $signals += 'django' }
    if (Test-Path (Join-Path $Script:Root 'package.json'))            { $signals += 'node' }
    if (Test-Path (Join-Path $Script:Root 'composer.json'))           { $signals += 'php' }
    if (Test-Path (Join-Path $Script:Root 'index.html')) {
        if (-not (Test-Path (Join-Path $Script:Root 'package.json'))) { $signals += 'static' }
    }
    return ($signals | Select-Object -Unique)
}

# ── SSH helpers ───────────────────────────────────────────
function Get-DefaultKey {
    foreach ($name in @('id_ed25519', 'id_rsa')) {
        $p = Join-Path $HOME ".ssh/$name"
        if (Test-Path $p) { return $p }
    }
    return ''
}
function Ssh-Exec($cmd) {
    $kArg = if ($Script:Config.ssh_key) { "-i `"$($Script:Config.ssh_key)`"" } else { '' }
    $target = "$($Script:Config.ssh_user)@$($Script:Config.vps_host)"
    $full = "ssh -o StrictHostKeyChecking=accept-new -o BatchMode=no $kArg $target `"$cmd`""
    return (Invoke-Expression $full 2>&1)
}
function Ssh-Test {
    Info 'Testing SSH connection ...'
    $out = Ssh-Exec 'echo NISDAS_SSH_OK && uname -a && id'
    if ($out -match 'NISDAS_SSH_OK') {
        Ok 'SSH connection works.'
        Dim ($out -replace 'NISDAS_SSH_OK\s*', '  ')
        return $true
    } else {
        Err 'SSH connection failed.'
        $out | ForEach-Object { Dim $_ }
        return $false
    }
}

# ──────────────────────────────────────────────────────────
# PHASE 1 — Discovery / configuration
# ──────────────────────────────────────────────────────────
function Invoke-Configure {
    Title 'Phase 1 — Discovery / configuration'

    if ($Script:Config) {
        Write-Host '  Current configuration:' -ForegroundColor White
        Dim "    VPS host    : $($Script:Config.vps_host)"
        Dim "    SSH user    : $($Script:Config.ssh_user)"
        Dim "    SSH key     : $($Script:Config.ssh_key)"
        Dim "    Domain      : $($Script:Config.domain)"
        Dim "    App type    : $($Script:Config.app_type)"
        Dim "    App name    : $($Script:Config.app_name)"
        Write-Host ''
        $go = Ask 'Edit this configuration? (y/N)' 'N'
        if ($go -notmatch '^[yY]') { return }
    }

    Write-Host '  Tell me about the target VPS.' -ForegroundColor White
    $existing = $Script:Config
    $vpsHost  = Ask 'VPS host or IP address' $existing.vps_host
    if (-not $vpsHost) { Err 'VPS host is required.'; Pause-Menu; return }

    $sshUser  = Ask 'SSH username' ($existing.ssh_user ? $existing.ssh_user : 'root')
    $defKey   = if ($existing.ssh_key) { $existing.ssh_key } else { Get-DefaultKey }
    $sshKey   = Ask 'Path to your SSH private key' $defKey

    if ($sshKey -and -not (Test-Path $sshKey)) {
        Warn "SSH key not found at $sshKey"
        $gen = Ask 'Generate a new ed25519 key now? (Y/n)' 'Y'
        if ($gen -match '^[yY]') {
            $newKey = Join-Path $HOME '.ssh\id_ed25519'
            if (-not (Test-Path (Split-Path $newKey))) { New-Item -ItemType Directory -Path (Split-Path $newKey) | Out-Null }
            ssh-keygen -t ed25519 -f $newKey -N '""' -C "$env:USERNAME@$env:COMPUTERNAME"
            $sshKey = $newKey
            Ok "Key generated at $sshKey"
            Write-Host ''
            Write-Host '  Add the PUBLIC key below to your VPS:' -ForegroundColor Yellow
            Write-Host '  (Hostinger panel → VPS → SSH keys, or on the server:'
            Write-Host '   nano ~/.ssh/authorized_keys, paste, save)'
            Write-Host ''
            Get-Content "$sshKey.pub" | ForEach-Object { Write-Host "    $_" -ForegroundColor Cyan }
            Write-Host ''
            Pause-Menu
        }
    }

    Write-Host ''
    Write-Host '  Tell me about this application.' -ForegroundColor White
    $appName = Ask 'App short name (folder on the VPS at /opt/<name>)' ($existing.app_name ? $existing.app_name : (Split-Path $Script:Root -Leaf))
    $domain  = Ask 'Domain name this app will serve on (e.g. nisdas.com)' $existing.domain

    $detected = Detect-AppType
    if ($detected) { Info "Detected signals: $($detected -join ', ')" }

    $suggest = if ($detected -contains 'docker') { 1 }
               elseif ($detected -contains 'django') { 2 }
               elseif ($detected -contains 'node') { 3 }
               elseif ($detected -contains 'php') { 4 }
               elseif ($detected -contains 'static') { 5 }
               else { 1 }
    $appType = Ask-Choice 'App type' @(
        'Docker Compose  (uses docker-compose.prod.yml)',
        'Django          (gunicorn + PostgreSQL)',
        'Node / Vite SPA (PM2 or static bundle)',
        'PHP             (nginx + php-fpm)',
        'Static site     (nginx only)'
    ) $suggest

    $portDefault = switch -Wildcard ($appType) {
        'Docker Compose*' { 8000 }
        'Django*'         { 8000 }
        'Node*'           { 3000 }
        'PHP*'            { 9000 }
        'Static*'         { 80 }
    }
    $appPort = Ask 'Port the app listens on (nginx proxies here)' $portDefault

    $Script:Config = [ordered]@{
        app_name   = $appName
        vps_host   = $vpsHost
        ssh_user   = $sshUser
        ssh_key    = $sshKey
        domain     = $domain
        app_type   = $appType.Split(' ')[0].ToLower()
        app_port   = [int]$appPort
        remote_dir = "/opt/$appName"
        created_at = (Get-Date).ToString('o')
    }
    Save-Config
    Write-Host ''

    # Make sure deploy.config.json is .gitignored
    $gi = Join-Path $Script:Root '.gitignore'
    if (Test-Path $gi) {
        $existingGi = Get-Content $gi -Raw -ErrorAction SilentlyContinue
        if ($existingGi -notmatch 'deploy\.config\.json') {
            Add-Content -Path $gi -Value "`r`n# deploy.ps1 — never commit real VPS credentials`r`ndeploy.config.json`r`n"
            Ok 'Added deploy.config.json to .gitignore'
        }
    }
    Pause-Menu
}

# ──────────────────────────────────────────────────────────
# PHASE 2 — VPS preparation
# ──────────────────────────────────────────────────────────
function Invoke-SetupVPS {
    Title 'Phase 2 — VPS preparation'
    if (-not $Script:Config) { Err 'Run option 1 first (Configure).'; Pause-Menu; return }

    if (-not (Ssh-Test)) { Pause-Menu; return }

    Write-Host ''
    Info 'Checking what is already installed on the VPS ...'
    $probe = Ssh-Exec @'
set -e
echo "OS: $(. /etc/os-release && echo $PRETTY_NAME)"
echo "Arch: $(uname -m)"
echo "RAM: $(free -h | awk '/^Mem:/ {print $2}')"
echo "---"
command -v docker  >/dev/null 2>&1 && echo "HAS: docker ($(docker --version))" || echo "MISS: docker"
command -v nginx   >/dev/null 2>&1 && echo "HAS: nginx"   || echo "MISS: nginx"
command -v certbot >/dev/null 2>&1 && echo "HAS: certbot" || echo "MISS: certbot"
command -v git     >/dev/null 2>&1 && echo "HAS: git"     || echo "MISS: git"
command -v ufw     >/dev/null 2>&1 && echo "HAS: ufw"     || echo "MISS: ufw"
command -v rsync   >/dev/null 2>&1 && echo "HAS: rsync"   || echo "MISS: rsync"
'@
    $probe | ForEach-Object { Dim $_ }

    $missing = @()
    foreach ($pkg in @('docker','nginx','certbot','git','ufw','rsync')) {
        if ($probe -match "MISS: $pkg") { $missing += $pkg }
    }

    if ($missing.Count -eq 0) {
        Ok 'All required packages already installed.'
    } else {
        Write-Host ''
        Warn "Missing packages: $($missing -join ', ')"
        $go = Ask 'Install them now? (Y/n)' 'Y'
        if ($go -match '^[yY]') { Install-VPSPackages -Missing $missing }
    }

    Write-Host ''
    Info 'Configuring UFW firewall (allow 22, 80, 443) ...'
    $ufw = Ssh-Exec @'
ufw allow 22/tcp >/dev/null 2>&1
ufw allow 80/tcp >/dev/null 2>&1
ufw allow 443/tcp >/dev/null 2>&1
echo "y" | ufw enable >/dev/null 2>&1 || true
ufw status | head -20
'@
    $ufw | ForEach-Object { Dim $_ }
    Ok 'Firewall rules applied.'

    Write-Host ''
    Info 'Checking RAM / swap ...'
    $mem = Ssh-Exec 'free -m | awk ''/^Mem:/ {print $2}'''
    $memMB = [int]($mem -replace '[^0-9]', '')
    if ($memMB -gt 0 -and $memMB -lt 2048) {
        Warn "Only ${memMB}MB RAM. A swap file helps pip/npm/Docker builds."
        $go = Ask 'Add a 2GB swap file? (Y/n)' 'Y'
        if ($go -match '^[yY]') {
            Ssh-Exec @'
if [ ! -f /swapfile ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  echo "Swap added."
else
  echo "Swap file already present."
fi
free -h
'@ | ForEach-Object { Dim $_ }
            Ok 'Swap configured.'
        }
    } else {
        Ok "${memMB}MB RAM is enough."
    }

    Write-Host ''
    Info "Creating remote directory $($Script:Config.remote_dir) ..."
    Ssh-Exec "mkdir -p $($Script:Config.remote_dir) && chown -R $($Script:Config.ssh_user):$($Script:Config.ssh_user) $($Script:Config.remote_dir)" | Out-Null
    Ok "Ready at $($Script:Config.remote_dir)"

    Write-Host ''
    Ok 'VPS preparation complete.'
    Pause-Menu
}

function Install-VPSPackages([string[]] $Missing) {
    # Detect apt vs yum/dnf
    $pkgMgr = Ssh-Exec 'command -v apt >/dev/null && echo apt || (command -v dnf >/dev/null && echo dnf) || echo yum'
    $pkgMgr = ($pkgMgr | Select-Object -Last 1).Trim()
    Info "Package manager detected: $pkgMgr"

    foreach ($pkg in $Missing) {
        Info "Installing $pkg ..."
        if ($pkg -eq 'docker') {
            Ssh-Exec @'
curl -fsSL https://get.docker.com | sh
systemctl enable --now docker
usermod -aG docker $(whoami) 2>/dev/null || true
'@ | ForEach-Object { Dim $_ }
        } elseif ($pkg -eq 'certbot') {
            if ($pkgMgr -eq 'apt') {
                Ssh-Exec 'apt-get update -qq && apt-get install -y certbot python3-certbot-nginx' | ForEach-Object { Dim $_ }
            } else {
                Ssh-Exec "$pkgMgr install -y certbot python3-certbot-nginx" | ForEach-Object { Dim $_ }
            }
        } else {
            if ($pkgMgr -eq 'apt') {
                Ssh-Exec "apt-get update -qq && apt-get install -y $pkg" | ForEach-Object { Dim $_ }
            } else {
                Ssh-Exec "$pkgMgr install -y $pkg" | ForEach-Object { Dim $_ }
            }
        }
        Ok "$pkg installed."
    }
}

# ──────────────────────────────────────────────────────────
# PHASE 3 — Nginx + Let's Encrypt SSL
# ──────────────────────────────────────────────────────────
function Invoke-SetupProxy {
    Title 'Phase 3 — Nginx reverse proxy + Let''s Encrypt SSL'
    if (-not $Script:Config) { Err 'Run option 1 first (Configure).'; Pause-Menu; return }
    if (-not (Ssh-Test)) { Pause-Menu; return }

    $domain = $Script:Config.domain
    $port   = $Script:Config.app_port
    $appN   = $Script:Config.app_name

    if (-not $domain) { Err 'No domain in config. Run option 1 and set a domain.'; Pause-Menu; return }

    Write-Host ''
    Info "Writing nginx site config for $domain → 127.0.0.1:$port ..."

    # Build the config as a local string, then upload via ssh cat
    $staticRoot = "$($Script:Config.remote_dir)/staticfiles"
    $mediaRoot  = "$($Script:Config.remote_dir)/media"

    $nginxConf = @"
server {
    listen 80;
    listen [::]:80;
    server_name $domain www.$domain;
    client_max_body_size 50M;

    location /static/ {
        alias $staticRoot/;
        access_log off;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }

    location /media/ {
        alias $mediaRoot/;
        access_log off;
        expires 7d;
    }

    location / {
        proxy_pass http://127.0.0.1:$port;
        proxy_set_header Host `$host;
        proxy_set_header X-Real-IP `$remote_addr;
        proxy_set_header X-Forwarded-For `$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto `$scheme;
        proxy_read_timeout 90;
    }
}
"@

    # Base64 the config to ship it over ssh safely regardless of quoting
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($nginxConf))
    $remoteConf = "/etc/nginx/sites-available/$appN"
    $remoteLink = "/etc/nginx/sites-enabled/$appN"

    Ssh-Exec "echo $b64 | base64 -d > $remoteConf && ln -sf $remoteConf $remoteLink && (nginx -t 2>&1) && (systemctl reload nginx && echo NGINX_RELOADED)" | ForEach-Object { Dim $_ }
    Ok "Nginx site $appN configured for http://$domain"

    Write-Host ''
    Info 'Requesting a Let''s Encrypt certificate (certbot --nginx) ...'
    $emailPrompt = Ask 'Email for Let''s Encrypt renewal notices' "admin@$domain"
    $wwwFlag = Ask "Include www.$domain in the certificate? (Y/n)" 'Y'
    $domainArgs = if ($wwwFlag -match '^[yY]') { "-d $domain -d www.$domain" } else { "-d $domain" }

    $certbot = "certbot --nginx $domainArgs --non-interactive --agree-tos -m $emailPrompt --redirect"
    Ssh-Exec $certbot | ForEach-Object { Dim $_ }
    if ($LASTEXITCODE -eq 0) {
        Ok "SSL issued. Site is now live at https://$domain"
    } else {
        Warn 'certbot step did not succeed cleanly — review the log above.'
        Warn 'Common causes: DNS not pointing to this VPS yet (check A record), port 80 blocked, or nginx misconfig.'
    }

    Write-Host ''
    Info 'Certbot auto-renewal is handled by the certbot.timer systemd unit — verifying ...'
    Ssh-Exec 'systemctl is-active certbot.timer && echo RENEW_OK' | ForEach-Object { Dim $_ }
    Pause-Menu
}


# ──────────────────────────────────────────────────────────
# PHASE 4 — Deploy / redeploy the app
# ──────────────────────────────────────────────────────────
function Invoke-Deploy {
    Title 'Phase 4 — Deploy / redeploy the app'
    if (-not $Script:Config) { Err 'Run option 1 first (Configure).'; Pause-Menu; return }
    if (-not (Ssh-Test)) { Pause-Menu; return }

    $root    = $Script:Root
    $appType = $Script:Config.app_type
    $remote  = $Script:Config.remote_dir
    $target  = "$($Script:Config.ssh_user)@$($Script:Config.vps_host):$remote"
    $kArg    = if ($Script:Config.ssh_key) { "-i `"$($Script:Config.ssh_key)`"" } else { '' }

    # 1. Local build (Vue SPA if this is a Django/Docker project with a frontend/ folder)
    $frontend = Join-Path $root 'frontend'
    if (Test-Path $frontend) {
        Write-Host ''
        Info 'Building the Vue SPA locally (npm run build) ...'
        Push-Location $frontend
        try {
            if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
                Info 'Installing npm packages first ...'
                & npm install --no-audit --no-fund 2>&1 | ForEach-Object { Dim $_ }
            }
            & npm run build 2>&1 | ForEach-Object { Dim $_ }
            if ($LASTEXITCODE -ne 0) { Err 'Frontend build failed.'; Pop-Location; Pause-Menu; return }
            Ok 'Frontend build complete.'
        } finally { Pop-Location }
    }

    # 2. Rsync with strict include/exclude list
    Write-Host ''
    Info "Uploading project files to $target ..."

    # Resolve rsync.exe — Windows 10+ ships via scoop or chocolatey; we rely on the VPS doing the heavy lifting via tar
    $hasRsync = Get-Command rsync -ErrorAction SilentlyContinue
    if ($hasRsync) {
        $excludes = @(
            '.git','.venv','node_modules','_to_delete','__pycache__',
            'frontend/node_modules','frontend/.vite','.vscode','.github',
            '.env','.env.*','*.pyc','*.log','media/*','staticfiles/*',
            'deploy.config.json','frontend-build.log'
        )
        $excArgs = ($excludes | ForEach-Object { "--exclude=$_" }) -join ' '
        $rsync = "rsync -avz --delete $excArgs -e `"ssh $kArg -o StrictHostKeyChecking=accept-new`" `"$root/`" `"$target/`""
        Invoke-Expression $rsync | ForEach-Object { Dim $_ }
    } else {
        # Fall back to tar + ssh — slower but works without rsync
        Info '(rsync not found; falling back to tar-over-ssh)'
        Push-Location $root
        try {
            $tar = "tar --exclude=.git --exclude=.venv --exclude=node_modules --exclude=_to_delete --exclude=__pycache__ --exclude=frontend/node_modules --exclude=frontend/.vite --exclude=.env --exclude=media --exclude=staticfiles -czf - ."
            & cmd /c "$tar | ssh $kArg $($Script:Config.ssh_user)@$($Script:Config.vps_host) `"cd $remote && tar -xzf -`"" 2>&1 | ForEach-Object { Dim $_ }
        } finally { Pop-Location }
    }
    Ok 'Files uploaded.'

    # 3. Upload .env.production (secrets)
    $envProd = Join-Path $root '.env.production'
    if (Test-Path $envProd) {
        Write-Host ''
        Info 'Uploading .env.production to remote .env ...'
        & cmd /c "scp $kArg `"$envProd`" $($Script:Config.ssh_user)@$($Script:Config.vps_host):$remote/.env" | Out-Null
        Ok '.env uploaded.'
    } else {
        Warn 'No .env.production found locally — the VPS will need /opt/<app>/.env created manually.'
    }

    # 4. Bring the app up
    Write-Host ''
    Info 'Starting the app on the VPS ...'
    if ($appType -eq 'docker') {
        Ssh-Exec "cd $remote && docker compose -f docker-compose.prod.yml up -d --build" | ForEach-Object { Dim $_ }
        Info 'Running migrations + collectstatic inside the container ...'
        Ssh-Exec "cd $remote && docker compose -f docker-compose.prod.yml exec -T web python manage.py migrate --noinput && docker compose -f docker-compose.prod.yml exec -T web python manage.py collectstatic --noinput" | ForEach-Object { Dim $_ }
    } else {
        Warn "App type '$appType' is not auto-deployed yet. Code is uploaded; start the app yourself."
    }
    Ok 'Deploy done. Run option 5 to verify.'
    Pause-Menu
}


# ──────────────────────────────────────────────────────────
# PHASE 5 — Verify the live site
# ──────────────────────────────────────────────────────────
function Invoke-Verify {
    Title 'Phase 5 — Verify the live site'
    if (-not $Script:Config) { Err 'Run option 1 first (Configure).'; Pause-Menu; return }

    $domain = $Script:Config.domain
    if (-not $domain) { Err 'No domain set.'; Pause-Menu; return }

    Write-Host ''
    Info "Checking https://$domain/ ..."
    try {
        $r = Invoke-WebRequest -Uri "https://$domain/" -Method Head -UseBasicParsing -TimeoutSec 10 -SkipCertificateCheck:$false
        Ok "HTTPS $($r.StatusCode) — site is reachable"
    } catch {
        Err "HTTPS check failed: $($_.Exception.Message)"
    }

    Write-Host ''
    Info "Checking https://$domain/api/v1/health/ ..."
    try {
        $r2 = Invoke-WebRequest -Uri "https://$domain/api/v1/health/" -UseBasicParsing -TimeoutSec 10
        Ok "Health endpoint: $($r2.StatusCode)"
    } catch {
        Warn "Health endpoint check: $($_.Exception.Message)"
    }

    Write-Host ''
    Info 'SSL certificate expiry:'
    Ssh-Exec "echo | openssl s_client -servername $domain -connect $domain`:443 2>/dev/null | openssl x509 -noout -dates" | ForEach-Object { Dim $_ }

    Write-Host ''
    Info 'Last 30 lines of container logs:'
    Ssh-Exec "cd $($Script:Config.remote_dir) && docker compose -f docker-compose.prod.yml logs --tail 30 2>&1 || true" | ForEach-Object { Write-Host "  $_" }
    Pause-Menu
}

function Invoke-SshShell {
    if (-not $Script:Config) { Err 'Configure first (option 1).'; Pause-Menu; return }
    $kArg = if ($Script:Config.ssh_key) { "-i `"$($Script:Config.ssh_key)`"" } else { '' }
    Write-Host "  Opening SSH to $($Script:Config.ssh_user)@$($Script:Config.vps_host) ..."
    & cmd /c "ssh $kArg $($Script:Config.ssh_user)@$($Script:Config.vps_host)"
}
function Invoke-TailLogs {
    if (-not $Script:Config) { Err 'Configure first (option 1).'; Pause-Menu; return }
    Title 'Live logs'
    Ssh-Exec "cd $($Script:Config.remote_dir) && docker compose logs --tail 80 2>&1 || journalctl -u $($Script:Config.app_name) -n 80 --no-pager 2>&1 || true" | ForEach-Object { Write-Host "  $_" }
    Pause-Menu
}

# ──────────────────────────────────────────────────────────
# MENU
# ──────────────────────────────────────────────────────────
function Show-Menu {
    Clear-Host
    Write-Host ''
    Write-Host '   DEPLOY TO VPS — toolkit' -ForegroundColor Cyan
    Write-Host '   ────────────────────────────────────────────' -ForegroundColor Cyan
    Write-Host "   Project folder : $Script:Root"
    if ($Script:Config) {
        Write-Host "   App name       : $($Script:Config.app_name)   ($($Script:Config.app_type))" -ForegroundColor White
        Write-Host "   VPS target     : $($Script:Config.ssh_user)@$($Script:Config.vps_host)" -ForegroundColor White
        Write-Host "   Domain         : $($Script:Config.domain)" -ForegroundColor White
    } else {
        Write-Host '   (not configured yet — run option 1 first)' -ForegroundColor Yellow
    }
    Write-Host ''
    Write-Host '   SETUP' -ForegroundColor White
    Write-Host '     1  Configure this project (host, key, domain, app type)'
    Write-Host '     2  First-time VPS setup   (install Docker, nginx, certbot, firewall)'
    Write-Host '     3  Nginx + SSL for the domain          (coming next)'
    Write-Host ''
    Write-Host '   DEPLOY' -ForegroundColor White
    Write-Host '     4  Deploy / redeploy this app          (coming next)'
    Write-Host '     5  Verify the live site                (coming next)'
    Write-Host ''
    Write-Host '   OPERATE' -ForegroundColor White
    Write-Host '     6  View live app logs'
    Write-Host '     7  Open SSH shell on the VPS'
    Write-Host ''
    Write-Host '     Q  Quit'
    Write-Host ''
}

[void](Load-Config)
do {
    Show-Menu
    $choice = (Read-Host '   Choose').Trim().ToUpper()
    switch ($choice) {
        '1' { Invoke-Configure }
        '2' { Invoke-SetupVPS }
        '3' { Invoke-SetupProxy }
        '4' { Invoke-Deploy }
        '5' { Invoke-Verify }
        '6' { Invoke-TailLogs }
        '7' { Invoke-SshShell }
        'Q' { }
        default { Write-Host '   Not a choice on the menu.' -ForegroundColor Yellow; Start-Sleep -Seconds 1 }
    }
} while ($choice -ne 'Q')

Write-Host ''
Write-Host '   Closing.' -ForegroundColor Cyan
