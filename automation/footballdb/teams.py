"""Teams, countries, competitions and grounds: who is who, what kind of team it is, and which country it belongs to."""
import re
from collections import Counter, defaultdict

from names import fold
from pages import base_title

WOMEN = re.compile(r"\b(?:minute)?wom[ae]n|\bladies\b|\bw\.?f\.?c\b|\(w\)|femen[iìí]|f[eé]min|femin|\bgirls|\bdam(?:er|fotboll|lag)\b|kvinne|frauen|\bvrouwen|\bž?fk ljuboten|calcio femminile|\bWFC\b|\blfc\b(?=.*ladies)", re.I)
# other kinds of football, and other sports whose name can also be part of a football club's: Rugby Town, Lima Cricket and Football Club, a sports club with a hockey side
_NOT_ELEVEN = r"futsal|beach soccer|indoor soccer|arena soccer|\bfive-a-side|mini-?football|esports(?! de )|paralympic|amputee|walking football|\bsocca\b|homeless world cup|goalball|calcio a (?:5|cinque)|f[uú]tbol (?:de )?(?:sala|playa|7)|futebol de (?:salão|praia)|deaf|\bcerebral|blind(?!heim)"
_OTHER_SPORT = r"rugby|cricket|hockey|basketball|baseball|softball|gridiron|american football|australian rules|gaelic|hurling|camogie|\bGAA\b|\bcounty (?:football )?team\b|volleyball|handball|water polo|men's tennis|auto racing|motorsport"
NOT_ELEVEN, OTHER_CODE = re.compile(_NOT_ELEVEN, re.I), re.compile(_NOT_ELEVEN + "|" + _OTHER_SPORT, re.I)
FOOTBALL_CLUB = re.compile(r"(?i)(?<!futsal )(?<!beach )(?<!indoor )(?<!rules )(?<!gaelic )(?<!american )(?<!women's )(?:association football clubs|(?:football|soccer) clubs (?:in|established|based))")
RESERVE = re.compile(r"(?:\b(?:reserves?|atl[eè]tic b|b team|second team|amateure|next gen|milan futuro|promesas|b-team)\b|\bjuvenil a$|^(?:real madrid |r\. madrid |rm )?castilla(?: cf)?$|\s(?:II|III|B|C|2|3)$|-(?:[23]|M)(?!\w)|^jong |\s\(?(?:II|B)\)?(?: \(.*\))?$|\bU-?\s?2[0-3]s?$|\bunder-?\s?2[0-3]s?$|\bvilla?real b\b)", re.I)
SECOND_TEAM = re.compile(r"(?i)(?<!what )\b(?:is|are|was|were) (?:also )?the (?:official |current |former |men's )*(?:reserve|second|B)[ -](?:team|side|squad)s? (?:of|for) (?!(?:the )?(?:city|town|village|region))")     # a page's first lines
# now a second team or an academy, but a first-division club of its own for most of its life
BRITISH = {21, 22, 25, 26, 27}                         # England, Scotland, Wales, Northern Ireland, Ireland: one transfer market
NORTH_AMERICA = {16, 30}                                # Canadian clubs play in leagues of the United States
ONCE_A_CLUB = {"Selangor F.C. Under-23": "PKNS", "Minerva Academy FC": "Minerva Punjab", "Perak F.C. II": "PKNP"}
# clubs with a history of their own that a name or a category takes for a second or youth team: some were a farm team for a few years
OWN_CLUB = {
    "AC Grand Rapids", "AS Commune II", "Atlanta SC", "Bulls FC Academy", "Atlético Tordesillas", "CD Basconia", "CD Promesas EDF", "CD Robres", "CD Universidad de Zaragoza", "CDE Trival Valderas Promesas Alcorcón", "CF Pobla de Mafumet", "CP Malpartida",
    "CT United FC", "CU Collado Villalba", "Chicago FC United", "Club Gimnàstic de Manresa", "Club Mariscal Castilla", "Colón C-3 F.C.", "FC Dinamo-93 Minsk", "FC Kovel-Volyn Kovel", "FC Saturn-2 Moscow Region", "FC Vilafranca",
    "Jong Ambon F.C.", "Juvenil Reyes", "Loudoun United FC", "PS PTPN III", "PVF Football Academy", "Pago Youth FC", "Southern Soccer Academy", "Pumas Morelos", "Rio Grande Valley FC Toros", "SC Berliner Amateure", "SD Juvenil de Ponteareas", "Sorkhpooshan Delvar Afzar F.C.",
    "Sporting Villanueva Promesas", "Tokyo United FC", "Twin City Toucans FC", "UD Somozas", "UE Vilassar de Mar", "Virginia Beach Piranhas"}
