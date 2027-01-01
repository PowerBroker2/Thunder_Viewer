param(
    [string]$Python = "python",
    [string]$CloudflaredPath
)

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $repo "dist"
$staging = Join-Path ([System.IO.Path]::GetTempPath()) ("ThunderViewer-build-" + [guid]::NewGuid())
$version = "2026.12.2"
$expectedHash = "6957105ACAF646BD45A85F651057BDE93738A7124DC41D6324F8ABFE530A7264"
$zipName = "Thunder-Viewer-Windows-x64.zip"

New-Item -ItemType Directory -Path $staging -Force | Out-Null
try {
    & $Python -c "import platform,struct,sys; sys.exit(sys.platform != 'win32' or platform.machine().lower() != 'amd64' or struct.calcsize('P') != 8)"
    if ($LASTEXITCODE -ne 0) { throw "Build with x64 Python on Windows." }
    $cloudflared = Join-Path $staging "cloudflared.exe"
    if ($CloudflaredPath) {
        Copy-Item -LiteralPath $CloudflaredPath -Destination $cloudflared
    } else {
        $release = "https://github.com/cloudflare/cloudflared/releases/download/$version"
        Invoke-WebRequest "$release/cloudflared-windows-amd64.exe" -OutFile $cloudflared
    }
    if ((Get-FileHash -LiteralPath $cloudflared -Algorithm SHA256).Hash -ne $expectedHash) {
        throw "cloudflared did not match the pinned release checksum."
    }

    $env:THUNDER_BUILD_CLOUDFLARED = $cloudflared
    $built = Join-Path $staging "dist"
    & $Python -m PyInstaller --noconfirm --distpath $built --workpath (Join-Path $staging "work") (Join-Path $PSScriptRoot "Thunder_Viewer.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
    $bundle = Join-Path $built "Thunder Viewer"
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot "Windows-Test-Guide.txt") -Destination $bundle
    Copy-Item -LiteralPath (Join-Path $repo "LICENSE") -Destination $bundle
    $notices = New-Item -ItemType Directory -Path (Join-Path $bundle "Third-party")
    foreach ($name in @("GPL-3.0.txt", "LGPL-3.0.txt", "WarThunder-MIT.txt")) {
        Copy-Item -LiteralPath (Join-Path $repo "licenses/$name") -Destination $notices.FullName
    }
    (Get-Content -LiteralPath (Join-Path $repo "docs/dependency-licenses.md") -Raw).Replace("../licenses/", "") |
        Set-Content -Encoding UTF8 (Join-Path $notices.FullName "dependency-licenses.md")
    $pythonHome = & $Python -c "import sys; print(sys.base_prefix)"
    Copy-Item -LiteralPath (Join-Path $pythonHome "LICENSE.txt") -Destination (Join-Path $notices.FullName "Python-LICENSE.txt")
    $pyserialLicense = "https://raw.githubusercontent.com/pyserial/pyserial/v3.5/LICENSE.txt"
    Invoke-WebRequest $pyserialLicense -OutFile (Join-Path $notices.FullName "pyserial-LICENSE.txt")
    $qtVersion = & $Python -c "from PySide6.QtCore import qVersion; print(qVersion())"
    $pysideVersion = & $Python -c "import PySide6; print(PySide6.__version__)"
    $qtSeries = $qtVersion.Substring(0, $qtVersion.LastIndexOf("."))
    $cloudflaredLicense = "https://raw.githubusercontent.com/cloudflare/cloudflared/$version/LICENSE"
    Invoke-WebRequest $cloudflaredLicense -OutFile (Join-Path $notices.FullName "cloudflared-LICENSE.txt")
    @"
cloudflared $version (unmodified Windows x64 release)
Binary: https://github.com/cloudflare/cloudflared/releases/tag/$version
Source: https://github.com/cloudflare/cloudflared/tree/$version

PySide6 Essentials and Shiboken $pysideVersion, and Qt $qtVersion, are used under LGPLv3.
PySide6/Shiboken source: https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-$pysideVersion-src/
Qt source: https://download.qt.io/archive/qt/$qtSeries/$qtVersion/single/
License texts and library replacement instructions accompany this build.

WarThunder 2.4.0 source: https://github.com/PowerBroker2/WarThunder
The WarThunder author authorized the MIT license included with this build.

Thunder Viewer is MIT licensed. Its source and build recipe are in
Thunder-Viewer-Source.zip. Other components retain their respective terms.
"@ | Set-Content -Encoding UTF8 (Join-Path $notices.FullName "Sources.txt")
    $sitePackages = & $Python -c "import sysconfig; print(sysconfig.get_path('purelib'))"
    Get-ChildItem -Path $sitePackages -Filter "*.dist-info" -Directory | ForEach-Object {
        $package = $_
        $files = @(Get-ChildItem -LiteralPath $package.FullName -Recurse -File | Where-Object Name -Match "^(LICENSE|COPYING|NOTICE)")
        if ($files.Count -gt 0) {
            $folder = New-Item -ItemType Directory -Path (Join-Path $notices.FullName $package.BaseName)
            foreach ($file in $files) {
                $relative = $file.FullName.Substring($package.FullName.Length + 1)
                $destination = Join-Path $folder.FullName $relative
                New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
                Copy-Item -LiteralPath $file.FullName -Destination $destination
            }
        }
    }
    & $Python -m pip freeze | Set-Content -Encoding UTF8 (Join-Path $notices.FullName "Build-environment.txt")

    $sourceStaging = Join-Path $staging "source"
    New-Item -ItemType Directory -Path $sourceStaging | Out-Null
    Copy-Item -LiteralPath (Join-Path $repo "README.md"), (Join-Path $repo "LICENSE"), (Join-Path $repo ".gitattributes") -Destination $sourceStaging
    foreach ($directory in @("src", "tests", "licenses")) {
        $sourceRoot = Join-Path $repo $directory
        Get-ChildItem -LiteralPath $sourceRoot -File -Recurse | ForEach-Object {
            $relative = $_.FullName.Substring($sourceRoot.Length + 1)
            if ($relative -notmatch '(^|[\\/])(__pycache__|\.venv|build|dist|logs)([\\/]|$)' -and
                $_.Extension -in ".py", ".ui", ".bat", ".ps1", ".sh", ".spec", ".xml", ".txt") {
                $destination = Join-Path (Join-Path $sourceStaging $directory) $relative
                New-Item -ItemType Directory -Path (Split-Path -Parent $destination) -Force | Out-Null
                Copy-Item -LiteralPath $_.FullName -Destination $destination
            }
        }
    }
    $sourceDocs = New-Item -ItemType Directory -Path (Join-Path $sourceStaging "docs")
    foreach ($name in @("logo.png", "dashboard.png", "private-room.png", "relay-hosting.md", "dependency-licenses.md")) {
        Copy-Item -LiteralPath (Join-Path $repo "docs/$name") -Destination $sourceDocs.FullName
    }
    $sourceZip = Join-Path $bundle "Thunder-Viewer-Source.zip"
    Compress-Archive -Path (Join-Path $sourceStaging "*") -DestinationPath $sourceZip

    New-Item -ItemType Directory -Path $dist -Force | Out-Null
    $zip = Join-Path $dist $zipName
    Compress-Archive -LiteralPath $bundle -DestinationPath $zip -Force
    $digest = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
    "$digest  $zipName" | Set-Content -Encoding ascii "$zip.sha256"
    Write-Output $zip
} finally {
    Remove-Item Env:THUNDER_BUILD_CLOUDFLARED -ErrorAction SilentlyContinue
    $resolved = (Resolve-Path -LiteralPath $staging).Path
    $temp = [System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath()).TrimEnd('\')
    if ((Split-Path -Parent $resolved) -eq $temp -and (Split-Path -Leaf $resolved) -like "ThunderViewer-build-*") {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
