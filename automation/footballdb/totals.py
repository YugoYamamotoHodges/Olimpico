"""Matches and goals from the clubs' own lists of players ("List of Chelsea F.C. players").

Some lists count every match, others the league only, and few say which. It shows in the men whose two figures are known and differ: for 615 of 617 men in the list of Port Vale it is the
figure for all matches. Such a list then gives the total of the men whose own page has league matches only. A list that fits neither way (caps won while at the club) is left alone."""
import re
from collections import Counter, defaultdict

CAPS_ONLY = re.compile(r"(?i)\binternational|\bcaptains?\b")


def near(a, b):
    return abs(a - b) <= max(2, 0.03 * b)


def what_it_counts(known):
    """known: [(figure in the list, league matches, all matches)]. "all", "league", or None when the list is too short to tell or fits neither."""
    n = Counter()
    for x, league, every in known:
        if league == every or near(x, league) and near(x, every) and x not in (league, every):
            continue
        n["all" if x == every else "league" if x == league else "about all" if near(x, every) else "about league" if near(x, league) else "neither"] += 1
    total = sum(n.values())
    for k in ("all", "league"):
        other = "league" if k == "all" else "all"
        mine, theirs = n[k] + n["about " + k], n[other] + n["about " + other]
        if n[k] >= 5 and mine >= 0.85 * (mine + theirs) and n["neither"] <= 0.3 * total:
            return k
    return None


def same_time(r, q):
    """Is the row of the list about his whole time at the club, as the database has it?"""
    return not (r["first_year"] and q.get("start") and abs(r["first_year"] - q["start"]) > 1 or r["last_year"] and q.get("end") and abs(r["last_year"] - q["end"]) > 1 or q.get("start") and not q.get("end"))


def from_lists(lists, rows, ids, keepers, issues):
    """Fill the gaps in rows (player_teams). lists: [(page, year of its last edit, team, [(person's page, row)])]; ids: page -> player_id. Returns what was done, counted."""
    by, done = {(r["player_id"], r["team_id"]): r for r in rows}, Counter()
    read, pooled = [], defaultdict(list)
    for page, year, team, people in lists:
        if CAPS_ONLY.search(page):
            continue
        times = Counter(who for who, _ in people)
        use = [(r, q) for who, q in people if times[who] == 1 and q["apps"] is not None and (r := by.get((ids.get(who), team))) and not r["is_current"]]
        known = [(q["apps"], r["league_appearances"], r["all_appearances"]) for r, q in use if r["totals_cover"] == "whole spell" and None not in (r["league_appearances"], r["all_appearances"])]
        read.append((page, year, team, use, known))
        pooled[team] += known                          # the list of one club is often cut up by number of matches: "(1–24 appearances)"
    for page, year, team, use, known in read:
        kind = what_it_counts(known) or len(known) < 8 and what_it_counts(pooled[team]) or None
        done[f"lists that count {kind or 'neither, or too short to tell'}"] += 1
        if not kind:
            continue
        for r, q in use:
            n, goals, league, every = q["apps"], q.get("goals"), r["league_appearances"], r["all_appearances"]
            if not n or not r["last_year"] or r["last_year"] >= year or not same_time(r, q) or n > 75 * (r["last_year"] - (r["first_year"] or r["last_year"]) + 1):
                continue
            if r["player_id"] in keepers and (goals or 0) > 5 + (r["league_goals"] or 0):       # goals let in
                goals = None
            no_cup = every is not None and every == league and n > every          # not one cup match in all those years: the table on his page doesn't have them
            if kind == "all" and (r["totals_cover"] != "whole spell" or no_cup):
                if n < (league or 0) or n < (every or 0):
                    done["smaller than what we have"] += 1
                    continue
                if no_cup and r["totals_cover"] == "whole spell":
                    issues.add("player_teams", r["player_id"], team, "all_appearances", n, every, "L", "S", 1)
                r.update(all_appearances=n, all_goals=goals if goals is not None and goals >= (r["league_goals"] or 0) else None, totals_cover="whole spell", has_played=True)
                done["totals put right" if no_cup else "totals filled"] += 1
            elif kind == "league" and league is None:
                if every is not None and n > every:
                    done["larger than all matches"] += 1
                    continue
                r.update(league_appearances=n, league_goals=goals, has_played=True)
                done["league figures filled"] += 1
            else:
                mine, field = (every, "all_appearances") if kind == "all" else (league, "league_appearances")
                done["same" if mine == n else "within 3" if abs(mine - n) <= 3 else "different"] += 1
                if abs(mine - n) > max(3, 0.05 * mine):
                    issues.add("player_teams", r["player_id"], team, field, mine, n, "S" if kind == "all" else "W", "L", 1)
                continue
            if "L" not in r["sources"]:
                r["sources"] = "".join(x for x in "WSCLDTH" if x in r["sources"] + "L")
                r["n_sources"] = len(r["sources"])
    return done
