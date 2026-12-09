[CmdletBinding()]
param(
    [string]$UpstreamTag,
    [string]$MaaFrameworkTag,
    [int]$PatchRevision = 0,
    [string]$UpstreamRepo = 'https://github.com/MaaAssistantArknights/MaaAssistantArknights.git',
    [string]$Generator,
    [ValidateSet('RelWithDebInfo', 'Release', 'Debug')]
    [string]$Configuration = 'RelWithDebInfo',
    [string]$WorkDir,
    [string]$DistDir,
    [string]$CacheDir,
    [switch]$CleanWork,
    [switch]$SkipPatches,
    [switch]$AllowNonCorePaths,
    [switch]$SkipMaaDeps,
    [switch]$SkipMaaFramework,
    [switch]$PrepareOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).ProviderPath

function Read-PinnedTag {
    param(
        [string]$ExplicitValue,
        [string]$FileName
    )
    if (-not [string]::IsNullOrWhiteSpace($ExplicitValue)) {
        return $ExplicitValue.Trim()
    }
    $filePath = Join-Path $RepoRoot $FileName
    if (-not (Test-Path $filePath)) {
        throw "Missing pinned version file: $filePath"
    }
    $content = (Get-Content -Raw -Path $filePath).Trim()
    if ([string]::IsNullOrWhiteSpace($content)) {
        throw "Pinned version file is empty: $filePath"
    }
    return $content
}

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$WorkingDirectory = $RepoRoot
    )
    Push-Location $WorkingDirectory
    try {
        Write-Host ">> $FilePath $($Arguments -join ' ')"
        & $FilePath @Arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
        }
    } finally {
        Pop-Location
    }
}

function Resolve-PythonCommand {
    foreach ($candidate in @('python3', 'python', 'py')) {
        $found = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($null -ne $found) {
            return $found.Source
        }
    }
    throw 'Python executable not found in PATH (tried python3, python, py).'
}

function Resolve-CMakeCommand {
    param([string]$CacheRoot)
    $found = Get-Command 'cmake' -ErrorAction SilentlyContinue
    if ($null -ne $found) {
        return $found.Source
    }

    $vswhereCandidates = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'),
        (Join-Path $env:ProgramFiles 'Microsoft Visual Studio\Installer\vswhere.exe')
    ) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) -and (Test-Path $_) }

    foreach ($vswherePath in $vswhereCandidates) {
        $vsPaths = & $vswherePath -all -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null
        if ($LASTEXITCODE -eq 0 -and $vsPaths) {
            foreach ($vsPath in $vsPaths) {
                $bundled = Join-Path $vsPath.Trim() 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
                if (Test-Path $bundled) {
                    return $bundled
                }
            }
        }
    }

    $version = '3.31.6'
    $expectedSha256 = 'd163cd3ab4959b0a53fa8988f2ddbd2e6c501658201e6a154386bad9dbe4f836'
    $cmakeCache = Join-Path $CacheRoot "cmake-$version"
    $cmakeExe = Join-Path $cmakeCache "cmake-$version-windows-x86_64\bin\cmake.exe"
    if (Test-Path $cmakeExe) {
        return $cmakeExe
    }

    New-Item -ItemType Directory -Force -Path $cmakeCache | Out-Null
    $zipPath = Join-Path $cmakeCache "cmake-$version-windows-x86_64.zip"
    if (-not (Test-Path $zipPath)) {
        $url = "https://github.com/Kitware/CMake/releases/download/v$version/cmake-$version-windows-x86_64.zip"
        Write-Host "CMake not found in PATH; downloading portable CMake $version -> $zipPath"
        Invoke-WebRequest -Uri $url -OutFile $zipPath
    }
    $actualSha256 = (Get-FileHash -Path $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($actualSha256 -ne $expectedSha256) {
        Remove-Item -Force $zipPath
        throw "Portable CMake SHA-256 mismatch: expected $expectedSha256, got $actualSha256"
    }
    Expand-Archive -Path $zipPath -DestinationPath $cmakeCache -Force
    if (-not (Test-Path $cmakeExe)) {
        throw "Extracted portable CMake missing executable: $cmakeExe"
    }
    return $cmakeExe
}

