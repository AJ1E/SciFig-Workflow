<#
.SYNOPSIS
  Safely synchronize the 23 canonical SciFig skills in this repository
  to local Agent global skill directories via Windows directory junctions.
  Removes legacy unprefixed SciFig junctions pointing outside this repo
  without touching any unrelated global skills.
#>
param(
    [switch]$DryRun,
    [switch]$Check
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SkillsSrc = Join-Path $RepoRoot "skills"

$LegacyNames = @(
    "research-visualization","scientific-plotting","scientific-statistics","scientific-schematics",
    "kalman-visualization","federated-learning-visualization","paper-figure-review","figure-data-audit",
    "paper-export","visualization-maintenance","scientific-design-system","figure-composer",
    "figure-blind-review","pdf-preflight","robotics-control-viz",
    "academic-document","academic-typesetting","template-extractor","word-formatting",
    "latex-typesetting","equation-table-citation","pdf-layout-review","document-compliance-diff"
)

$CanonicalSkills = Get-ChildItem -LiteralPath $SkillsSrc -Directory |
    Where-Object { Test-Path (Join-Path $_.FullName "SKILL.md") } |
    Select-Object -ExpandProperty Name | Sort-Object

$TargetRoots = @(
    "$env:USERPROFILE\.agents\skills",
    "$env:USERPROFILE\.gemini\config\skills",
    "$env:USERPROFILE\.codex\skills",
    "$env:USERPROFILE\.claude\skills",
    "$env:USERPROFILE\.config\opencode\skills"
)

$issues = 0
$updated = 0
$ok = 0

foreach ($root in $TargetRoots) {
    if (-not (Test-Path -LiteralPath $root)) { continue }

    # 1. Remove legacy unprefixed junctions that still point outside this repo
    foreach ($legacy in $LegacyNames) {
        $legacyPath = Join-Path $root $legacy
        if (Test-Path -LiteralPath $legacyPath) {
            $item = Get-Item -LiteralPath $legacyPath -Force
            $target = ($item.Target -join ';')
            if ($item.LinkType -and (-not $target.StartsWith($RepoRoot, [System.StringComparison]::OrdinalIgnoreCase))) {
                if ($Check) {
                    Write-Output "[STALE] $legacyPath -> $target"
                    $issues++
                } elseif ($DryRun) {
                    Write-Output "[DRYRUN] Remove legacy junction $legacyPath -> $target"
                } else {
                    cmd /c rmdir "$legacyPath" | Out-Null
                    Write-Output "[REMOVED_LEGACY] $legacyPath"
                    $updated++
                }
            }
        }
    }

    # 2. Ensure all 23 canonical scifig-* junctions point to this repo
    foreach ($skill in $CanonicalSkills) {
        $src = Join-Path $SkillsSrc $skill
        $dst = Join-Path $root $skill
        if (Test-Path -LiteralPath $dst) {
            $item = Get-Item -LiteralPath $dst -Force
            $target = ($item.Target -join ';')
            if ($item.LinkType -and ($target -eq $src)) {
                $ok++
                continue
            }
            if ($Check) {
                Write-Output "[MISMATCH] $dst -> $target (expected $src)"
                $issues++
                continue
            }
            if (-not $item.LinkType) {
                Write-Warning "Skipping non-link directory (possible user local edits): $dst"
                $issues++
                continue
            }
            if ($DryRun) {
                Write-Output "[DRYRUN] Retarget junction $dst -> $src"
            } else {
                cmd /c rmdir "$dst" | Out-Null
                New-Item -ItemType Junction -Path $dst -Target $src | Out-Null
                $updated++
            }
        } else {
            if ($Check) {
                Write-Output "[MISSING] $dst -> $src"
                $issues++
            } elseif ($DryRun) {
                Write-Output "[DRYRUN] Create junction $dst -> $src"
            } else {
                New-Item -ItemType Junction -Path $dst -Target $src | Out-Null
                $updated++
            }
        }
    }
}

Write-Output "Skills sync summary: canonical=$($CanonicalSkills.Count), ok=$ok, updated=$updated, issues=$issues"
if ($Check -and $issues -gt 0) { exit 1 }
