param([switch]$Semantic,[switch]$Installer)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$env:PYTHONUTF8='1'
function Run($exe,$argv) { & $exe @argv; if ($LASTEXITCODE -ne 0) { throw "Command failed: $exe ($LASTEXITCODE)" } }
if (!(Test-Path '.venv\Scripts\python.exe')) {
  if (Get-Command py -ErrorAction SilentlyContinue) { Run 'py' @('-3','-m','venv','.venv') } else { Run 'python' @('-m','venv','.venv') }
}
$py = '.\.venv\Scripts\python.exe'
Run $py @('-m','pip','install','-r','requirements.txt','pyinstaller>=6.11,<7')
if ($Semantic) { Run $py @('-m','pip','install','-r','requirements-semantic.txt') }
Run $py @('-m','unittest','discover','-v')
Run $py @('-m','PyInstaller','--noconfirm','--clean','Mars.spec')
if (!(Test-Path 'dist\Mars\Mars.exe')) { throw 'Mars.exe missing' }
Compress-Archive -Path 'dist\Mars' -DestinationPath 'dist\Mars_Portable.zip' -Force
if ($Installer) {
  $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  $path = if ($iscc) { $iscc.Source } else { "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
  if (!(Test-Path $path)) { throw 'Install Inno Setup 6 to build the installer. Portable EXE already exists.' }
  Run $path @('installer\Mars.iss')
}
Write-Host 'Build complete: dist\Mars\Mars.exe, dist\Mars_Portable.zip'