function Resolve-VsGenerator {
    param([string]$ExplicitGenerator)
    if (-not [string]::IsNullOrWhiteSpace($ExplicitGenerator)) {
        return $ExplicitGenerator
    }

    $vswhereCandidates = @(
        (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'),
        (Join-Path $env:ProgramFiles 'Microsoft Visual Studio\Installer\vswhere.exe')
    ) | Where-Object { -not [string]::IsNullOrWhiteSpace($_) -and (Test-Path $_) }

    foreach ($vswherePath in $vswhereCandidates) {
        $majorVersions = & $vswherePath -all -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property catalog_productLineVersion 2>$null
        if ($LASTEXITCODE -eq 0 -and $majorVersions) {
            $versions = @($majorVersions | ForEach-Object { $_.Trim() } | Where-Object { $_ })
            if ($versions -contains '18' -or $versions -contains '2026') {
                return 'Visual Studio 18 2026'
            }
            if ($versions -contains '17' -or $versions -contains '2022') {
                return 'Visual Studio 17 2022'
            }
        }

        $installVersions = & $vswherePath -all -prerelease -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion 2>$null
        if ($LASTEXITCODE -eq 0 -and $installVersions) {
            foreach ($rawVersion in $installVersions) {
                $trimmed = $rawVersion.Trim()
                if ($trimmed.StartsWith('18.')) {
                    return 'Visual Studio 18 2026'
                }
                if ($trimmed.StartsWith('17.')) {
                    return 'Visual Studio 17 2022'
                }
            }
        }
    }

    throw 'No Visual Studio 2022/2026 C++ x64 toolset found via vswhere.exe. Pass -Generator explicitly.'
}

function Test-PatchScope {
    param(
        [string]$SourceDir,
        [string]$PatchPath,
        [bool]$AllowOutsideCore
    )
    Push-Location $SourceDir
    try {
        $numstatLines = & git apply --numstat $PatchPath
        if ($LASTEXITCODE -ne 0) {
            throw "Failed to inspect patch paths: $PatchPath"
        }
        foreach ($line in $numstatLines) {
            if ([string]::IsNullOrWhiteSpace($line)) {
                continue
            }
            $parts = $line -split "`t"
            if ($parts.Length -lt 3) {
                continue
            }
            $targetPath = $parts[2].Trim()
            if (-not $AllowOutsideCore -and -not $targetPath.StartsWith('src/MaaCore/')) {
                throw "Patch '$PatchPath' touches non-Core path '$targetPath'. Only 'src/MaaCore/' is allowed unless -AllowNonCorePaths is specified."
            }
        }
    } finally {
        Pop-Location
    }
}

function Install-MaaFrameworkControlUnits {
    param(
        [string]$Tag,
        [string]$CacheRoot,
        [string]$TargetDistDir
    )
    $frameworkCacheDir = Join-Path $CacheRoot "maaframework-$Tag"
    $extractDir = Join-Path $frameworkCacheDir 'extracted'
    New-Item -ItemType Directory -Force -Path $frameworkCacheDir | Out-Null

    $cachedZip = Get-ChildItem -Path $frameworkCacheDir -Filter '*win-x86_64*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -eq $cachedZip) {
        $headers = @{ 'User-Agent' = 'maa-core-patches-builder' }
        if (-not [string]::IsNullOrWhiteSpace($env:GITHUB_TOKEN)) {
            $headers['Authorization'] = "Bearer $($env:GITHUB_TOKEN)"
        }
        $releaseUrl = "https://api.github.com/repos/MaaXYZ/MaaFramework/releases/tags/$Tag"
        Write-Host "Fetching MaaFramework release metadata: $releaseUrl"
        $release = Invoke-RestMethod -Uri $releaseUrl -Headers $headers
        $asset = $release.assets | Where-Object { $_.name -like '*win-x86_64*.zip' } | Select-Object -First 1
        if ($null -eq $asset) {
            throw "Could not find a *win-x86_64*.zip asset in MaaXYZ/MaaFramework release $Tag."
        }
        $zipPath = Join-Path $frameworkCacheDir $asset.name
        Write-Host "Downloading $($asset.browser_download_url) -> $zipPath"
        Invoke-WebRequest -Uri $asset.browser_download_url -Headers $headers -OutFile $zipPath
        $cachedZip = Get-Item $zipPath
    } else {
        Write-Host "Using cached MaaFramework archive: $($cachedZip.FullName)"
    }

    if (-not (Test-Path (Join-Path $extractDir 'bin'))) {
        if (Test-Path $extractDir) {
            Remove-Item -Recurse -Force $extractDir
        }
        Expand-Archive -Path $cachedZip.FullName -DestinationPath $extractDir -Force
    }

    $binDir = Join-Path $extractDir 'bin'
    $copiedFiles = @()
    foreach ($pattern in @('*Win32ControlUnit*', '*AdbControlUnit*')) {
        $matches = Get-ChildItem -Path $binDir -Filter $pattern -File -ErrorAction SilentlyContinue
        if (-not $matches) {
            throw "Expected MaaFramework binaries matching '$pattern' under $binDir"
        }
        foreach ($file in $matches) {
            Copy-Item -Path $file.FullName -Destination (Join-Path $TargetDistDir $file.Name) -Force
            $copiedFiles += $file.Name
        }
    }
    return $copiedFiles
}

