$portName = "COM3"
$baudRate = 115200

Write-Output "[*] Opening $portName at $baudRate..."
$port = New-Object System.IO.Ports.SerialPort $portName, $baudRate
$port.ReadTimeout = 3000
$port.DtrEnable = $true
$port.RtsEnable = $true
$port.Open()

Write-Output "[*] Listening for Arduino boot message (3 seconds)..."
Start-Sleep -Seconds 2

# Try to read line
try {
    while ($true) {
        $line = $port.ReadLine()
        Write-Output "ARDUINO_OUTPUT: $line"
    }
} catch [System.TimeoutException] {
    Write-Output "[!] Read timed out (no more lines received)."
}

Write-Output "[*] Sending ALERT command..."
$port.WriteLine("ALERT")
Start-Sleep -Milliseconds 500

try {
    $ack = $port.ReadLine()
    Write-Output "RESPONSE_TO_ALERT: $ack"
} catch [System.TimeoutException] {
    Write-Output "[!] NO RESPONSE TO ALERT COMMAND!"
}

$port.Close()
