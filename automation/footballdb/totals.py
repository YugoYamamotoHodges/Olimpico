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


def _fits(r, q, n, year):
    """May n matches be the sum of his whole time there? Not when the page was last changed before he left, or when the years are another man's."""
    return bool(n and r["last_year"] and r["last_year"] < year and same_time(r, q) and n <= 75 * (r["last_year"] - (r["first_year"] or r["last_year"]) + 1))


def _matches(r, n, goals, kind, keepers, issues, done):
    """One figure of a list that counts "all" matches or the "league" alone: fill a gap, or compare."""
    league, every = r["league_appearances"], r["all_appearances"]
    if r["player_id"] in keepers and (goals or 0) > 5 + (r["league_goals"] or 0):           # goals let in
        goals = None
    no_cup = every is not None and every == league and n > every              # not one cup match in all those years: the table on his page doesn't have them
    if kind == "all" and (r["totals_cover"] != "whole spell" or every is None or no_cup):
        if n < (league or 0) or n < (every or 0):
            done["smaller than what we have"] += 1
            return
        if no_cup and r["totals_cover"] == "whole spell":
            issues.add("player_teams", r["player_id"], r["team_id"], "all_appearances", n, every, "L", "S", 1)
        r.update(all_appearances=n, all_goals=goals if goals is not None and goals >= (r["league_goals"] or 0) else r["all_goals"] if r["totals_cover"] == "whole spell" and not no_cup else None, totals_cover="whole spell", has_played=True)
        done["totals put right" if no_cup else "totals filled"] += 1
    elif kind == "league" and league is None:
        if every is not None and n > every:
            done["larger than all matches"] += 1
            return
        r.update(league_appearances=n, league_goals=goals, has_played=True)
        done["league figures filled"] += 1
    else:
        mine, field = (every, "all_appearances") if kind == "all" else (league, "league_appearances")
        done["same" if mine == n else "within 3" if abs(mine - n) <= 3 else "different"] += 1
        if abs(mine - n) > max(3, 0.05 * mine):
            issues.add("player_teams", r["player_id"], r["team_id"], field, mine, n, "S" if kind == "all" else "W", "L", 1)
        return
    seen(r)


def seen(r):
    if "L" not in r["sources"]:
        r["sources"] = "".join(x for x in "WSCLDTH" if x in r["sources"] + "L")
        r["n_sources"] = len(r["sources"])


def from_lists(lists, rows, ids, keepers, issues):
    """Fill the gaps in rows (player_teams). lists: [(page, year of its last edit, team, [(person's page, row)])]; ids: page -> player_id. Returns what was done, counted."""
    by, done = {(r["player_id"], r["team_id"]): r for r in rows}, Counter()
    read, pooled = [], defaultdict(list)
    for page, year, team, people in lists:
        if CAPS_ONLY.search(page):
            continue
        times = Counter(ids.get(who) for who, _ in people)
        use = [(r, q) for who, q in people if times[ids.get(who)] == 1 and q["apps"] is not None and (r := by.get((ids.get(who), team))) and not r["is_current"]]
        known = [(q["apps"], r["league_appearances"], r["all_appearances"]) for r, q in use if r["totals_cover"] == "whole spell" and None not in (r["league_appearances"], r["all_appearances"])]
        read.append((year, use, known, team))
        pooled[team] += known                          # the list of one club is often cut up by number of matches: "(1–24 appearances)"
    for year, use, known, team in read:
        kind = what_it_counts(known) or len(known) < 8 and what_it_counts(pooled[team]) or None
        done[f"lists that count {kind or 'neither, or too short to tell'}"] += 1
        for r, q in use if kind else ():
            if _fits(r, q, q["apps"], year):
                _matches(r, q["apps"], q.get("goals"), kind, keepers, issues, done)
    return done


