def _nearest_pos(tl: dict, target_ms: int, pid_i: int) -> tuple[float | None, float | None]:
    best_dt = 3000
    best_xy = (None, None)
    for frame in tl.get("frames", []):
        for ev in frame.get("events", []):
            if abs(ev.get("timestamp", 0) - target_ms) > best_dt:
                continue
            p = ev.get("position") or {}
            x, y = p.get("x"), p.get("y")
            if x is None or y is None:
                continue
            if ev.get("killerId") == pid_i or ev.get("creatorId") == pid_i or ev.get("victimId") == pid_i:
                best_dt = abs(ev.get("timestamp", 0) - target_ms)
                best_xy = (x, y)
    return best_xy


def collect_extra_layers(tl: dict, me: dict, pid_champ: dict, match_id: str, out: dict) -> None:
    pid_i = me["participantId"]
    pid_s = str(pid_i)
    prev_gold = None

    for frame in tl.get("frames", []):
        ms = frame.get("timestamp", 0)
        f_min = ms // 60000
        pf = (frame.get("participantFrames") or {}).get(pid_s) or {}
        pos = pf.get("position") or {}
        px, py = pos.get("x"), pos.get("y")
        gold = pf.get("totalGold")
        combat_ev = False

        for ev in frame.get("events", []):
            et = ev.get("type")
            p = ev.get("position") or {}
            x, y = p.get("x"), p.get("y")
            ev_ms = ev.get("timestamp", 0)
            sec = ev_ms // 1000
            ts = f"{sec // 60:02d}:{sec % 60:02d}"

            if et == "CHAMPION_KILL" and ev.get("victimId") != pid_i and x is not None and y is not None:
                assists = ev.get("assistingParticipantIds") or []
                is_k = ev.get("killerId") == pid_i
                if is_k or pid_i in assists:
                    combat_ev = combat_ev or is_k
                    out["ka"].append({
                        "x": x, "y": y, "ts": ts,
                        "kind": "KILL" if is_k else "ASSIST",
                        "victim": pid_champ.get(str(ev.get("victimId")), "Unknown"),
                        "match_id": match_id,
                    })
            elif et == "WARD_PLACED" and ev.get("creatorId") == pid_i:
                wt = ev.get("wardType", "WARD")
                if wt == "BLUE_TRINKET" and (x is None or y is None):
                    continue
                wx, wy = (x, y) if (x is not None and y is not None) else _nearest_pos(tl, ev_ms, pid_i)
                if wx is None or wy is None:
                    continue
                if wx < 1200 and wy < 1200:
                    continue
                out["wards"].append({"x": wx, "y": wy, "ts": ts, "wtype": wt, "match_id": match_id})
            elif et in ("TURRET_PLATE_DESTROYED", "BUILDING_KILL", "ELITE_MONSTER_KILL"):
                if ev.get("killerId") == pid_i or pid_i in (ev.get("assistingParticipantIds") or []):
                    combat_ev = True

        if gold is not None:
            if prev_gold is not None and (gold - prev_gold) > 0 and px is not None and py is not None:
                out["gold"].append({
                    "x": px, "y": py, "min": f_min,
                    "delta": gold - prev_gold, "combat": combat_ev,
                    "cs": pf.get("minionsKilled", 0), "match_id": match_id,
                })
            prev_gold = gold

        team_id = me.get("teamId")
        if ms >= 900_000 and px is not None and py is not None:
            out["split_mins"] += 1
            in_enemy = ((px + py) < 14870) if team_id == 200 else ((px + py) > 14870)
            if in_enemy:
                out["enemy_half_mins"] += 1