SELECTIONS = {"London XI", "Riyadh XI", "Tehran XI", "Alliancen", "Bizcaya (football team)", "Helsinki-Alliance", "Stævnet"}      # no clubs, though they entered cups
RESERVE_NAMES = {"FC Kazanka Moscow", "SJK Akatemia", "Barcelona Atlètic", "FC Barcelona Atlètic", "Sevilla Atlético", "Atlético Madrileño", "Atlético Madrid B", "Bilbao Athletic", "Real Madrid Castilla", "Real Sociedad B", "Valencia CF Mestalla", "Atlético Malagueño", "Sporting de Gijón B", "RCD Mallorca B", "Deportivo Fabril", "Celta Fortuna", "Celta de Vigo B", "Betis Deportivo Balompié", "Milan Futuro", "Juventus Next Gen", "Atalanta U23", "Inter Milan U23", "Recreativo Granada", "CA Osasuna B", "Athletic Bilbao B", "Real Valladolid Promesas"}
YOUTH = re.compile(r"\b(?:academy|youth|juniors? academy|u-?1\d|under-?1\d|cadets?|juvenil(?:es)?|primavera|la masia|la f[aá]brica|jugend|nachwuchs|schoolboys?|development squad|under-?\d\ds? and academy|formation|cantera)\b", re.I)
JUNIOR_LEAGUE = re.compile(r"(?i)youth|juniors?\b|júnior|juvenil|juniores|jugend|nachwuchs|primavera|reserve|academ|development|elitelor|under-?\s?\d|\bu-?\d\d|\bsub-?\s?\d|mls next$|central league|premier league 2|piala presiden|women|w[- ]league")
IS_ACADEMY = re.compile(r"(?i)\b(?:youth|reserves?|academy|under-?\s?\d\ds?|u-?\d\ds?) (?:teams?|sides?|squads?|systems?|set-?ups?|sectors?|academy|and development)\b|\b(?:is|was|are|were) (?:the|an?) (?:\w+ )?academy\b|\bacademy of\b|\bwomen's\b")     # a page's first lines
COLLEGE = re.compile(r"\bmen's soccer\b|college soccer|\bncaa\b", re.I)
NAT_YOUTH = re.compile(r"under-?\s?\d\d|\bu-?\d\d\b|youth|olympic|schoolboy|\bjunior|amateur|military|\bB\b|\bB'|\bA'|'B'|\bC team|student|university|\blocal\b|\bXI\b", re.I)
SENIOR = re.compile(r"^(?!History of)(.+?) (?:men's )?national (?:association )?(?:men's )?(?:football|soccer) team$", re.I)
A_TEAM = re.compile(r"(?i)club|team|college|universit|academy|school|\bside\b|squad|selection|sports organi[sz]ation|section")        # what Wikidata must call something for it to be a team
ELSEWHERE = re.compile(r"(?i)\((?:[^()]*\b)?(?:billiards|table tennis|tennis|athletics|volleyball|handball|water ?polo|swimming|rowing|speedway|pes[aä]pallo|wrestling|boxing|cycling|chess|judo|fencing|gymnastics|sailing|shooting|bandy|floorball|baseball|softball|roller|ice hockey|field hockey|hockey|basketball|rugby|cricket|bowling|weightlifting|ballooning|motorsport|motorcycl\w*|esports?|darts|canoe\w*|skating|triathlon|netball|lacrosse|korfball|karate|taekwondo|skiing)\b[^()]*\)")
FOOTBALL_KIN = {2736, 28954, 171401, 210778, 262090, 606060, 1081491, 1711289, 1958078, 2250158, 4493605, 16534667, 18129124, 31930761, 96393290}      # football itself and its small forms: futsal, beach, indoor, five-a-side
CONFEDERATION = {"Bangladesh": "AFC"}                  # FIFA members whose page doesn't name it

FORMER = {"Malaya", "Soviet Union", "Yugoslavia", "Czechoslovakia", "East Germany", "Serbia and Montenegro", "Saarland", "Netherlands Antilles", "South Vietnam", "South Yemen", "North Yemen", "North Vietnam", "Bohemia", "CIS", "Zaire", "United Arab Republic", "West Germany", "Mandatory Palestine", "Unified Team",
          "Russian Empire", "Ireland (1882–1950)", "Curaçao (1921–1958)"}
CODES = {"Serbia and Montenegro": "SCG"}               # missing on the page
# the team that took its place
SUCCESSOR = {"Malaya": "Malaysia", "Soviet Union": "Russia", "CIS": "Russia", "Russian Empire": "Russia", "Yugoslavia": "Serbia", "Serbia and Montenegro": "Serbia", "Czechoslovakia": "Czech Republic", "East Germany": "Germany", "Saarland": "Germany", "Netherlands Antilles": "Curaçao", "Curaçao (1921–1958)": "Curaçao",
             "South Vietnam": "Vietnam", "North Vietnam": "Vietnam", "South Yemen": "Yemen", "North Yemen": "Yemen", "Mandatory Palestine": "Israel", "Ireland (1882–1950)": "Northern Ireland", "Bohemia": "Czech Republic", "Zaire": "DR Congo", "United Arab Republic": "Egypt", "West Germany": "Germany"}
# teams that existed one after the other, which many pages add up in one line ("Serbia, 1994–2008, 102 caps"): first and last year of each
STATES = {"Yugoslavia": (1920, 1992), "Serbia and Montenegro": (1993, 2006), "Serbia": (2006, 9999), "Montenegro": (2007, 9999)}
# parts of another country that have a team of their own
OVERSEAS = {"French Guiana", "Guadeloupe", "Martinique", "Réunion", "Mayotte", "New Caledonia", "Tahiti", "Saint Martin", "Curaçao", "Aruba", "Bonaire", "Sint Maarten", "Greenland", "Faroe Islands", "Hong Kong", "Macau", "Puerto Rico", "United States Virgin Islands", "Guam", "American Samoa",
            "Northern Mariana Islands", "England", "Scotland", "Wales", "Northern Ireland"}
