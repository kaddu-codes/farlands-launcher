# Builds the Windows installer and the portable zip into dist\.
# Needs Python with packaging\requirements-bundle.txt installed, and Inno Setup 6.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Join-Path $PSScriptRoot "..")
$version = (Select-String -Path src\farlands\__init__.py -Pattern '^__version__ = "(.*)"').Matches[0].Groups[1].Value
New-Item -ItemType Directory -Force dist | Out-Null
python -m PyInstaller --log-level WARN --noconfirm --distpath build\windows --workpath build\windows-work packaging\bundle.spec
Compress-Archive -Force -Path build\windows\farlands -DestinationPath "dist\Farlands_Launcher-$version-Windows-portable.zip"
& "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" /Qp "/DAppVersion=$version" packaging\installer.iss
