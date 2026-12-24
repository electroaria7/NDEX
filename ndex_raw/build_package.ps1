# Build the RAW application with the active Python environment.
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$work = Join-Path $PSScriptRoot "build"
$dist = Join-Path $PSScriptRoot "dist"

python -m pip install -r (Join-Path $repo "requirements.lock") "pyinstaller==6.11.1"
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }

$ov = python -c "import openvino, pathlib; print(pathlib.Path(openvino.__file__).parent / 'libs')"
if ($LASTEXITCODE -ne 0) { throw "Could not find OpenVINO runtime" }

python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name NDEX_RAW --paths $repo `
    --collect-binaries rawpy --copy-metadata rawpy --copy-metadata numpy `
    --collect-binaries lensfunpy --collect-data lensfunpy `
    --add-binary "$ov\openvino.dll;openvino/libs" `
    --add-binary "$ov\openvino_intel_cpu_plugin.dll;openvino/libs" `
    --add-binary "$ov\openvino_intel_gpu_plugin.dll;openvino/libs" `
    --add-binary "$ov\tbb*.dll;openvino/libs" `
    --add-data "$ov\cache.json;openvino/libs" `
    --add-data "$PSScriptRoot\bayer_v1.npz;ndex_raw" `
    --add-data "$PSScriptRoot\bayer_conv.ptx;ndex_raw" `
    --exclude-module openvino.tools --exclude-module openvino_telemetry `
    --collect-submodules numpy._core --hidden-import numpy._core._exceptions `
    --add-data "$repo\vendor\exiftool;vendor\exiftool" `
    --add-data "$repo\assets\branding;assets\branding" `
    --add-data "$repo\ndex_common\locales;ndex_common\locales" `
    --icon "$repo\assets\branding\ndex_icon.ico" `
    --distpath $dist --workpath $work --specpath $work `
    (Join-Path $PSScriptRoot "main.py")
if ($LASTEXITCODE -ne 0) { throw "NDEX RAW packaging failed" }

$exifLicenseDir = Join-Path $dist "Licenses\exiftool"
New-Item -ItemType Directory -Force -Path $exifLicenseDir | Out-Null
Copy-Item "$repo\vendor\exiftool\exiftool_files\LICENSE*" -Destination $exifLicenseDir -Force

foreach ($package in @("rawpy", "numpy", "lensfunpy", "openvino")) {
    $metadata = python -c "from importlib.metadata import files; print(next(p.locate().parent for p in files('$package') if p.name == 'METADATA'))"
    if ($LASTEXITCODE -ne 0) { throw "Could not read metadata for $package" }
    $licenseDir = Join-Path $dist "Licenses\$package"
    New-Item -ItemType Directory -Force -Path $licenseDir | Out-Null
    if (Test-Path (Join-Path $metadata "licenses")) {
        Copy-Item (Join-Path $metadata "licenses\*") -Destination $licenseDir -Recurse -Force
    } else {
        Copy-Item (Join-Path $metadata "LICENSE*") -Destination $licenseDir -Force
    }
}
Copy-Item "$repo\vendor\lensfun\licenses\*" -Destination "$dist\Licenses\lensfunpy" -Force

Push-Location $repo
try {
    python -m ndex_raw.tests.smoke_packaged
    if ($LASTEXITCODE -ne 0) { throw "Packaged NDEX RAW failed to develop the test DNG" }
} finally {
    Pop-Location
}
