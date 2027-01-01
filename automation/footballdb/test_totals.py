from people import Issues
from totals import from_lists, what_it_counts


def row(pid, league, every=None, cover=None, years=(1980, 1988), **more):
    return {"player_id": pid, "team_id": 1, "first_year": years[0], "last_year": years[1], "is_current": False, "league_appearances": league, "league_goals": 10 if league else None, "all_appearances": every,
            "all_goals": None, "totals_cover": cover, "has_played": None, "sources": "WS", **more}


WHOLE = [row(i, 100 + i, 130 + i, "whole spell") for i in range(1, 9)]


def line(pid, apps, goals=20, years=(1980, 1988)):
    return f"P{pid}", {"apps": apps, "goals": goals, "start": years[0], "end": years[1]}


def test_what_a_list_counts():
    assert what_it_counts([(150, 120, 150)] * 6 + [(151, 120, 150)]) == "all"
    assert what_it_counts([(120, 120, 150)] * 6) == "league"
    assert what_it_counts([(150, 120, 150)] * 4) is None                                            # too short to tell
    assert what_it_counts([(12, 120, 150)] * 30 + [(150, 120, 150)] * 6) is None                     # caps won while at the club
    assert what_it_counts([(150, 120, 150)] * 6 + [(120, 120, 150)] * 6) is None


def test_the_total_comes_from_the_list_of_the_club():
    rahn, still, back, more = row(50, 227), row(51, 90, is_current=True), row(52, 80, years=(1980, 1999)), row(53, 200)
    rows = WHOLE + [rahn, still, back, more]
    people = [line(i, 130 + i) for i in range(1, 9)] + [line(50, 286, 112), line(51, 95), line(52, 99), line(53, 150)]
    rows.append(lawrenson := row(54, 152, 152, "whole spell", years=(1977, 1981)))                  # not a single cup match in four years
    people.append(line(54, 174, 12, (1977, 1981)))
    done = from_lists([("List of Borussia Mönchengladbach players", 2024, 1, people)], rows, {f"P{i}": i for i in range(60)}, set(), Issues())
    assert (rahn["league_appearances"], rahn["all_appearances"], rahn["all_goals"], rahn["totals_cover"], rahn["sources"]) == (227, 286, 112, "whole spell", "WSL")
    assert still["all_appearances"] is None                     # he is still there, and the list may be old
    assert back["all_appearances"] is None                      # he came back later: the list has only his first stay
    assert more["all_appearances"] is None                      # fewer than his league matches
    assert lawrenson["all_appearances"] == 174
    assert done["totals filled"] == 1 and done["totals put right"] == 1 and done["same"] == 8


def test_goals_let_in_are_no_goals():
    keeper = row(50, 200, league_goals=0)
    from_lists([("List of X players", 2024, 1, [line(i, 130 + i) for i in range(1, 9)] + [line(50, 240, 300)])], WHOLE + [keeper], {f"P{i}": i for i in range(60)}, {50}, Issues())
    assert keeper["all_appearances"] == 240 and keeper["all_goals"] is None


def test_a_league_list_fills_the_league():
    gap = row(50, None)
    from_lists([("List of X players", 2024, 1, [line(i, 100 + i) for i in range(1, 9)] + [line(50, 88, 19)])], WHOLE + [gap], {f"P{i}": i for i in range(60)}, set(), Issues())
    assert (gap["league_appearances"], gap["league_goals"], gap["all_appearances"]) == (88, 19, None)