# countries that broke up, and today's countries on their ground
PARTS = {"Soviet Union": ["Russia", "Ukraine", "Belarus", "Georgia", "Armenia", "Azerbaijan", "Moldova", "Kazakhstan", "Uzbekistan", "Kyrgyzstan", "Tajikistan", "Turkmenistan", "Lithuania", "Latvia", "Estonia"], "Yugoslavia": ["Serbia", "Croatia", "Slovenia", "Bosnia and Herzegovina", "North Macedonia", "Montenegro", "Kosovo"],
         "Serbia and Montenegro": ["Serbia", "Montenegro", "Kosovo"], "Czechoslovakia": ["Czech Republic", "Slovakia"], "East Germany": ["Germany"], "Saarland": ["Germany"], "Netherlands Antilles": ["Curaçao", "Aruba", "Bonaire", "Sint Maarten"], "South Vietnam": ["Vietnam"], "North Vietnam": ["Vietnam"],
         "South Yemen": ["Yemen"], "North Yemen": ["Yemen"], "Mandatory Palestine": ["Israel", "Palestine"]}
# places with clubs of their own whose team plays outside FIFA
OUTSIDE_FIFA = {"Greenland": 223, "Jersey": 785, "Guernsey": 25230, "Isle of Man": 9676, "Northern Cyprus": 23681, "Palau": 695, "Vatican City": 237, "Federated States of Micronesia": 702, "Abkhazia": 31354462, "Mayotte": 17063,
                "Monaco": 235, "Nauru": 697, "Marshall Islands": 709}


class Wiki:
    """Wikidata's answers for teams, grounds, places and classes, held in memory."""

    def __init__(self, con, kinds=("team", "venue", "other")):
        self.f, self.d = defaultdict(lambda: defaultdict(list)), defaultdict(lambda: defaultdict(list))
        marks = ",".join("?" * len(kinds))
        for i, p, v in con.execute(f"SELECT f.id, f.prop, f.value FROM facts f JOIN done d ON d.id = f.id WHERE d.kind IN ({marks})", kinds):
            if v not in self.f[i][p]:
                self.f[i][p].append(v)
        for i, p, t, s, e, how, rank in con.execute(f'SELECT f.id, f.prop, f.target, f.start, f."end", f.how, f.rank FROM dated f JOIN done d ON d.id = f.id WHERE d.kind IN ({marks})', kinds):
            if rank != "deprecated" and t:
                self.d[i][p].append((t, s, e, how, rank))

    def one(self, i, prop):
        v = self.f[i].get(prop) if i in self.f else None
        return v[0] if v else None

    def label(self, i):
        return self.one(i, "label") or self.one(i, "label_mul") or self.one(i, "label_other")

    def items(self, i, prop):
        return [int(v[1:]) for v in (self.f[i].get(prop, []) if i in self.f else []) if v[:1] == "Q" and v[1:].isdigit()]

    def num(self, i, prop):
        try:
            return int(float(self.one(i, prop)))
        except (TypeError, ValueError):
            return None

    def year(self, i, prop):
        v = self.one(i, prop)
        return iso_date(v)


def one_market(country):
    """The countries whose clubs can play in the leagues of this one: Cardiff in England, Wellington Phoenix in Australia, a club of Brunei in Malaysia."""
    return next((s for s in (BRITISH, NORTH_AMERICA, {408, 664}, {833, 334, 921}) if country in s), {country})


def iso_date(v):
    """'1899-11-29T00:00:00Z' -> ('1899-11-29', 'day'); 1 January means that only the year is known."""
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)", v or "")
    if not m or m.group(1) == "0000":
        return None, None
    y, mo, d = m.groups()
    if mo in ("00", "01") and d in ("00", "01"):
        return f"{y}-01-01", "year"
    return f"{y}-{mo}-{d}", "day" if d not in ("00", "01") else "month"


def as_year(v):
    m = re.match(r"^(\d{4})", v or "")
    return int(m.group(1)) if m and 1850 <= int(m.group(1)) <= 2030 else None


