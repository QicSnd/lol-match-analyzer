def collect_extra_layers(tl: dict, me: dict, pid_champ: dict, match_id: str, out: dict) -> None:
    pid_i = me["participantId"]
    pid_s = str(pid_i)
    prev_gold = None
    split_pts = []

    for frame in tl.get("frames", []):
        ms = frame.get("timestamp", 0)
        f_min = ms // 60000
        pf = (frame.get("participantFrames") or {}).get(pid_s) or {}
        pos = pf.get("position") or {}
        gold = pf.get("totalGold")
        combat_ev = False

        for ev in frame.get("events", []):
            et = ev.get("type")
            p = ev.get("position") or {}
            x, y = p.get("x"), p.get("y")
            sec = ev.get("timestamp", 0) // 1000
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
            elif et == "WARD_PLACED" and ev.get("creatorId") == pid_i and x is not None and y is not None:
                wt = ev.get("wardType", "")
                if wt and wt != "UNDEFINED":
                    out["wards"].append({"x": x, "y": y, "ts": ts, "wtype": wt, "match_id": match_id})
            elif et in ("TURRET_PLATE_DESTROYED", "BUILDING_KILL", "ELITE_MONSTER_KILL"):
                if ev.get("killerId") == pid_i or pid_i in (ev.get("assistingParticipantIds") or []):
                    combat_ev = True

        if gold is not None:
            if prev_gold is not None and (gold - prev_gold) > 0 and pos.get("x") is not None and pos.get("y") is not None:
                out["gold"].append({
                    "x": pos["x"], "y": pos["y"], "min": f_min,
                    "delta": gold - prev_gold, "combat": combat_ev,
                    "cs": pf.get("minionsKilled", 0), "match_id": match_id,
                })
            prev_gold = gold

        if ms >= 900_000 and pos.get("x") is not None and pos.get("y") is not None:
            split_pts.append({"x": pos["x"], "y": pos["y"], "min": f_min, "match_id": match_id})

    if split_pts:
        out["trails"].append(split_pts)