def from_records(pages, rows, ids, keepers, issues):
    """The same from "List of FC Porto records and statistics" ("Most appearances", "Top scorers"). pages: [(page, year of its last edit, team, [table: [(person's page, {start, end, figures: {column: number}})]])].
    Whether a column counts matches or goals, all of them or the league's, shows in the men we know; a column that fits nobody is left alone."""
    by, done, found = {(r["player_id"], r["team_id"]): r for r in rows}, Counter(), []
    for page, year, team, tables in pages:
        for table in tables:
            times = Counter(who for who, _ in table)
            use = [(r, q) for who, q in table if times[who] == 1 and (r := by.get((ids.get(who), team))) and not r["is_current"]]
            for c in sorted({k for _, q in use for k in q["figures"]}):
                for what in ("appearances", "goals"):
                    league, every = f"league_{what}", f"all_{what}"
                    here = [(r, q, q["figures"][c]) for r, q in use if c in q["figures"]]
                    kind = what_it_counts([(n, r[league], r[every]) for r, _, n in here if r["totals_cover"] == "whole spell" and None not in (r[league], r[every])])
                    if kind:
                        found.append((what, kind, year, here))
    for what, kind, year, here in sorted(found, key=lambda f: f[0]):          # the matches first: goals without matches are only half a total
        done[f"columns with {'every' if kind == 'all' else 'the league'} {what[:-1] if what == 'goals' else 'match'}"] += 1
        for r, q, n in here:
            if what == "appearances":
                if _fits(r, q, n, year):
                    _matches(r, n, None, kind, keepers, issues, done)
            elif kind == "all" and r["player_id"] not in keepers and r["last_year"] and r["last_year"] < year and same_time(r, q):
                if r["all_goals"] is None and n >= (r["league_goals"] or 0) and r["totals_cover"] in (None, "whole spell"):
                    r.update(all_goals=n, totals_cover="whole spell")
                    done["goals filled"] += 1
                    seen(r)
                elif r["totals_cover"] == "whole spell" and r["all_goals"] is not None:
                    done["goals the same" if r["all_goals"] == n else "goals within 3" if abs(r["all_goals"] - n) <= 3 else "goals different"] += 1
                    if abs(r["all_goals"] - n) > max(3, 0.05 * n):
                        issues.add("player_teams", r["player_id"], r["team_id"], "all_goals", r["all_goals"], n, "S", "L", 1)
    return done


def from_scorers(lists, rows, ids, keepers, issues):
    """League matches and goals per club from the all-time scorers of a league. They only count that league, so they fill what is empty and never replace a figure. lists: [(page, person's page, [(team, goals, matches)])]"""
    by, done = {(r["player_id"], r["team_id"]): r for r in rows}, Counter()
    for page, who, clubs in lists:
        for team, goals, matches in clubs:
            pid = ids.get(who)
            r = by.get((pid, team))
            if not r:
                done["not at the club"] += pid is not None
                continue
            league, scored = r["league_appearances"], r["league_goals"]
            if league is None and (r["all_appearances"] is None or matches <= r["all_appearances"]):
                r.update(league_appearances=matches, league_goals=goals, has_played=True)
                done["filled"] += 1
                seen(r)
            elif league is not None and scored is None and matches <= league + 3:
                r["league_goals"] = goals
                done["goals filled"] += 1
                seen(r)
            elif scored is not None:
                done["goals the same" if scored == goals else "goals more here, other leagues" if scored > goals else "goals fewer here"] += 1
                if goals > scored + 3:
                    issues.add("player_teams", pid, team, "league_goals", scored, goals, "W", "L", 2)
    return done


def below_the_league(rows, issues):
    """Nobody has fewer matches or goals in all competitions than in the league alone. Where two sources say so, the total goes. Returns how many went."""
    n = 0
    for r in rows:
        for k in ("appearances", "goals"):
            part, every = r["league_" + k], r["all_" + k]
            if part is not None and every is not None and every < part:
                issues.add("player_teams", r["player_id"], r["team_id"], "all_" + k, None, every, "W", "S", 1)
                r.update({"all_goals": None} if k == "goals" else {"all_appearances": None, "all_goals": None, "totals_cover": None})
                n += 1
    return n


def from_caps(listed, players, rows, issues):
    """Men whose own page is behind FIFA's list of players with 100 caps (Christopher Katongo: 97 and 102): the higher figure stands. listed: {person's page: caps}. Returns how many were raised."""
    by, n = {(r["player_id"], r["team_id"]): r for r in rows}, 0
    for p in players:
        caps = listed.get(p["wikipedia_title"])
        if not caps or not p["national_team_id"] or caps <= (p["caps"] or 0):
            continue
        r = by.get((p["player_id"], p["national_team_id"]))
        issues.add("players", p["player_id"], p["national_team_id"], "caps", caps, p["caps"], "L", "W", 2 if caps - (p["caps"] or 0) > 5 else 1)
        if r and r["league_appearances"] == p["caps"]:            # all for one team
            r["league_appearances"] = caps
            if r["all_appearances"] is not None:
                r["all_appearances"] = max(caps, r["all_appearances"])
            seen(r)
        p["caps"] = caps
        n += 1
    return n