def team_kind(title, name, box, cats, classes, about="", league="", lead=""):
    """club, reserve, youth, college, national, national youth, representative, other — or None for women's teams, which stay out of this database.
    classes: what Wikidata calls it ("association football club", "futsal team"); about: its one-line description there; league and lead: the league in the page's box and the page's first lines."""
    cat = " | ".join(cats)
    if any(re.search(r"(?i)football|soccer", c) and not WOMEN.search(c) and not OTHER_CODE.search(c) for c in classes):
        classes = [c for c in classes if not WOMEN.search(c) and not OTHER_CODE.search(c)]         # Benfica is also a "basketball club"
    cls = " | ".join([*classes, about])
    t = base_title(title or name or "")
    if ELSEWHERE.search(title or ""):                 # S.L. Benfica (billiards)
        return None
    if t.endswith(" squads"):                         # "2025 AFC U-20 Asian Cup squads", a team according to Wikidata
        return "other"
    if WOMEN.search(title or "") or WOMEN.search(cls) or re.search(r"(?i)women's (?:association )?(?:football|soccer)(?: clubs)? (?:clubs|teams)|\bwomen's national", cat) and not re.search(r"(?i)\bmen's", cat):
        return None
    if WOMEN.search(league or "") and re.search(r"(?i)women's (?!futsal|beach)(?:[\w'-]+ ){1,5}(?:teams|clubs)\b", cat) and not re.search(r"(?i)\bmen\b", f"{league} {cat}"):
        return None                                   # "Women's Professional Soccer teams" (FC Gold Pride)
    club = box != "national" and FOOTBALL_CLUB.search(cat)
    if NOT_ELEVEN.search(f"{title or ''} | {cls}") or not club and (OTHER_CODE.search(f"{title or ''} | {cls}") or box != "national" and re.search(r"(?i)futsal clubs|beach soccer clubs|indoor soccer (?:teams|clubs)|american football teams|rugby|major arena soccer|major indoor soccer|gaelic", cat)):
        return "other"
    if box == "national" or SENIOR.match(t) or re.search(r"(?i)national .*(?:football|soccer) team|national football .* team|\bolympic (?:football|soccer) team$", t) and not re.search(r"(?i)\bfootball clubs?\b", cls):
        rest = re.sub(r"(?i)national (?:association )?(?:football|soccer) team|men's", "", t)
        if NAT_YOUTH.search(rest) or NAT_YOUTH.search(t.split("national")[-1]) or re.search(r"(?i)under-\d\d|youth|olympic|amateur|military|student", cls):
            return "national youth"
        return "national" if SENIOR.match(t) else "representative"
    if re.search(r"(?i)college|university sport", cls) and COLLEGE.search(t + cat) or COLLEGE.search(t) or box == "wikidata" and re.search(r"(?i)universit|college|school", " | ".join(classes)) and not re.search(r"(?i)football club|soccer club|football team", " | ".join(classes)):
        return "college"                              # "Georgetown University" in Wikidata's list means its student team
    if t in ONCE_A_CLUB or t in OWN_CLUB:
        return "club"
    if re.search(r"(?i)\((?:[^()]* )?youth(?: academy| team)?\)$|\byouth (?:sector|team)$|\bU-?\s?(?:1\d|20)\b(?!.*\bsquads$)", title or ""):
        return "youth"                                # "SS Lazio Youth Sector", "Persib Bandung U-19", though they are "football clubs in Rome"
    if re.search(r"(?i)\b(?:reserves?|under-2\ds?|b team|II) (?:and|&) academy\b", t):       # one page for the second team and the boys: whoever is listed there as a senior played for the second team
        return "reserve"
    if YOUTH.search(t) and not re.search(r"(?i)football clubs in", cat) or re.search(r"(?i)\byouth team|football academy|academies", cls + cat) and not re.search(r"(?i)football clubs in|soccer clubs in", cat) and not RESERVE.search(t):
        # Puskás Akadémia plays in the first division and Muhoroni Youth is a men's club, whatever they are called
        own = league and not JUNIOR_LEAGUE.search(league) and not IS_ACADEMY.search(lead[:400]) and not re.search(r"(?i)\(youth\)$|\bU-?\s?\d\d\b|\bunder-?\s?\d\d|\bcantera\b", t)
        return "club" if own else "youth"
    if t in RESERVE_NAMES or RESERVE.search(t) or re.search(r"(?i)reserve team|reserve side", cls) or re.search(r"(?i)reserve teams?\b", cat):
        return "reserve"
    if re.search(r"(?i)representative teams|Santosh Trophy teams", cat) or title in SELECTIONS or not club and (re.search(r"\bXI\b(?!['’])", t) or re.search(r"(?i)representative teams|all-star", t)):
        return "representative"                      # "The Football League XI"; Irvine Meadow XI and New York Hakoah are clubs
    return "club"


_STATE = re.compile(r"(?i)^(?:the\s+)?(?:(?:first|second|third|former|federal|federative|democratic|people's|socialist|islamic|arab|independent|free|grand|crown|sultanate|khedivate|kingdom|principality|state|union|colony|"
                    r"protectorate|dominion|duchy|empire|republic|emirate|commonwealth|governorate|and)\s+)+of\s+(?:the\s+)?(?!ireland\b|congo\b|korea\b|china\b)")
_RULED = re.compile(r"(?i)^(?:british|french|portuguese|italian|spanish|dutch|danish|japanese|ottoman|nazi|allied|soviet|german|qajar|imperial|colonial|reichskommissariat|generalbezirk)(?:[- ]occupied)?\s+(?:protectorate of\s+)?")
# a state that is gone, or its ruler: the town may be in another country today
OLD_STATE = re.compile(r"(?i)\b(?:empire|(?<!united )kingdom|nazi|reich\w*|ssr|sfsr|soviet|socialist|people's|austro|austria-hungary|occup\w+|colony|protectorate|mandat\w+|(?:british|french|portuguese|italian|spanish|ottoman|russian|german|dutch|belgian) [A-Z]\w+|"
                       r"independent state|grand duchy|governorate|weimar|khedivate|raj|republic of (?!ireland|the congo)|polish republic)")


