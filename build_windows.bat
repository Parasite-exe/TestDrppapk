@echo off
rem Builds the one-click installer on Windows. Needs Python and Inno Setup 6 (both free).
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller qrcode || goto :fail
if not exist build_tools mkdir build_tools
if not exist build_tools\cloudflared.exe powershell -NoProfile -Command "Invoke-WebRequest https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe -OutFile build_tools\cloudflared.exe" || goto :fail
python -m PyInstaller --noconfirm --clean --onedir --console --name QuickDropHost --icon installer\quickdrop.ico --add-data "phone.html;." --hidden-import qrcode.image.svg host.py || goto :fail
copy /y build_tools\cloudflared.exe dist\QuickDropHost\cloudflared.exe >nul
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" /DAppVersion=1.9 installer\QuickDrop.iss || goto :fail
python tools\make_store_zip.py
echo.
echo Done. Installer: release_out\QuickDrop-Helper-Setup.exe
echo Chrome Web Store zip: release_out\QuickDrop-extension-for-Chrome-Store.zip
echo Manual-install zip: release_out\QuickDrop-extension-manual-install.zip
pause
exit /b 0
:fail
echo Build failed. Read the message above.
pause
exit /b 1
