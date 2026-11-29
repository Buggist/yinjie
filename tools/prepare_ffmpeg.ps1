param(
    [string]$ArchiveUrl = "https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-essentials_build.zip",
    [string]$Sha256 = "e2aaeaa0fdbc397d4794828086424d4aaa2102cef1fb6874f6ffd29c0b88b673",
    [string]$Destination = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Destination) {
    $Destination = Join-Path $root "tools\ffmpeg.exe"
}
$build = Join-Path $root "build"
$archive = Join-Path $build "ffmpeg-8.0.1-essentials_build.zip"
$extracted = Join-Path $build "ffmpeg-8.0.1"
New-Item -ItemType Directory -Force -Path $build, (Split-Path -Parent $Destination) | Out-Null

Invoke-WebRequest -Uri $ArchiveUrl -OutFile $archive
$actual = (Get-FileHash -Algorithm SHA256 -Path $archive).Hash.ToLowerInvariant()
if ($actual -ne $Sha256.ToLowerInvariant()) {
    throw "FFmpeg archive SHA-256 mismatch. Expected $Sha256, got $actual."
}
if (Test-Path $extracted) {
    Remove-Item -Recurse -Force $extracted
}
Expand-Archive -Path $archive -DestinationPath $extracted
$engine = Get-ChildItem -Path $extracted -Filter ffmpeg.exe -Recurse | Select-Object -First 1
if (-not $engine) {
    throw "ffmpeg.exe was not found in the verified archive."
}
Copy-Item -Path $engine.FullName -Destination $Destination -Force
& $Destination -version | Select-Object -First 1
Write-Host "Installed verified FFmpeg to $Destination"