class Countries:
    """Football nations, keyed by the Wikidata number of the country itself."""

    def __init__(self):
        self.row, self.by_name = {}, {}

    def add(self, cid, name, code=None, conf=None, former=False):
        if cid not in self.row:
            self.row[cid] = {"country_id": cid, "name": name, "fifa_code": code, "confederation": conf, "is_former": former, "successor_id": None}
            self.by_name.setdefault(fold(name), cid)
        return cid

    def alias(self, name, cid):
        self.by_name.setdefault(fold(name), cid)

    def named(self, name):
        """One name, as it is or without its form of state: "Croatia", "the Republic of Croatia", "Latvian Soviet Socialist Republic", "RS - Brazil"."""
        name = re.sub(r"(?i)soviet (federative )?socialist republic", lambda m: "SFSR" if m[1] else "SSR", name.strip())
        return next((c for x in (name, re.sub(r"(?i)^the\s+", "", name), _STATE.sub("", name), re.split(r"\s*[–-]\s*|\.\s+", name)[-1]) if (c := self.by_name.get(fold(x)))), None)

    def loosely(self, text):
        """The country behind the ruler of the time: "British Nigeria", "German-occupied Belgium"."""
        return next((c for p in reversed(re.split(r"[,()/;]", text or "")) if p.strip() and (c := self.by_name.get(fold(_RULED.sub("", _STATE.sub("", p.strip())))))), None)

    def find(self, text):
        """The country a phrase names, reading from the end: 'Ashington, Northumberland, England' -> England."""
        if not text:
            return None
        t, gone = re.sub(r"(?i)\(?(?:now|present[- ]day|modern[- ]day|today(?:'s)?|current(?:ly)?)\s+(?:in |part of )?([^(),]+)\)?", r", \1", text), None
        parts = [self.named(p) for p in re.split(r"[,()/;]| in (?=[A-Z])", t) if p.strip()]
        for i in range(len(parts) - 1, -1, -1):
            if parts[i] and not self.row[parts[i]]["is_former"]:
                before = parts[i - 1] if i else None   # "Cayenne, French Guiana, France"
                return before if before and self.row[before]["name"] in OVERSEAS else parts[i]
            gone = gone or parts[i]                    # "Kyiv, Ukrainian SSR, Soviet Union": today's Ukraine
        return gone