$resolvedUpstreamTag = Read-PinnedTag -ExplicitValue $UpstreamTag -FileName 'upstream-tag.txt'
$resolvedFrameworkTag = Read-PinnedTag -ExplicitValue $MaaFrameworkTag -FileName 'maaframework-tag.txt'
$resolvedWorkDir = if ([string]::IsNullOrWhiteSpace($WorkDir)) { Join-Path $RepoRoot 'work' } else { $WorkDir }
$resolvedDistDir = if ([string]::IsNullOrWhiteSpace($DistDir)) { Join-Path $RepoRoot 'dist' } else { $DistDir }
$resolvedCacheDir = if ([string]::IsNullOrWhiteSpace($CacheDir)) { Join-Path $RepoRoot '.cache' } else { $CacheDir }
$maaSourceDir = Join-Path $resolvedWorkDir 'maa'
$buildDir = Join-Path $maaSourceDir 'build'
$patchesDir = Join-Path $RepoRoot 'patches'

New-Item -ItemType Directory -Force -Path $resolvedWorkDir, $resolvedCacheDir | Out-Null

if ($CleanWork -and (Test-Path $maaSourceDir)) {
    Write-Host "Cleaning existing worktree: $maaSourceDir"
    Remove-Item -Recurse -Force $maaSourceDir
}

if (-not (Test-Path (Join-Path $maaSourceDir '.git'))) {
    Invoke-Checked -FilePath 'git' -Arguments @(
        '-c', 'core.autocrlf=false',
        'clone',
        '--depth', '1',
        '--branch', $resolvedUpstreamTag,
        $UpstreamRepo,
        $maaSourceDir
    )
} else {
    if (Test-Path (Join-Path $maaSourceDir '.git\rebase-apply')) {
        & git -C $maaSourceDir am --abort 2>$null | Out-Null
    }
    Invoke-Checked -FilePath 'git' -Arguments @('fetch', '--depth', '1', 'origin', 'tag', $resolvedUpstreamTag) -WorkingDirectory $maaSourceDir
    Invoke-Checked -FilePath 'git' -Arguments @('checkout', '--force', "refs/tags/$resolvedUpstreamTag") -WorkingDirectory $maaSourceDir
    Invoke-Checked -FilePath 'git' -Arguments @('reset', '--hard', 'HEAD') -WorkingDirectory $maaSourceDir
    Invoke-Checked -FilePath 'git' -Arguments @('clean', '-fd', '-e', 'build') -WorkingDirectory $maaSourceDir
}

Invoke-Checked -FilePath 'git' -Arguments @(
    'submodule', 'update', '--init', '--depth', '1',
    'src/MaaUtils',
    '3rdparty/EmulatorExtras'
) -WorkingDirectory $maaSourceDir

$appliedPatches = @()
if (-not $SkipPatches -and (Test-Path $patchesDir)) {
    $patchFiles = @(Get-ChildItem -Path $patchesDir -Filter '*.patch' -File | Sort-Object Name)
    foreach ($patchFile in $patchFiles) {
        Test-PatchScope -SourceDir $maaSourceDir -PatchPath $patchFile.FullName -AllowOutsideCore:$AllowNonCorePaths
        $firstLine = Get-Content -Path $patchFile.FullName -TotalCount 1
        if ($firstLine -like 'From *') {
            Invoke-Checked -FilePath 'git' -Arguments @(
                '-c', 'user.name=maa-core-patches',
                '-c', 'user.email=patches@local',
                '-c', 'commit.gpgsign=false',
                'am', '--3way',
                $patchFile.FullName
            ) -WorkingDirectory $maaSourceDir
        } else {
            Invoke-Checked -FilePath 'git' -Arguments @('apply', '--3way', '--index', $patchFile.FullName) -WorkingDirectory $maaSourceDir
            Invoke-Checked -FilePath 'git' -Arguments @(
                '-c', 'user.name=maa-core-patches',
                '-c', 'user.email=patches@local',
                '-c', 'commit.gpgsign=false',
                'commit', '-m', "patch: $($patchFile.Name)"
            ) -WorkingDirectory $maaSourceDir
        }
        $appliedPatches += $patchFile.Name
    }
}

if ($PrepareOnly) {
    Write-Host "Prepared worktree at $maaSourceDir (upstream=$resolvedUpstreamTag, patches=$($appliedPatches.Count))."
    exit 0
}

if (-not $SkipMaaDeps) {
    $pythonExe = Resolve-PythonCommand
    Invoke-Checked -FilePath $pythonExe -Arguments @(
        'tools/maadeps-download.py',
        'x64-windows',
        '--cache-asset'
    ) -WorkingDirectory $maaSourceDir
}

