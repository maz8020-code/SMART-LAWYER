# SMART LAWYER v2.1.0 - Offline Windows System Tray Alert Poller
# Polls the local SMART LAWYER backend and shows Windows balloon alerts even when the browser window is closed.
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\smart_lawyer_tray_notifier.ps1 -ServerUrl "http://127.0.0.1:8765" -Token "<JWT>"

param(
    [string]$ServerUrl = "http://127.0.0.1:8765",
    [string]$Token = $env:SMART_LAWYER_ALERT_TOKEN,
    [int]$PollSeconds = 60
)

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

if (-not $Token) {
    Write-Host "ERROR: Provide -Token or set SMART_LAWYER_ALERT_TOKEN environment variable." -ForegroundColor Red
    exit 1
}

$tray = New-Object System.Windows.Forms.NotifyIcon
$tray.Icon = [System.Drawing.SystemIcons]::Information
$tray.Text = "SMART LAWYER v2.1 Alerts"
$tray.Visible = $true

$seenKeys = @{}
Write-Host "SMART LAWYER background alert poller started ($ServerUrl, every ${PollSeconds}s)." -ForegroundColor Green

try {
    while ($true) {
        try {
            $headers = @{ Authorization = "Bearer $Token" }
            $resp = Invoke-RestMethod -Uri "$ServerUrl/api/v1/v21/notifications/due" -Headers $headers -Method GET -TimeoutSec 10
            foreach ($alert in $resp.alerts) {
                $key = $alert.alert_key
                if ($alert.state -ne "ACKNOWLEDGED" -and -not $seenKeys.ContainsKey($key)) {
                    $tray.BalloonTipTitle = "SMART LAWYER Alert"
                    $tray.BalloonTipText = $alert.title
                    $tray.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::Warning
                    $tray.ShowBalloonTip(7000)
                    if ($resp.sound_enabled) {
                        [System.Media.SystemSounds]::Exclamation.Play()
                    }
                    $seenKeys[$key] = $true
                }
            }
        } catch {
            Write-Host "Poll warning: $($_.Exception.Message)" -ForegroundColor Yellow
        }
        Start-Sleep -Seconds $PollSeconds
    }
} finally {
    $tray.Visible = $false
    $tray.Dispose()
}
