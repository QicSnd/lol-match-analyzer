param(
    [ValidateSet("ALL", "TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")]
    [string]$Role = "ALL"
)

# ================= CONFIG =================
$GAME_NAME = "HungMaauMongGun"
$BASE_DIR  = "F:\LOL_Analyzer"
# ==========================================

$Role = $Role.ToUpper()
. "F:\LOL_Analyzer\item_dict.ps1"

$RAW_DIR = Join-Path $BASE_DIR "raw_json"
$OUT_DIR = Join-Path $BASE_DIR "reports"
New-Item -ItemType Directory -Force -Path $OUT_DIR | Out-Null

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$infoFiles = Get-ChildItem -Path $RAW_DIR -Filter "*_info.json" | Sort-Object LastWriteTime -Descending

if (-not $infoFiles) {
    Write-Host "No cached matches found in $RAW_DIR." -ForegroundColor Red
    exit
}

function Format-MinSec($secTotal) {
    if ($null -eq $secTotal -or $secTotal -le 0) { return "N/A" }
    $m = [int][math]::Floor($secTotal / 60)
    $s = [int]($secTotal % 60)
    return "{0:D2}:{1:D2}" -f $m, $s
}

$records = @()

foreach ($fInfo in $infoFiles) {
    $matchId = $fInfo.Name -replace '_info\.json$', ''
    $fTlPath = Join-Path $RAW_DIR "${matchId}_timeline.json"
    if (-not (Test-Path $fTlPath)) { continue }

    $info = ([System.IO.File]::ReadAllText($fInfo.FullName, $utf8NoBom) | ConvertFrom-Json).info
    $tl   = ([System.IO.File]::ReadAllText($fTlPath, $utf8NoBom) | ConvertFrom-Json).info

    $me = $info.participants | Where-Object { $_.riotIdGameName -eq $GAME_NAME } | Select-Object -First 1
    if (-not $me) { continue }

    # Apply Role Filter
    $pos = if ($me.teamPosition) { $me.teamPosition.ToUpper() } else { "UNKNOWN" }
    if ($Role -ne "ALL" -and $pos -ne $Role) { continue }

    $opp = $info.participants | Where-Object { $_.teamId -ne $me.teamId -and $_.teamPosition -eq $me.teamPosition } | Select-Object -First 1

    $myPid  = [string]$me.participantId
    $oppPid = if ($opp) { [string]$opp.participantId } else { $null }
    $frames = $tl.frames

    $csDiff10 = $null; $gDiff10 = $null
    $csDiff15 = $null; $gDiff15 = $null

    if ($frames.Count -gt 10 -and $oppPid) {
        $m10 = $frames[10].participantFrames.$myPid
        $o10 = $frames[10].participantFrames.$oppPid
        $csDiff10 = ($m10.minionsKilled + $m10.jungleMinionsKilled) - ($o10.minionsKilled + $o10.jungleMinionsKilled)
        $gDiff10  = $m10.totalGold - $o10.totalGold
    }
    if ($frames.Count -gt 15 -and $oppPid) {
        $m15 = $frames[15].participantFrames.$myPid
        $o15 = $frames[15].participantFrames.$oppPid
        $csDiff15 = ($m15.minionsKilled + $m15.jungleMinionsKilled) - ($o15.minionsKilled + $o15.jungleMinionsKilled)
        $gDiff15  = $m15.totalGold - $o15.totalGold
    }

    $firstItemSec    = $null
    $dangerWinDeaths = 0
    $preObjDeaths    = 0
    $myDeathMsList   = @()

    foreach ($frame in $frames) {
        foreach ($ev in $frame.events) {
            if ($ev.type -eq "ITEM_PURCHASED" -and $ev.participantId -eq $me.participantId -and $null -eq $firstItemSec) {
                if ($Global:LegendaryOnlyMap.ContainsKey([int]$ev.itemId)) {
                    $firstItemSec = [int][math]::Round($ev.timestamp / 1000)
                }
            }
            if ($ev.type -eq "CHAMPION_KILL" -and $ev.victimId -eq $me.participantId) {
                $myDeathMsList += $ev.timestamp
                $sec = [int][math]::Floor($ev.timestamp / 1000)
                if ($sec -ge 780 -and $sec -le 870) { $dangerWinDeaths++ }
            }
            if ($ev.type -eq "ELITE_MONSTER_KILL") {
                foreach ($dMs in $myDeathMsList) {
                    if (($ev.timestamp - $dMs) -ge 0 -and ($ev.timestamp - $dMs) -le 45000) {
                        $preObjDeaths++
                    }
                }
            }
        }
    }

    $teamKills = ($info.participants | Where-Object { $_.teamId -eq $me.teamId } | Measure-Object -Property kills -Sum).Sum
    $kp = if ($teamKills -gt 0) { [math]::Round((($me.kills + $me.assists) / $teamKills) * 100, 1) } else { 0 }
    $durMin = [math]::Round($info.gameDuration / 60, 1)
    $totCs  = $me.totalMinionsKilled + $me.neutralMinionsKilled
    $csMin  = [math]::Round($totCs / ($info.gameDuration / 60), 1)

    $records += [PSCustomObject]@{
        MatchId         = $matchId
        Champion        = $me.championName
        Role            = $pos
        Win             = [bool]$me.win
        Duration        = $durMin
        Kills           = $me.kills
        Deaths          = $me.deaths
        Assists         = $me.assists
        KP              = $kp
        CSMin           = $csMin
        CSDiff10        = $csDiff10
        GoldDiff10      = $gDiff10
        CSDiff15        = $csDiff15
        GoldDiff15      = $gDiff15
        FirstItemSec    = $firstItemSec
        DangerWinDeaths = $dangerWinDeaths
        PreObjDeaths    = $preObjDeaths
        ControlWards    = $me.visionWardsBoughtInGame
        VisionScore     = $me.visionScore
    }
}

