# ================= CONFIG =================
$GAME_NAME = "HungMaauMongGun"
$TAG_LINE  = "1895"
$BASE_DIR  = "F:\LOL_Analyzer"
$LIMIT     = 3   # Analyze N most recent cached matches in raw_json
# ==========================================

$RAW_DIR = Join-Path $BASE_DIR "raw_json"
$OUT_DIR = Join-Path $BASE_DIR "reports"
New-Item -ItemType Directory -Force -Path $OUT_DIR | Out-Null

. "F:\LOL_Analyzer\item_dict.ps1"
# Legendary / Completed First-Item Dictionary (Season 2026)
$legendaryMap = @{
    3078="Trinity Force"; 3153="Blade of the Ruined King"; 3161="Spear of Shojin"; 3091="Wit's End";
    3053="Sterak's Gage"; 6631="Stridebreaker"; 6630="Goredrinker"; 3071="Black Cleaver"; 3748="Titanic Hydra";
    3074="Ravenous Hydra"; 6610="Sundered Sky"; 6333="Death's Dance"; 3156="Maw of Malmortius";
    3110="Frozen Heart"; 3143="Randuin's Omen"; 3065="Spirit Visage"; 3026="Guardian Angel"; 3068="Sunfire Aegis"; 6665="Jak'Sho";
    3157="Zhonya's Hourglass"; 3115="Nashor's Tooth"; 4633="Riftmaker"; 4645="Shadowflame"; 3089="Rabadon's Deathcap";
    3135="Void Staff"; 3100="Lich Bane"; 3152="Hextech Rocketbelt"; 2503="Blackfire Torch"; 3116="Rylai's Crystal Scepter"; 3165="Morellonomicon";
    3031="Infinity Edge"; 3036="Lord Dominik's Regards"; 3094="Rapid Firecannon"; 6672="Kraken Slayer"; 3124="Guinsoo's Rageblade";
    3004="Manamune"; 3042="Muramana"; 3003="Archangel's Staff"; 3040="Seraph's Embrace"; 3142="Youmuu's Ghostblade"; 6692="Eclipse"
}

function Format-Sec($ms) {
    $sec = [int][math]::Floor($ms / 1000)
    return "{0:D2}:{1:D2}" -f [int][math]::Floor($sec / 60), [int]($sec % 60)
}

