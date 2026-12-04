param(
    [string]$Python = 'python',
    [string]$BuildDirectory = (Join-Path $PSScriptRoot '.build'),
    [string]$OutputDirectory = $PSScriptRoot
)

$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'src'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
New-Item -ItemType Directory -Path $BuildDirectory, $OutputDirectory -Force | Out-Null
$build = (Resolve-Path -LiteralPath $BuildDirectory).Path
$dist = Join-Path $build 'dist'
$worker = Join-Path $dist 'lut_worker.exe'

& $Python -m PyInstaller --noconfirm --onefile --noupx --name lut_worker `
    --distpath $dist --workpath (Join-Path $build 'work') --specpath $build `
    (Join-Path $source 'lut_worker.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed to build the converter worker.' }

$exe = Join-Path (Resolve-Path -LiteralPath $OutputDirectory).Path 'S5_LUT_Tag_Converter.exe'
& $csc /nologo /target:winexe /optimize+ /codepage:65001 /reference:System.Web.Extensions.dll `
    "/resource:$worker,S5.LutWorker" "/out:$exe" (Join-Path $source 'LutConverterForm.cs')
if ($LASTEXITCODE -ne 0) { throw 'The C# compiler failed to build the converter interface.' }
Get-Item -LiteralPath $exe