$totalGames = @($records).Count
if ($totalGames -eq 0) {
    Write-Host "No cached matches matched Role filter: $Role" -ForegroundColor Yellow
    exit
}

$wins    = @($records | Where-Object { $_.Win }).Count
$losses  = $totalGames - $wins
$winRate = [math]::Round(($wins / $totalGames) * 100, 1)

$report = @(
    "# EUW Season Aggregator Report [Role: $Role] ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))",
    "- **Role Filter**: **$Role** | **Matches Analyzed**: **$totalGames** (${wins}W / ${losses}L | Win Rate: **${winRate}%**)",
    ""
)

$report += "## 1. Champion Pool Performance & Laning Summary"
$report += "| Champion | Role | Games | Win Rate | Avg KDA | Avg KP% | Avg CS/m | 10m Gold Diff | 15m CS Diff | Avg 1st Item |"
$report += "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"

$grouped = $records | Group-Object -Property Champion | Sort-Object Count -Descending
foreach ($g in $grouped) {
    $items = $g.Group
    $cnt   = @($items).Count
    $w     = @($items | Where-Object { $_.Win }).Count
    $l     = $cnt - $w
    $wr    = [math]::Round(($w / $cnt) * 100, 1)
    $rTag  = ($items | Select-Object -ExpandProperty Role -Unique) -join "/"
    $avgK  = [math]::Round(($items | Measure-Object Kills -Average).Average, 1)
    $avgD  = [math]::Round(($items | Measure-Object Deaths -Average).Average, 1)
    $avgA  = [math]::Round(($items | Measure-Object Assists -Average).Average, 1)
    $avgKP = [math]::Round(($items | Measure-Object KP -Average).Average, 1)
    $avgCS = [math]::Round(($items | Measure-Object CSMin -Average).Average, 1)

    $validG10  = @($items | Where-Object { $null -ne $_.GoldDiff10 })
    $avgG10    = if ($validG10.Count -gt 0) { [int][math]::Round(($validG10 | Measure-Object GoldDiff10 -Average).Average) } else { 0 }
    $g10Str    = if ($avgG10 -ge 0) { "+$avgG10" } else { "$avgG10" }

    $validCS15 = @($items | Where-Object { $null -ne $_.CSDiff15 })
    $avgCS15   = if ($validCS15.Count -gt 0) { [math]::Round(($validCS15 | Measure-Object CSDiff15 -Average).Average, 1) } else { 0 }
    $cs15Str   = if ($avgCS15 -ge 0) { "+$avgCS15" } else { "$avgCS15" }

    $validItem = @($items | Where-Object { $null -ne $_.FirstItemSec })
    $avgItemT  = if ($validItem.Count -gt 0) { Format-MinSec ([int][math]::Round(($validItem | Measure-Object FirstItemSec -Average).Average)) } else { "N/A" }

    $report += "| **$($g.Name)** | $rTag | $cnt (${w}W-${l}L) | $wr% | $avgK/$avgD/$avgA | $avgKP% | $avgCS | $g10Str | $cs15Str | $avgItemT |"
}