COUNTRY_ALIASES = {
    "England": ["ENG"], "Republic of Ireland": ["Ireland", "Irish Free State"], "Northern Ireland": ["N. Ireland"], "United States": ["USA", "U.S.", "United States of America", "US", "Puerto Rico (US)"], "South Korea": ["Korea Republic", "Korea, South", "Korea", "Republic of Korea"], "North Korea": ["Korea DPR", "Korea, North", "Soviet-occupied Korea", "Democratic People's Republic of Korea"],
    "Ivory Coast": ["Côte d'Ivoire", "Cote d'Ivoire"], "DR Congo": ["Democratic Republic of the Congo", "Zaire", "Congo DR", "Democratic Republic of Congo", "Congo-Kinshasa", "Belgian Congo"], "Congo": ["Republic of the Congo", "Congo-Brazzaville", "Congo Republic", "People's Republic of the Congo", "French Congo", "Middle Congo"],
    "Czech Republic": ["Czechia", "Czech Rep.", "Bohemia", "Moravia", "Protectorate of Bohemia and Moravia", "Czech Socialist Republic"], "Slovakia": ["Slovak Republic", "Slovak Socialist Republic"], "Czechoslovakia": ["First Czechoslovak Republic", "Czechoslovak Socialist Republic"],
    "Germany": ["West Germany", "Nazi Germany", "German Empire", "Weimar Republic", "German Reich", "Allied-occupied Germany", "Federal Republic of Germany"], "East Germany": ["GDR", "German Democratic Republic"], "Austria": ["Austria-Hungary", "Austro-Hungary", "Austro-Hungarian Empire", "Austrian Empire"],
    "Poland": ["Second Polish Republic", "Polish People's Republic", "Congress Poland", "Free City of Danzig"], "Romania": ["Kingdom of Romania", "Socialist Republic of Romania", "Romanian People's Republic", "SR Romania"], "Hungary": ["Kingdom of Hungary", "Hungarian People's Republic", "Second Hungarian Republic"], "Bulgaria": ["Kingdom of Bulgaria", "People's Republic of Bulgaria", "PR Bulgaria"],
    "Greece": ["Kingdom of Greece"], "Albania": ["PR Albania", "PSR Albania", "People's Socialist Republic of Albania", "Principality of Albania", "Albanian Kingdom"], "Turkey": ["Türkiye", "Turkiye", "Ottoman Empire"], "Italy": ["Kingdom of Italy", "Italia", "Italian Social Republic"], "Spain": ["Kingdom of Spain", "Francoist Spain", "Spanish State"],
    "Iceland": ["Kingdom of Iceland"], "Finland": ["Grand Duchy of Finland"], "Malta": ["Crown Colony of Malta"], "Netherlands": ["The Netherlands", "Holland", "Kingdom of the Netherlands", "German-occupied Netherlands"], "Norway": ["German-occupied Norway"], "Jersey": ["Bailiwick of Jersey"], "Guernsey": ["Bailiwick of Guernsey", "Alderney", "Sark"],
    # the republics of the Soviet Union and Yugoslavia are today's countries
    "Soviet Union": ["USSR", "Soviet"], "Russia": ["Russian SFSR", "Russian SSR", "Russian Empire", "Russian Republic", "Imperial Russia", "RSFSR"], "Ukraine": ["Ukrainian SSR", "Ukrainian People's Republic"], "Georgia": ["Georgian SSR", "Georgia (country)", "Georgian Soviet Socialist Republic"], "Belarus": ["Belarusian SSR", "Byelorussian SSR", "Belorussian SSR"],
    "Moldova": ["Moldavian SSR", "Moldovan SSR"], "Kazakhstan": ["Kazakh SSR"], "Uzbekistan": ["Uzbek SSR"], "Azerbaijan": ["Azerbaijan SSR", "Azerbaijani SSR"], "Kyrgyzstan": ["Kyrgyz SSR", "Kirghiz SSR", "Kirgiz SSR", "Kyrgyz Republic"], "Tajikistan": ["Tajik SSR"], "Turkmenistan": ["Turkmen SSR"], "Armenia": ["Armenian SSR"],
    "Lithuania": ["Lithuanian SSR"], "Latvia": ["Latvian SSR"], "Estonia": ["Estonian SSR"],
    "Yugoslavia": ["SFR Yugoslavia", "Kingdom of Yugoslavia", "FPR Yugoslavia", "DF Yugoslavia", "SFRY", "Socialist Federal Republic of Yugoslavia", "Kingdom of Serbs, Croats and Slovenes", "Croats and Slovenes", "Kingdom of SCS"], "Serbia and Montenegro": ["FR Yugoslavia", "Federal Republic of Yugoslavia"],
    "Serbia": ["SR Serbia", "PR Serbia", "Kingdom of Serbia", "German-occupied Serbia", "SAP Vojvodina", "AP Vojvodina"], "Croatia": ["SR Croatia", "PR Croatia", "Independent State of Croatia"], "Slovenia": ["SR Slovenia", "PR Slovenia"], "Montenegro": ["SR Montenegro", "PR Montenegro"], "Kosovo": ["SAP Kosovo", "AP Kosovo", "Kosovo under UN administration"],
    "Bosnia and Herzegovina": ["Bosnia-Herzegovina", "Bosnia", "SR Bosnia and Herzegovina", "PR Bosnia and Herzegovina", "Republic of Bosnia and Herzegovina"], "North Macedonia": ["Macedonia", "FYR Macedonia", "Republic of Macedonia", "SR Macedonia", "PR Macedonia"],
    "China": ["China PR", "People's Republic of China"], "Chinese Taipei": ["Taiwan", "Taiwan (Republic of China)"], "Hong Kong": ["British Hong Kong", "Hongkong"], "Macau": ["Macao", "Portuguese Macau"], "Japan": ["Empire of Japan"], "Palestine": ["State of Palestine", "West Bank", "Gaza Strip"],
    "Iran": ["Pahlavi Iran", "Imperial State of Iran", "Persia"], "Syria": ["Syrian Arab Republic"], "United Arab Emirates": ["UAE", "Trucial States"], "India": ["British India", "British Raj"], "Bangladesh": ["East Pakistan"], "Sri Lanka": ["Ceylon"], "Myanmar": ["Burma"], "Timor-Leste": ["East Timor", "Portuguese Timor"],
    "Malaysia": ["Malaya", "British Malaya", "Federation of Malaya", "Malayan Union"], "Indonesia": ["Dutch East Indies", "Japanese occupation of the Dutch East Indies"], "Vietnam": ["French Indochina", "French Cochinchina", "Việt Nam"], "Cambodia": ["State of Cambodia", "Khmer Republic", "Democratic Kampuchea", "People's Republic of Kampuchea"], "Philippines": ["Captaincy General of the Philippines", "Philippine Islands"], "Brunei": ["Brunei Darussalam"],
    "Cape Verde": ["Cabo Verde", "Cape Verde Islands", "Portuguese Cape Verde"], "Eswatini": ["Swaziland"], "Gambia": ["The Gambia"], "Benin": ["Dahomey", "Republic of Dahomey"], "Burkina Faso": ["Upper Volta", "Republic of Upper Volta"], "Mali": ["French Sudan"], "Togo": ["French Togoland"], "Ghana": ["Gold Coast"], "Sudan": ["Anglo-Egyptian Sudan"],
    "Zimbabwe": ["Rhodesia", "Southern Rhodesia"], "Zambia": ["Northern Rhodesia"], "Malawi": ["Nyasaland"], "Tanzania": ["Tanganyika", "Tanganyika Territory"], "Namibia": ["South West Africa"], "South Africa": ["Union of South Africa"], "Algeria": ["French Algeria"], "Tunisia": ["French Tunisia", "French protectorate of Tunisia"],
    "Morocco": ["French Morocco", "Spanish Morocco", "French protectorate in Morocco"], "Guinea-Bissau": ["Portuguese Guinea"], "Guinea": ["French Guinea"], "Senegal": ["French Senegal"], "Cameroon": ["French Cameroon"], "Angola": ["Portuguese Angola"], "Mozambique": ["Portuguese Mozambique"], "Madagascar": ["French Madagascar", "Malagasy Republic"],
    "Equatorial Guinea": ["Spanish Guinea"], "Thailand": ["Siam"], "Turks and Caicos Islands": ["Turks & Caicos"],
    "Curaçao": ["Curacao"], "São Tomé and Príncipe": ["Sao Tome and Principe"], "Saint Kitts and Nevis": ["St. Kitts & Nevis", "St Kitts and Nevis", "Nevis"], "Saint Lucia": ["St. Lucia"], "Saint Vincent and the Grenadines": ["St. Vincent & Grenadines"], "Trinidad and Tobago": ["Trinidad"], "United States Virgin Islands": ["U.S. Virgin Islands", "US Virgin Islands"],
    "Suriname": ["Dutch Guiana", "Surinam"], "Guyana": ["British Guiana"], "Belize": ["British Honduras"], "Brazil": ["Brasil"], "New Zealand": ["NZ"], "Tahiti": ["French Polynesia"], "Vanuatu": ["New Hebrides"], "Federated States of Micronesia": ["Micronesia"],
}