function Get-MapZone($x, $y) {
    if ($null -eq $x -or $null -eq $y) { return "Unknown" }
    if ($x -lt 4500 -and $y -gt 9500) { return "Top Lane" }
    if ($x -gt 9500 -and $y -lt 4500) { return "Bot Lane" }
    if ([math]::Abs($x - $y) -lt 2200) { return "Mid Lane" }
    if ($x -lt 7000 -and $y -gt 7000 -and ($x + $y) -gt 12500 -and ($x + $y) -lt 16500) { return "Top River / Baron Pit" }
    if ($x -gt 7000 -and $y -lt 7000 -and ($x + $y) -gt 12500 -and ($x + $y) -lt 16500) { return "Bot River / Dragon Pit" }
    if ($x -lt 7500 -and $y -lt 7500) { return "Blue Jungle / Base" }
    if ($x -gt 7500 -and $y -gt 7500) { return "Red Jungle / Base" }
    return "Jungle($x,$y)"
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$infoFiles = Get-ChildItem -Path $RAW_DIR -Filter "*_info.json" | Sort-Object LastWriteTime -Descending | Select-Object -First $LIMIT

if (-not $infoFiles) {
    Write-Host "No cached JSON files found in $RAW_DIR. Run lol_recap.ps1 first." -ForegroundColor Red
    exit
}

$report = @("# EUW Teamfight, Objective & Item-Spike Report ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))", "")

foreach ($fInfo in $infoFiles) {
    $matchId = $fInfo.Name -replace '_info\.json$', ''
    $fTlPath = Join-Path $RAW_DIR "${matchId}_timeline.json"
    if (-not (Test-Path $fTlPath)) { continue }

    Write-Host "Analyzing Teamfights & Objectives for $matchId..." -ForegroundColor Cyan
    $info = ([System.IO.File]::ReadAllText($fInfo.FullName, $utf8NoBom) | ConvertFrom-Json).info
    $tl   = ([System.IO.File]::ReadAllText($fTlPath, $utf8NoBom) | ConvertFrom-Json).info

    $me  = $info.participants | Where-Object { $_.riotIdGameName -eq $GAME_NAME } | Select-Object -First 1
    if (-not $me) { $me = $info.participants | Select-Object -First 1 }
    $opp = $info.participants | Where-Object { $_.teamId -ne $me.teamId -and $_.teamPosition -eq $me.teamPosition } | Select-Object -First 1

    $pidChamp = @{}
    $pidTeam  = @{}
    foreach ($p in $info.participants) {
        $pidChamp[[string]$p.participantId] = $p.championName
        $pidTeam[[string]$p.participantId]  = $p.teamId
    }

    # 1. First Completed Legendary Item Spike Comparison
    $myFirstItem  = "None"
    $oppFirstItem = "None"
    $myFirstMs    = $null
    $oppFirstMs   = $null

    foreach ($frame in $tl.frames) {
        foreach ($ev in $frame.events) {
            if ($ev.type -eq "ITEM_PURCHASED") {
                $iid = [int]$ev.itemId
                if ($Global:LegendaryOnlyMap.ContainsKey($iid)) {
                    if ($ev.participantId -eq $me.participantId -and $null -eq $myFirstMs) {
                        $myFirstMs   = $ev.timestamp
                        $myFirstItem = "$($legendaryMap[$iid]) at $(Format-Sec $ev.timestamp)"
                    }
                    if ($opp -and $ev.participantId -eq $opp.participantId -and $null -eq $oppFirstMs) {
                        $oppFirstMs   = $ev.timestamp
                        $oppFirstItem = "$($legendaryMap[$iid]) at $(Format-Sec $ev.timestamp)"
                    }
                }
            }
        }
    }

    $spikeDiffStr = "N/A"
    if ($null -ne $myFirstMs -and $null -ne $oppFirstMs) {
        $diffSec = [int][math]::Round(($myFirstMs - $oppFirstMs) / 1000)
        if ($diffSec -le 0) {
            $spikeDiffStr = "You completed $([math]::Abs($diffSec))s EARLIER"
        } else {
            $spikeDiffStr = "You completed ${diffSec}s LATER (Vulnerability Window)"
        }
    }

    # 2. Collect All Kill Events & Epic Monster Objectives
    $allKills   = @()
    $objectives = @()

    foreach ($frame in $tl.frames) {
        foreach ($ev in $frame.events) {
            if ($ev.type -eq "CHAMPION_KILL") {
                $allKills += $ev
            }
            if ($ev.type -eq "ELITE_MONSTER_KILL") {
                $ts      = Format-Sec $ev.timestamp
                $mType   = $ev.monsterType
                if ($ev.monsterSubType) { $mType += " ($($ev.monsterSubType))" }
                $side    = if ($ev.killerTeamId -eq $me.teamId) { "ALLY" } else { "ENEMY" }
                $killer  = if ($pidChamp[[string]$ev.killerId]) { $pidChamp[[string]$ev.killerId] } else { "Unknown" }
                
                # Check if user died within 45s prior to this objective
                $preDeath = ""
                foreach ($k in $allKills) {
                    if ($k.victimId -eq $me.participantId -and ($ev.timestamp - $k.timestamp) -ge 0 -and ($ev.timestamp - $k.timestamp) -le 45000) {
                        $preDeath = " [!] You died $([int][math]::Round(($ev.timestamp - $k.timestamp)/1000))s before spawn/take"
                    }
                }
                $objectives += "  - **[$ts]** [$side] **$mType** secured by $killer$preDeath"
            }
        }
    }

    # 3. Cluster Major Teamfights (>= 3 kills within 18 seconds sliding window)
    $teamfights = @()
    $i = 0
    while ($i -lt $allKills.Count) {
        $cluster = @($allKills[$i])
        $j = $i + 1
        while ($j -lt $allKills.Count -and ($allKills[$j].timestamp - $cluster[-1].timestamp) -le 18000) {
            $cluster += $allKills[$j]
            $j++
        }

        if ($cluster.Count -ge 3) {
            $startTs = Format-Sec $cluster[0].timestamp
            $endTs   = Format-Sec $cluster[-1].timestamp
            $zone    = Get-MapZone $cluster[0].position.x $cluster[0].position.y

            $allyKills  = 0
            $enemyKills = 0
            $myRole     = "Absent (0 KP, Survived)"
            $involved   = $false
            $deathOrder = 0
            $myDeathPos = $null

            foreach ($k in $cluster) {
                $deathOrder++
                $vTeam = $pidTeam[[string]$k.victimId]
                if ($vTeam -ne $me.teamId) { $allyKills++ } else { $enemyKills++ }

                if ($k.killerId -eq $me.participantId -or ($k.assistingParticipantIds -contains $me.participantId)) {
                    $involved = $true
                }
                if ($k.victimId -eq $me.participantId) {
                    $myDeathPos = $deathOrder
                }
            }

            if ($null -ne $myDeathPos) {
                $tag = if ($involved) { "Participated & Died (#$myDeathPos death of $($cluster.Count))" } else { "Caught/Died Early (#$myDeathPos death, 0 KP)" }
                $myRole = $tag
            } elseif ($involved) {
                $myRole = "Participated & Survived"
            }

            $outcome = if ($allyKills -gt $enemyKills) { "WON Fight ($allyKills-$enemyKills)" } elseif ($allyKills -lt $enemyKills) { "LOST Fight ($allyKills-$enemyKills)" } else { "EVEN Trade ($allyKills-$enemyKills)" }
            $teamfights += "  - **[$startTs - $endTs]** at [$zone] | **$outcome** | Your Status: **$myRole**"
            $i = $j
        } else {
            $i++
        }
    }

    $durMin  = [math]::Round($info.gameDuration / 60, 1)
    $res     = if ($me.win) { "WIN" } else { "LOSS" }
    $oppName = if ($opp) { $opp.championName } else { "Unknown" }

    $report += "## [$res] $($me.championName) vs $oppName (${durMin}m | $matchId)"
    $report += "**1. First Legendary Item Spike Comparison**"
    $report += "- **Your First Item**: $myFirstItem"
    $report += "- **Enemy $($oppName) First Item**: $oppFirstItem"
    $report += "- **Timing Delta**: **$spikeDiffStr**"
    $report += ""
    $report += "**2. Epic Monsters & Pre-Objective Deaths (Grubs / Herald / Dragons / Baron)**"
    $report += $(if ($objectives.Count -gt 0) { $objectives -join "`n" } else { "- None recorded" })
    $report += ""
    $report += "**3. Major Teamfight Clusters (>= 3 Kills within 18s)**"
    $report += $(if ($teamfights.Count -gt 0) { $teamfights -join "`n" } else { "- No major >=3-kill teamfights detected" })
    $report += ""
    $report += "---"
    $report += ""
}

$finalText = $report -join "`n"
$fileName  = "teamfight_$(Get-Date -Format 'yyyyMMdd_HHmm').md"
$savePath  = Join-Path $OUT_DIR $fileName
[System.IO.File]::WriteAllText($savePath, $finalText, $utf8NoBom)
$finalText | clip.exe

Write-Host "`n>>> Teamfight & Spike report saved to: $savePath" -ForegroundColor Cyan
Write-Host ">>> Pure ASCII Markdown copied to clipboard. Press Ctrl+V to paste!" -ForegroundColor Green