$report += ""
$report += "## 2. Win vs Loss Key Metric Correlation"
$report += "| Metric | WIN Avg ($wins games) | LOSS Avg ($losses games) | Delta (Win - Loss) | Impact Signal |"
$report += "| :--- | :--- | :--- | :--- | :--- |"

function Get-SplitAvg($subset, $prop) {
    $valid = @($subset | Where-Object { $null -ne $_.$prop })
    if ($valid.Count -eq 0) { return $null }
    return [math]::Round(($valid | Measure-Object $prop -Average).Average, 2)
}

$winSet  = @($records | Where-Object { $_.Win })
$lossSet = @($records | Where-Object { -not $_.Win })

$metrics = @(
    @{ Name="10m Gold Diff"; Prop="GoldDiff10"; Unit="g"; LowerBetter=$false },
    @{ Name="15m Gold Diff"; Prop="GoldDiff15"; Unit="g"; LowerBetter=$false },
    @{ Name="15m CS Diff"; Prop="CSDiff15"; Unit=" cs"; LowerBetter=$false },
    @{ Name="1st Legendary Item Time"; Prop="FirstItemSec"; Unit="s"; LowerBetter=$true },
    @{ Name="Total Deaths / Game"; Prop="Deaths"; Unit=""; LowerBetter=$true },
    @{ Name="13:00-14:30 Window Deaths"; Prop="DangerWinDeaths"; Unit=""; LowerBetter=$true },
    @{ Name="Pre-Objective Deaths (<45s)"; Prop="PreObjDeaths"; Unit=""; LowerBetter=$true },
    @{ Name="Kill Participation (KP%)"; Prop="KP"; Unit="%"; LowerBetter=$false },
    @{ Name="Control Wards Bought"; Prop="ControlWards"; Unit=""; LowerBetter=$false }
)

foreach ($m in $metrics) {
    $wVal = Get-SplitAvg $winSet $m.Prop
    $lVal = Get-SplitAvg $lossSet $m.Prop

    $wDisp = if ($null -eq $wVal) { "N/A" } elseif ($m.Prop -eq "FirstItemSec") { Format-MinSec ([int]$wVal) } else { "$wVal$($m.Unit)" }
    $lDisp = if ($null -eq $lVal) { "N/A" } elseif ($m.Prop -eq "FirstItemSec") { Format-MinSec ([int]$lVal) } else { "$lVal$($m.Unit)" }

    if ($null -ne $wVal -and $null -ne $lVal) {
        $diff = [math]::Round($wVal - $lVal, 1)
        $diffStr = if ($diff -ge 0) { "+$diff$($m.Unit)" } else { "$diff$($m.Unit)" }
        $signal = if ($m.LowerBetter) {
            if ($diff -lt 0) { "Strong Positive (Lower in Wins)" } elseif ($diff -gt 0) { "Inverse / Noisy" } else { "Neutral" }
        } else {
            if ($diff -gt 0) { "Strong Positive (Higher in Wins)" } elseif ($diff -lt 0) { "Inverse / Noisy" } else { "Neutral" }
        }
    } else {
        $diffStr = "N/A"
        $signal  = "Need Both W & L Data"
    }
    $report += "| **$($m.Name)** | $wDisp | $lDisp | $diffStr | $signal |"
}

$report += ""
$report += "## 3. Cached Match Ledger"
$report += "| Match ID | Role | Result | Champion | KDA | 15m Gold Diff | 1st Item | Pre-Obj Deaths |"
$report += "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"
foreach ($r in $records) {
    $resStr = if ($r.Win) { "WIN" } else { "LOSS" }
    $g15Str = if ($null -ne $r.GoldDiff15) { if ($r.GoldDiff15 -ge 0) { "+$($r.GoldDiff15)" } else { "$($r.GoldDiff15)" } } else { "-" }
    $itStr  = Format-MinSec $r.FirstItemSec
    $report += "| $($r.MatchId) | $($r.Role) | **$resStr** | $($r.Champion) | $($r.Kills)/$($r.Deaths)/$($r.Assists) | $g15Str | $itStr | $($r.PreObjDeaths) |"
}

$finalText = $report -join "`n"
$fileName  = "season_summary_${Role}_$(Get-Date -Format 'yyyyMMdd_HHmm').md"
$savePath  = Join-Path $OUT_DIR $fileName
[System.IO.File]::WriteAllText($savePath, $finalText, $utf8NoBom)
$finalText | clip.exe

Write-Host "`n>>> Filtered ($Role) report saved to: $savePath" -ForegroundColor Cyan
Write-Host ">>> Pure ASCII Markdown copied to clipboard. Press Ctrl+V to paste!" -ForegroundColor Green