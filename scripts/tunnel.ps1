# Gives the locally running app a temporary public https link (Cloudflare quick tunnel,
# no account). Run scripts\start_windows.ps1 first, then:
#   powershell -ExecutionPolicy Bypass -File scripts\tunnel.ps1
# The link changes every run and works only while this machine and the tunnel are up.
param([string]$Distro = "Ubuntu")

$repo = (Resolve-Path "$PSScriptRoot\..").Path
$mount = "/mnt/" + $repo.Substring(0, 1).ToLower() + ($repo.Substring(2) -replace "\\", "/")

$exe = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $exe) { $exe = "$repo\.cache\bin\cloudflared.exe" }
if (-not (Test-Path $exe)) {
    Write-Host "cloudflared not found. Download cloudflared-windows-amd64.exe from"
    Write-Host "https://github.com/cloudflare/cloudflared/releases/latest and save it as $exe"
    exit 1
}

Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process  # one tunnel at a time
$log = "$repo\.cache\tunnel.log"
Remove-Item $log -ErrorAction SilentlyContinue
$tunnel = Start-Process $exe -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://localhost:3000" `
    -RedirectStandardError $log -RedirectStandardOutput "$log.out" -WindowStyle Hidden -PassThru

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep 1
    if (Test-Path $log) {
        $hit = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
        if ($hit) { $url = $hit.Matches[0].Value }
    }
}
if (-not $url) { Stop-Process $tunnel.Id; Write-Host "No link after 60 s; see $log"; exit 1 }

# The API refuses sign-ins from origins it does not know: allow this link, then restart it.
$envFile = "$repo\.env"
$lines = @(Get-Content $envFile | Where-Object { $_ -notmatch "^TUNNEL_URL=" }) + "TUNNEL_URL=$url"
[IO.File]::WriteAllLines($envFile, $lines)  # no BOM, so docker compose reads the first line
wsl -d $Distro -u root --cd $mount -- docker compose up -d --wait backend

Write-Host ""
Write-Host "Public link: $url"
Write-Host "Stop the tunnel: Stop-Process -Name cloudflared"
