$portName = "COM3"
$baudRate = 115200

Write-Output "[*] Opening $portName at $baudRate baud..."
$port = New-Object System.IO.Ports.SerialPort $portName, $baudRate
$port.DtrEnable = $true
$port.RtsEnable = $true
$port.Open()

Write-Output "[*] Waiting for Arduino to initialize..."
Start-Sleep -Seconds 2

Write-Output "[+] TRIGGERING RED LED NOW! Watch your breadboard..."
$port.WriteLine("ALERT")

# Keep Red LED blinking for 8 seconds
Start-Sleep -Seconds 8

Write-Output "[*] Turning OFF Red LED..."
$port.WriteLine("OK")
Start-Sleep -Milliseconds 500

$port.Close()
Write-Output "[OK] RED LED TEST FINISHED!"