def build_countries(nationals, titles, wd):
    """One row per football nation, taken from the senior men's national teams."""
    c, team_country = Countries(), {}
    seniors = []
    for n in nationals:
        t = base_title(n["title"])
        m = SENIOR.match(t)
        if not m or WOMEN.search(n["title"]) or NAT_YOUTH.search(m.group(1)) or OTHER_CODE.search(n["title"]):
            continue
        tid = titles.id_of(n["title"])
        ids = wd.items(tid, "P1532") or wd.items(tid, "P17")
        years = re.search(r" \(\d{4}[–-]\d{4}\)$", n["title"])           # "Ireland national football team (1882–1950)"
        seniors.append((n, tid, m.group(1).strip() + (years.group(0) if years else ""), ids))
    # full FIFA members first, so that they claim the country before unofficial teams of the same place
    for n, tid, name, ids in sorted(seniors, key=lambda s: (not (s[0]["fifa_code"] and s[0]["confederation"]), len(s[2]))):
        name = {"China PR": "China", "Czechia": "Czech Republic", "Türkiye": "Turkey"}.get(name, name)
        n["confederation"] = n["confederation"] or CONFEDERATION.get(name)
        n["fifa_code"] = n["fifa_code"] or CODES.get(name)
        if not n["confederation"] and name not in FORMER or not ids:           # a confederation counts Sint Maarten and Bonaire in, though FIFA doesn't
            continue
        cid = ids[0]
        if cid in c.row or fold(name) in c.by_name:   # a second team for one country (Serbia and Montenegro …) needs its own number
            alt = [i for i in ids[1:] if i not in c.row]
            cid = alt[0] if alt and fold(name) not in c.by_name else None
            if cid is None:
                cid = c.by_name.get(fold(name)) or tid
                if cid not in c.row:
                    c.add(cid, name, n["fifa_code"] if n["fifa_code"] not in {r["fifa_code"] for r in c.row.values()} else None, n["confederation"], name in FORMER)
                team_country[tid] = cid
                continue
        used = {r["fifa_code"] for r in c.row.values()}
        c.add(cid, name, n["fifa_code"] if n["fifa_code"] not in used else None, n["confederation"], name in FORMER)
        team_country[tid] = cid
    for name, cid in OUTSIDE_FIFA.items():
        if cid not in c.row and fold(name) not in c.by_name:
            c.add(cid, name)
    for name, later in SUCCESSOR.items():
        if fold(name) in c.by_name and fold(later) in c.by_name and c.row[c.by_name[fold(name)]]["is_former"]:
            c.row[c.by_name[fold(name)]]["successor_id"] = c.by_name[fold(later)]
    for name in ("Russian Empire", "Malaya"):          # as places they mean today's Russia and Malaysia; only the teams were others
        c.by_name.pop(fold(name), None)
    for name, others in COUNTRY_ALIASES.items():
        cid = c.by_name.get(fold(name))
        if cid:
            for o in others:
                c.alias(o, cid)
    return c, team_country


_CAT_COUNTRY = re.compile(r"^(?:Defunct |Former |Professional |Amateur |Multi-sport |Military |Diaspora |Men's )?(?:association )?(?:football|soccer|sports?) (?:clubs|teams|venues|stadiums) in (?:the )?(.+)$|^\d{4}s? (?:dis)?establishments in (?:the )?(.+)$|^(?:Football|Soccer|Sport|Sports venues|Stadiums|Multi-purpose stadiums|Indoor arenas|Association football) in (?:the )?(.+)$|^.+ diaspora in (?:the )?(.+)$|^(?:.*, |Liga Nacional de F[uú]tbol de )?(Puerto Rico)(?: Soccer League.*| teams)?$", re.I)


# places that name their country in a category
_PLACES = {**dict.fromkeys(("british columbia", "ontario", "quebec", "alberta", "manitoba", "nova scotia", "saskatchewan", "new brunswick"), "canada"), "north nicosia": "northern cyprus", "galicia spain": "spain"}
_EMPIRES = {"austria hungary", "ottoman empire", "russian empire"}


def country_from_cats(cats, countries, sure=False, since=0):
    """Today's country before one that is gone, "Football clubs in Greece" before "1891 establishments in the Ottoman Empire". sure: only what the first kind says about today.
    since: only what "1979 establishments in Spain" says, from that year on."""
    here, plays, founded = Counter(), Counter(), Counter()
    for c in cats:
        if m := _CAT_COUNTRY.match(c):
            place = "puerto rico" if "Puerto Rico" in c else fold(next(g for g in m.groups() if g))      # "Sports venues in San Juan, Puerto Rico"
            cid = countries.by_name.get(_PLACES.get(place, place))
            if cid and not (since and (not re.match(r"\d{4} est", c) or int(c[:4]) < since)):
                (founded if "establishments in" in c or place in _EMPIRES else plays if c.startswith("Men's") else here)[cid] += 1       # Jersey Bulls are among the "men's football clubs in England"
    today = lambda votes: Counter({c: n for c, n in votes.items() if not countries.row[c]["is_former"]})
    return next((v.most_common(1)[0][0] for v in ([today(here), today(plays)] if sure else [today(here), today(plays), today(founded), here, founded]) if v), None)