$cmakeExe = Resolve-CMakeCommand -CacheRoot $resolvedCacheDir
$vsGenerator = Resolve-VsGenerator -ExplicitGenerator $Generator
$effectiveRevision = if ($PatchRevision -gt 0) {
    $PatchRevision
} elseif ($appliedPatches.Count -gt 0) {
    $appliedPatches.Count
} else {
    0
}
$versionLabel = if ($effectiveRevision -gt 0) {
    "$resolvedUpstreamTag+patches.$effectiveRevision"
} else {
    $resolvedUpstreamTag
}

Write-Host "Configuring MaaCore with generator '$vsGenerator' (cmake=$cmakeExe, version=$versionLabel)"
Invoke-Checked -FilePath $cmakeExe -Arguments @(
    '-S', $maaSourceDir,
    '-B', $buildDir,
    '-G', $vsGenerator,
    '-A', 'x64',
    '-DMAADEPS_TRIPLET=maa-x64-windows',
    '-DBUILD_WPF_GUI=OFF',
    '-DBUILD_DEBUG_DEMO=OFF',
    '-DBUILD_RESOURCE_UPDATER=OFF',
    '-DINSTALL_RESOURCE=OFF',
    '-DINSTALL_PYTHON=OFF',
    '-DINSTALL_FLATTEN=ON',
    '-DWITH_EMULATOR_EXTRAS=ON',
    "-DMAA_HASH_VERSION=$versionLabel"
) -WorkingDirectory $maaSourceDir

$parallelJobs = if ([string]::IsNullOrWhiteSpace($env:NUMBER_OF_PROCESSORS)) { '4' } else { $env:NUMBER_OF_PROCESSORS }
Invoke-Checked -FilePath $cmakeExe -Arguments @(
    '--build', $buildDir,
    '--target', 'MaaCore',
    '--config', $Configuration,
    '--parallel', $parallelJobs
) -WorkingDirectory $maaSourceDir

if (Test-Path $resolvedDistDir) {
    Remove-Item -Recurse -Force $resolvedDistDir
}
New-Item -ItemType Directory -Force -Path $resolvedDistDir | Out-Null

Invoke-Checked -FilePath $cmakeExe -Arguments @(
    '--install', $buildDir,
    '--config', $Configuration,
    '--prefix', $resolvedDistDir
) -WorkingDirectory $maaSourceDir

# Strip headers, PDBs, and debug folders from the runtime output directory.
Get-ChildItem -Path $resolvedDistDir -Include '*.h', '*.pdb' -File -ErrorAction SilentlyContinue | Remove-Item -Force
$debugFolder = Join-Path $resolvedDistDir 'msvc-debug'
if (Test-Path $debugFolder) {
    Remove-Item -Recurse -Force $debugFolder
}

$controlUnits = @()
if (-not $SkipMaaFramework) {
    $controlUnits = Install-MaaFrameworkControlUnits -Tag $resolvedFrameworkTag -CacheRoot $resolvedCacheDir -TargetDistDir $resolvedDistDir
}

$coreDllPath = Join-Path $resolvedDistDir 'MaaCore.dll'
if (-not (Test-Path $coreDllPath)) {
    throw "Expected build output missing: $coreDllPath"
}

$coreHash = (Get-FileHash -Path $coreDllPath -Algorithm SHA256).Hash.ToLowerInvariant()
$upstreamCommit = (& git -C $maaSourceDir rev-parse "refs/tags/$resolvedUpstreamTag").Trim()
$patchesRepoSha = ''
try {
    $patchesRepoSha = (& git -C $RepoRoot rev-parse HEAD 2>$null).Trim()
} catch {
    $patchesRepoSha = ''
}
$manifest = [ordered]@{
    upstream_tag        = $resolvedUpstreamTag
    upstream_commit     = $upstreamCommit
    maaframework_tag    = $resolvedFrameworkTag
    patch_revision      = $effectiveRevision
    patch_count         = $appliedPatches.Count
    patches_repo_sha    = $patchesRepoSha
    version_label       = $versionLabel
    configuration       = $Configuration
    generator           = $vsGenerator
    applied_patches     = $appliedPatches
    control_units       = $controlUnits
    maa_core_dll        = 'MaaCore.dll'
    maa_core_sha256     = $coreHash
    built_at_utc        = (Get-Date).ToUniversalTime().ToString('o')
}
$manifestPath = Join-Path $resolvedDistDir 'manifest.json'
$manifest | ConvertTo-Json -Depth 4 | Set-Content -Path $manifestPath -Encoding UTF8

Write-Host "Build complete:"
Write-Host "  MaaCore.dll : $coreDllPath"
Write-Host "  SHA-256     : $coreHash"
Write-Host "  Manifest    : $manifestPath"
