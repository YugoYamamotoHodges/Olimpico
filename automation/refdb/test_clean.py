"""Offline tests for the cleaning rules:  python3 refdb/test_clean.py"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from clean import norm, clean_name, clean_team_label, Membership, merge_people, to_int

assert norm("Martin Ødegaard") == "martin odegaard"
assert norm("Arsenal F.C.") == "arsenal"
assert clean_name("Q12345", "Thomas Müller (footballer)") == "Thomas Müller"
assert clean_name(None, None, "Xavi") == "Xavi"
assert clean_name("Andrcu Onana", "André Onana") == "André Onana"     # Wikipedia title beats a mistyped label
assert clean_name("João Moutinh0", None) is None                       # digits in a name = error
assert clean_name("", "") is None                                # null name -> dropped
assert clean_team_label("Croatia national football team") == "Croatia"
assert to_int("12") == 12 and to_int(None) is None and to_int("-3") is None and to_int("abc") is None

m = Membership("Q1", "T"); m.add("wd", "0")
assert m.check() == {"zero_apps_one_source"} and not m.answer_ready      # Wikidata says 0 apps, nobody agrees
m.add("wp"); assert not m.check() and m.answer_ready and m.confidence == 2
m = Membership("Q2", "T"); m.add("wd", "10", "+2010-01-01", "+2005-01-01")
assert "dates_reversed" in m.check()
m = Membership("Q3", "T"); m.add("wd", "5"); m.add("wd", "7")
assert m.apps["wd"] == 12                                          # two spells at the same club add up
m = Membership("tm:9", "T"); m.add("tm", 0); assert "tm_transfer_only" in m.check()

people, conflicts = merge_people([{"qid": "Q1", "label": "A"}, {"qid": "Q1", "tm": "55"}, {"qid": "Q2", "tm": "55"}, {"label": "no id"}])
assert people["Q1"] == {"qid": "Q1", "label": "A", "tm": "55"}     # same person from two sources merged
assert conflicts == [("55", "Q1", "Q2")]                           # one Transfermarkt id, two Wikidata items
assert len(people) == 2                                            # record with no id dropped
print("clean.py: all tests passed")