UK = 145
_UK_WORDS = [("Northern Ireland", r"northern ireland|northern irish"), ("Scotland", r"scotland|scottish"), ("Wales", r"\bwales\b|\bwelsh\b"), ("England", r"\bengland\b|\benglish\b")]


def uk_nation(text, countries):
    """Wikidata only knows 'United Kingdom'; football has four nations there."""
    best = None
    for name, rx in _UK_WORDS:
        if m := re.search(rx, text or "", re.I):
            if best is None or m.start() < best[0]:
                best = (m.start(), name)
    return countries.by_name.get(fold(best[1])) if best else None


def country_of(cats, lead, qid, countries, wd):
    cid = country_from_cats(cats, countries, sure=True)
    if cid:
        return cid
    says = wd.items(qid, "P17") if qid else []
    if len(says) > 1 and (cid := country_from_cats(cats, countries)) in says:   # Wikidata names two (Crimea): the one the page was founded in
        return cid
    if (cid := country_from_cats(cats, countries, since=1946)) and cid not in says and UK not in says and not countries.row[cid]["is_former"] and not {"Cyprus", "Denmark"} & {countries.row[cid]["name"]}:
        return cid                                     # Wikidata has Arosa SC of Galicia in Peru
    for c in says:
        if c == UK:
            return uk_nation((lead or "") + " " + (wd.one(qid, "description") or ""), countries)
        if c in countries.row and not countries.row[c]["is_former"]:
            return c
    cid = country_from_cats(cats, countries) or next((c for c in says if c in countries.row), None)
    if cid:
        return cid
    if lead and re.search(r"(?i)\b(?:english|scottish|welsh|northern irish)\b.{0,60}(?:football|club)", lead[:300]) and (cid := uk_nation(lead, countries)):
        return cid
    for league, *_ in (wd.d[qid].get("P118", []) if qid in wd.d else []):       # Monaco has no football nation of its own, but its club plays in the French league
        for c in wd.items(league, "P17"):
            if c in countries.row:
                return c
    return None


# ==================================================================== a ground written on a club's page without a page of its own
_VENUE = re.compile(r"(?i)stad|estadi|est[aá]dio|arena|park|parc|parque|grounds?\b|field|\bcamp|sport|complex|pitch|\boval\b|\blane\b|\broad\b|\bstreet\b|gelora|terrain|v[eé]lodrome|kentt|plass|idrott|\bgym|school|universit|college|cent(?:re|er)\b|cancha|\bvall|plads|bana|igrali|igri[sš]|boisko|p[aá]lya")
_NO_GROUND = re.compile(r"(?i)^(?:(?:various|several|multiple|none|no home|unknown|tb[ad]|to be|n/?a|not|currently|same|see|home|away|shared?|different|the club)\b|\d+$|\W*$)|\bstadiums\b|\bvenues\b|\bfederation\b|\bteams?\b|\bclubs?$|\bleague$")


def written_ground(text, links, countries=frozenset(), places=None, sure=False):
    """("Stadio Aldo Olivieri", "Verona") from "Stadio Aldo Olivieri, Verona", where only the town is a link. links: [title, shown text]; countries: their names, folded;
    places: names known to be towns, districts or countries; sure: the club gives a capacity, so a lone name is a ground. None when the text doesn't name one ground."""
    text = re.sub(r"\s*\([^()]*\)", "", text or "").strip()
    links = [(base_title(a), b or a) for a, b in links or [] if (b or a) in text]
    first, *rest = [x.strip(" .-–") for x in re.split(r"[,;\n]|\s[-–]\s", text) if x.strip(" .-–")] or [""]
    venue = None
    if links:
        a, b = links[0]
        if _VENUE.search(a):
            venue = a
        elif places and fold(first) == fold(b) and "," not in a and not {fold(a), fold(b)} & places and (len(rest) > 1 or rest and fold(rest[0]) not in countries or not rest and sure):
            venue = a                                  # [[Futbola centrs Rūpnīca]], [[Sarkandaugava]], [[Riga]]
        if venue and not {w for w in fold(a).split() if len(w) > 2} & {w for w in fold(b).split() if len(w) > 2} and _NO_GROUND.search(b):
            venue = None                               # [[Primera Divisió|Andorra Football Federation stadiums]]
    towns = [b for a, b in links if a != venue]
    name = venue or first
    if not venue:
        for b in sorted(towns, key=len, reverse=True):         # the line break between ground and town was lost: "Ashton Brosnaham Stadium Pensacola"
            b = b.split(",")[0].strip()
            if b and name.endswith(" " + b) and len(name) > len(b) + 4 and not re.search(r"(?i)\b(?:of|de|do|da|del|di|in|von)$", name[:-len(b)].strip()):
                name = name[:-len(b)].strip()
                break
    name = re.sub(r"\s+", " ", name).strip(" '\"|*")
    town = next((x for b in towns if fold(b) != fold(name) and not _VENUE.search(b) and fold(x := b.split(",")[0].strip()) not in countries), None) \
        or (rest[0] if rest and 2 < len(rest[0]) <= 40 and not any(c.isdigit() for c in rest[0]) and fold(rest[0]) not in countries else None)
    if not 4 <= len(name) <= 70 or _NO_GROUND.search(name) or fold(name) in countries or not venue and fold(name) in {fold(x) for b in towns if not _VENUE.search(b) for x in (b, b.split(",")[0])} or "[" in name or "{" in name or "|" in name or not re.search(r"[^\W\d_]{3}", name):
        return None
    return name, town
