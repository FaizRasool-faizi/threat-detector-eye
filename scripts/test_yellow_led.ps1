$portName = "COM3"
$baudRate = 115200

Write-Output "[*] Opening $portName at $baudRate baud..."
$port = New-Object System.IO.Ports.SerialPort $portName, $baudRate
$port.DtrEnable = $true
$port.RtsEnable = $true
$port.Open()

Write-Output "[*] Waiting for Arduino to initialize..."
Start-Sleep -Seconds 2

Write-Output "[+] Triggering YELLOW LED (Sending WARN command)..."
$port.WriteLine("WARN")

# Keep Yellow LED strobing for 8 seconds
Start-Sleep -Seconds 8

Write-Output "[*] Resetting to OK (Blue LED solid ON)..."
$port.WriteLine("OK")
Start-Sleep -Milliseconds 500

$port.Close()
Write-Output "[OK] YELLOW LED TEST FINISHED!"
