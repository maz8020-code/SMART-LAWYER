# SMART LAWYER – Enable Office LAN Access (Windows Firewall - Private Network Only)
# Run as Administrator once if other PCs or mobile phones on the same Wi-Fi cannot reach port 8765.
$ruleName = "SMART LAWYER Office LAN (TCP 8765)"
Write-Host "Configuring Windows Firewall rule for local office LAN (Private profile only)..." -ForegroundColor Cyan
netsh advfirewall firewall delete rule name="$ruleName" | Out-Null
netsh advfirewall firewall add rule name="$ruleName" dir=in action=allow protocol=TCP localport=8765 profile=private
if ($LASTEXITCODE -eq 0) {
    Write-Host "Done! Other PCs and mobile phones on your office Wi-Fi can now connect on port 8765." -ForegroundColor Green
} else {
    Write-Host "Please right-click this script and choose 'Run as Administrator'." -ForegroundColor Yellow
}
Pause
