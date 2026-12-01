$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Chay CAI_DAT.cmd truoc.' }
if (!$env:ANTHROPIC_API_KEY) {
  $secure = Read-Host 'Nhap Claude API key (Enter de chay tach phim offline)' -AsSecureString
  if ($secure.Length -gt 0) {
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $env:ANTHROPIC_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
  }
}
$port = if ($env:TT_PORT) { [int]$env:TT_PORT } else { 8091 }
$bindHost = if ($env:TT_HOST) { $env:TT_HOST } else { '127.0.0.1' }
$server = Start-Process -FilePath $python -ArgumentList 'app.py' -WorkingDirectory $PSScriptRoot -NoNewWindow -PassThru
try {
  for ($i=0; $i -lt 30; $i++) {
    if ($server.HasExited) { throw 'Phan mem khoi dong that bai. Kiem tra cong va cau hinh.' }
    try {
      Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 2 | Out-Null
      Start-Process "http://127.0.0.1:$port/"
      break
    } catch { Start-Sleep -Milliseconds 350 }
  }
  $server.WaitForExit()
} finally {
  if (!$server.HasExited) { Stop-Process -Id $server.Id }
}
