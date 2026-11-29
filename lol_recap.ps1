# ================= CONFIG =================
$localCfgPath = Join-Path $PSScriptRoot "config.local.ps1"
if (-not (Test-Path $localCfgPath)) {
    Write-Host "Missing config.local.ps1! Copy config.example.ps1 to config.local.ps1 and set your API key." -ForegroundColor Red
    exit 1
}
. $localCfgPath
$API_KEY   = $Global:RIOT_API_KEY
$GAME_NAME = $Global:RIOT_GAME_NAME
$TAG_LINE  = $Global:RIOT_TAG_LINE
$COUNT     = 3
$BASE_DIR  = "F:\LOL_Analyzer"
# ==========================================

$RAW_DIR = Join-Path $BASE_DIR "raw_json"
$OUT_DIR = Join-Path $BASE_DIR "reports"
New-Item -ItemType Directory -Force -Path $RAW_DIR, $OUT_DIR | Out-Null

$headers = @{ "X-Riot-Token" = $API_KEY }
$region  = "https://europe.api.riotgames.com"

. "F:\LOL_Analyzer\item_dict.ps1"
# English Item Dictionary (Season 2026)
$itemMap = @{
    # Starters & Wards
    1055="Doran's Blade"; 1054="Doran's Shield"; 1056="Doran's Ring"; 1082="Dark Seal"; 1083="Cull";
    1101="Scorchclaw Pup"; 1102="Gustwalker Hatchling"; 1103="Mosstomper Seedling";
    2055="Control Ward"; 3340="Stealth Ward"; 3363="Farsight Alteration"; 3364="Oracle Lens";
    # Boots
    1001="Boots"; 3047="Plated Steelcaps"; 3111="Mercury's Treads"; 3158="Ionian Boots";
    3006="Berserker's Greaves"; 3009="Boots of Swiftness"; 3020="Sorcerer's Shoes";
    # Basic & Epic Components
    1036="Long Sword"; 1037="Pickaxe"; 1038="B. F. Sword"; 1042="Dagger"; 1043="Recurve Bow";
    1028="Ruby Crystal"; 1029="Cloth Armor"; 1033="Null-Magic Mantle"; 1057="Negatron Cloak"; 1011="Giant's Belt";
    1052="Amplifying Tome"; 1026="Blasting Wand"; 1058="Needlessly Large Rod"; 3070="Tear of the Goddess";
    2420="Seeker's Armguard"; 1053="Vampiric Scepter";
    3057="Sheen"; 3044="Phage"; 3144="Vampiric Scepter"; 3133="Caulfield's Warhammer"; 3123="Executioner's Calling";
    3145="Hextech Alternator"; 3802="Lost Chapter"; 3916="Oblivion Orb"; 2022="Glowing Mote";
    2510="Duskblade/Component"; 3146="Hextech Gunblade";
    # Fighter & Tank Legendaries
    3078="Trinity Force"; 3153="Blade of the Ruined King"; 3161="Spear of Shojin"; 3091="Wit's End";
    3053="Sterak's Gage"; 6631="Stridebreaker"; 6630="Goredrinker"; 3071="Black Cleaver"; 3748="Titanic Hydra";
    3074="Ravenous Hydra"; 6610="Sundered Sky"; 6333="Death's Dance"; 3156="Maw of Malmortius";
    3110="Frozen Heart"; 3143="Randuin's Omen"; 3065="Spirit Visage"; 3026="Guardian Angel"; 3068="Sunfire Aegis"; 6665="Jak'Sho";
    # Mage Legendaries
    3157="Zhonya's Hourglass"; 3115="Nashor's Tooth"; 4633="Riftmaker"; 4645="Shadowflame"; 3089="Rabadon's Deathcap";
    3135="Void Staff"; 3100="Lich Bane"; 3152="Hextech Rocketbelt"; 2503="Blackfire Torch"; 3116="Rylai's Crystal Scepter"; 3165="Morellonomicon"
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

function Get-CachedMatchData($matchId) {
    $infoFile = Join-Path $RAW_DIR "${matchId}_info.json"
    $tlFile   = Join-Path $RAW_DIR "${matchId}_timeline.json"
    $utf8     = New-Object System.Text.UTF8Encoding($false)

    if ((Test-Path $infoFile) -and (Test-Path $tlFile)) {
        Write-Host "  [Cache Hit] Loading $matchId from local raw_json" -ForegroundColor DarkGray
        $infoObj = [System.IO.File]::ReadAllText($infoFile, $utf8) | ConvertFrom-Json
        $tlObj   = [System.IO.File]::ReadAllText($tlFile, $utf8) | ConvertFrom-Json
    } else {
        Write-Host "  [API Fetch] Downloading $matchId to raw_json..." -ForegroundColor Yellow
        $infoObj = Invoke-RestMethod -Uri "$region/lol/match/v5/matches/$matchId" -Headers $headers
        $tlObj   = Invoke-RestMethod -Uri "$region/lol/match/v5/matches/$matchId/timeline" -Headers $headers
        [System.IO.File]::WriteAllText($infoFile, ($infoObj | ConvertTo-Json -Depth 15 -Compress), $utf8)
        [System.IO.File]::WriteAllText($tlFile,   ($tlObj   | ConvertTo-Json -Depth 15 -Compress), $utf8)
        Start-Sleep -Milliseconds 600
    }
    return @{ info = $infoObj.info; tl = $tlObj.info }
}

try {
    $acc = Invoke-RestMethod -Uri "$region/riot/account/v1/accounts/by-riot-id/$GAME_NAME/$TAG_LINE" -Headers $headers
    $puuid = $acc.puuid
    $matchIds = Invoke-RestMethod -Uri "$region/lol/match/v5/matches/by-puuid/$puuid/ids?queue=420&start=0&count=$COUNT" -Headers $headers
    
    $report = @("# EUW Ranked Deep Timeline Report ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))", "")

    foreach ($mid in $matchIds) {
        $data = Get-CachedMatchData $mid
        $info = $data.info
        $tl   = $data.tl

        $me  = $info.participants | Where-Object { $_.puuid -eq $puuid } | Select-Object -First 1
        $opp = $info.participants | Where-Object { $_.teamId -ne $me.teamId -and $_.teamPosition -eq $me.teamPosition } | Select-Object -First 1

        $allyRoster = @()
        $enemyRoster = @()
        $pidChamp = @{}
        foreach ($p in $info.participants) {
            $pidChamp[[string]$p.participantId] = $p.championName
            $tag = "$($p.championName)($($p.kills)/$($p.deaths)/$($p.assists))"
            if ($p.teamId -eq $me.teamId) { $allyRoster += $tag } else { $enemyRoster += $tag }
        }

        $myPid  = [string]$me.participantId
        $oppPid = if ($opp) { [string]$opp.participantId } else { $null }
        $frames = $tl.frames

        $timelineTable = @(
            "| Timestamp | CS (Jungle) | CS Diff | Total Gold | Gold Diff | Level |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |"
        )
        foreach ($min in @(5, 10, 15, 20, 25, 30)) {
            if ($frames.Count -le $min) { break }
            $pf = $frames[$min].participantFrames
            $myF = $pf.$myPid
            $myCs = $myF.minionsKilled + $myF.jungleMinionsKilled
            if ($oppPid) {
                $oppF = $pf.$oppPid
                $oppCs = $oppF.minionsKilled + $oppF.jungleMinionsKilled
                $csDiff = $myCs - $oppCs
                $gDiff  = $myF.totalGold - $oppF.totalGold
                $csStr  = if ($csDiff -ge 0) { "+$csDiff" } else { "$csDiff" }
                $gStr   = if ($gDiff -ge 0) { "+$gDiff" } else { "$gDiff" }
                $timelineTable += "| ${min}m | $myCs (Jng $($myF.jungleMinionsKilled)) | $csStr | $($myF.totalGold) | $gStr | Lv.$($myF.level) vs Lv.$($oppF.level) |"
            } else {
                $timelineTable += "| ${min}m | $myCs (Jng $($myF.jungleMinionsKilled)) | - | $($myF.totalGold) | - | Lv.$($myF.level) |"
            }
        }

        $deathDetails = @()
        $itemTimeline = @()
        foreach ($f in $frames) {
            foreach ($ev in $f.events) {
                $sec = [int][math]::Floor($ev.timestamp / 1000)
                $ts  = "{0:D2}:{1:D2}" -f [int][math]::Floor($sec / 60), [int]($sec % 60)

                if ($ev.type -eq "CHAMPION_KILL" -and $ev.victimId -eq $me.participantId) {
                    $killer = $pidChamp[[string]$ev.killerId]
                    if (-not $killer) { $killer = "Turret/Monster" }
                    $assists = @()
                    if ($ev.assistingParticipantIds) {
                        foreach ($aid in $ev.assistingParticipantIds) { $assists += $pidChamp[[string]$aid] }
                    }
                    $assistStr = if ($assists.Count -gt 0) { " + Assist(" + ($assists -join ", ") + ")" } else { " (Solo Death)" }
                    $zone = Get-MapZone $ev.position.x $ev.position.y
                    $deathDetails += "  - **[$ts]** at [$zone] killed by **$killer**$assistStr"
                }

                if ($ev.type -eq "ITEM_PURCHASED" -and $ev.participantId -eq $me.participantId) {
                    $iid = [int]$ev.itemId
                    if ($iid -ne 2003 -and $iid -ne 2031) {
                        $iName = if ($Global:AllItemMap.ContainsKey($iid)) { $itemMap[$iid] } else { "ItemID:$iid" }
                        $itemTimeline += "$ts($iName)"
                    }
                }
            }
        }

        $teamKills = ($info.participants | Where-Object { $_.teamId -eq $me.teamId } | Measure-Object -Property kills -Sum).Sum
        $teamDmg   = ($info.participants | Where-Object { $_.teamId -eq $me.teamId } | Measure-Object -Property totalDamageDealtToChampions -Sum).Sum
        $kp        = if ($teamKills -gt 0) { [math]::Round((($me.kills + $me.assists) / $teamKills) * 100, 1) } else { 0 }
        $dmgShare  = if ($teamDmg -gt 0) { [math]::Round(($me.totalDamageDealtToChampions / $teamDmg) * 100, 1) } else { 0 }
        
        $durMin  = [math]::Round($info.gameDuration / 60, 1)
        $totCs   = $me.totalMinionsKilled + $me.neutralMinionsKilled
        $csMin   = [math]::Round($totCs / ($info.gameDuration / 60), 1)
        $unspent = $me.goldEarned - $me.goldSpent
        $res     = if ($me.win) { "WIN" } else { "LOSS" }
        $oppName = if ($opp) { $opp.championName } else { "Unknown" }

        $report += "## [$res] $($me.championName) vs $oppName (${durMin}m | $mid)"
        $report += "- **Ally Team**: $($allyRoster -join ' | ')"
        $report += "- **Enemy Team**: $($enemyRoster -join ' | ')"
        $report += "- **Overview**: KDA $($me.kills)/$($me.deaths)/$($me.assists) (KP $kp%) | CS $totCs ($csMin/m, Jng $($me.neutralMinionsKilled)) | Gold $($me.goldEarned) (Unspent $unspent)"
        $report += "- **Combat & Objectives**: Champ Dmg $($me.totalDamageDealtToChampions) ($dmgShare%) | Taken $($me.totalDamageTaken) / Mitigated $($me.damageSelfMitigated) | Turret Dmg $($me.damageDealtToTurrets) (Turrets $($me.turretKills)) | CC Score $($me.timeCCingOthers)"
        $report += "- **Vision**: Vision Score $($me.visionScore) | Wards Placed $($me.wardsPlaced) / Killed $($me.wardsKilled) / Control Wards $($me.visionWardsBoughtInGame)"
        $report += ""
        $report += "**1. 5-Minute Progression Table**"
        $report += ($timelineTable -join "`n")
        $report += ""
        $report += "**2. Item Purchase Timeline**"
        $report += "- " + $(if ($itemTimeline.Count -gt 0) { $itemTimeline -join " -> " } else { "None" })
        $report += ""
        $report += "**3. Death Log (Time / Zone / Killer)**"
        $report += $(if ($deathDetails.Count -gt 0) { $deathDetails -join "`n" } else { "- 0 Deaths" })
        $report += ""
        $report += "---"
        $report += ""
    }

    $finalText = $report -join "`n"
    $fileName  = "recap_$(Get-Date -Format 'yyyyMMdd_HHmm').md"
    $savePath  = Join-Path $OUT_DIR $fileName
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($savePath, $finalText, $utf8NoBom)
    $finalText | clip.exe

    Write-Host "`n>>> Report archived to: $savePath" -ForegroundColor Cyan
    Write-Host ">>> Raw JSON cached in: $RAW_DIR" -ForegroundColor Yellow
    Write-Host ">>> Pure ASCII Markdown copied to clipboard. Press Ctrl+V to paste!" -ForegroundColor Green
}
catch {
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
}