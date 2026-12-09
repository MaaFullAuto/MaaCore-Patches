[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Name,
    [string]$WorkDir,
    [string]$CommitRef = 'HEAD',
    [switch]$FromWorkingTree,
    [switch]$AllowNonCorePaths
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).ProviderPath
$resolvedWorkDir = if ([string]::IsNullOrWhiteSpace($WorkDir)) { Join-Path $RepoRoot 'work' } else { $WorkDir }
$maaSourceDir = Join-Path $resolvedWorkDir 'maa'
$patchesDir = Join-Path $RepoRoot 'patches'

if (-not (Test-Path (Join-Path $maaSourceDir '.git'))) {
    throw "Worktree not found at $maaSourceDir. Run scripts/build-core.ps1 -PrepareOnly first."
}

$sanitizedName = ($Name.Trim().ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-')
if ([string]::IsNullOrWhiteSpace($sanitizedName)) {
    throw "Patch name '$Name' produces an empty slug."
}

New-Item -ItemType Directory -Force -Path $patchesDir | Out-Null

$existingNumbers = @(
    Get-ChildItem -Path $patchesDir -Filter '*.patch' -File -ErrorAction SilentlyContinue |
        ForEach-Object {
            if ($_.Name -match '^(\d{4})-') {
                [int]$Matches[1]
            }
        }
)
$nextNumber = if ($existingNumbers.Count -gt 0) {
    (($existingNumbers | Measure-Object -Maximum).Maximum) + 1
} else {
    1
}
$prefix = $nextNumber.ToString('0000')
$outputPath = Join-Path $patchesDir "$prefix-$sanitizedName.patch"

Push-Location $maaSourceDir
try {
    if ($FromWorkingTree) {
        $changedPaths = @(& git diff --name-only)
        if ($LASTEXITCODE -ne 0) {
            throw 'git diff --name-only failed.'
        }
        if ($changedPaths.Count -eq 0) {
            throw "No unstaged changes found in $maaSourceDir."
        }
        foreach ($changedPath in $changedPaths) {
            if (-not $AllowNonCorePaths -and -not $changedPath.StartsWith('src/MaaCore/')) {
                throw "Changed file '$changedPath' is outside 'src/MaaCore/'. Revert it or pass -AllowNonCorePaths."
            }
        }
        $patchText = & git diff --binary
        if ($LASTEXITCODE -ne 0) {
            throw 'git diff failed.'
        }
        $patchText | Set-Content -Path $outputPath -Encoding UTF8
    } else {
        $changedPaths = @(& git diff-tree --no-commit-id --name-only -r $CommitRef)
        if ($LASTEXITCODE -ne 0) {
            throw "git diff-tree failed for $CommitRef."
        }
        if ($changedPaths.Count -eq 0) {
            throw "Commit $CommitRef has no file changes."
        }
        foreach ($changedPath in $changedPaths) {
            if (-not $AllowNonCorePaths -and -not $changedPath.StartsWith('src/MaaCore/')) {
                throw "Commit $CommitRef touches '$changedPath' outside 'src/MaaCore/'. Split the commit or pass -AllowNonCorePaths."
            }
        }
        $patchText = & git format-patch -1 --stdout $CommitRef
        if ($LASTEXITCODE -ne 0) {
            throw "git format-patch failed for $CommitRef."
        }
        $patchText | Set-Content -Path $outputPath -Encoding UTF8
    }
} finally {
    Pop-Location
}

Write-Host "Exported patch: $outputPath"
