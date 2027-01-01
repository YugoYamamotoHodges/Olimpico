"""Comparing names. fold() removes case, accents and punctuation; norm() is exactly the rule the game uses on answers."""
import difflib
import re
import unicodedata

SPECIAL = {"ø": "o", "ł": "l", "ß": "ss", "æ": "ae", "œ": "oe", "đ": "d", "ð": "d", "þ": "th", "ı": "i", "ħ": "h", "ə": "a", "ŋ": "n", "ɑ": "a"}
STRIP = {"fc", "afc", "cf", "sc", "the", "vs", "v", "versus"}


def fold(s):
    s = "".join(SPECIAL.get(c, c) for c in str(s or "").lower())
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    s = re.sub(r"['’‘`´ʻʼ.]", "", s.replace("&", " and "))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def norm(s):
    parts = fold(s).split()
    return " ".join([w for w in parts if w not in STRIP] or parts)


def spelt_alike(a, b):
    """Two folded names that may be one person's: "yuriy krasnozhan" and "yuri krasnozhan", "pepe bordalas" and "jose bordalas"."""
    a, b = a.split(), b.split()
    if not a or not b:
        return False
    like = lambda x, y: difflib.SequenceMatcher(None, x, y).ratio()
    first, last = like(a[0], b[0]), like(a[-1], b[-1])
    return last >= 0.9 or last >= 0.75 and (a[0][0] == b[0][0] or first >= 0.5) or last >= 0.7 and first >= 0.6


_SHORT = {}                                            # first name -> the numbers of the groups it stands in
for _i, _line in enumerate("""nikos nikolaos nick nikolas nicholas nicky|dimitris dimitrios|kostas konstantinos costas|giorgos georgios george yiorgos|thodoris theodoros|vangelis evangelos|sotiris sotirios|giannis ioannis yiannis john
    stathis efstathios|manolis emmanouil|panos panagiotis|spyros spyridon|tasos anastasios|thanasis athanasios|stelios stylianos|babis charalampos charalambos|vasilis vasileios|lefteris eleftherios|michalis michail
    pat patrick paddy|manny imanuel emanuel emmanuel|mitch mitchell|andy andrew|jim james jimmy jamie|joe joseph joey guzi|mike michael mick micky|dan daniel danny|tom thomas tommy|bill william billy will willie willy|bob robert bobby rob robbie bert
    alex alexander alejandro alexandre aleksandr sandy alec|tony antonio anthony|md mohd mohammed mohamed muhammad mohammad mohamad muhammed muhamad|sam samuel sammy|steve steven stephen|dave david davie|chris christopher|nacho ignacio|pepe jose
    paco francisco|xavi xavier javier|manu manuel|matt matthew matthias|jack john johnny jackie jock|harry henry harold|bert albert herbert bertram hubert bertie|fred frederick alfred freddie freddy|alf alfred alfie|ted edward edwin eddie ed ned teddy
    charlie charles charley|dick richard dickie rick ricky|frank francis frankie|syd sidney sydney sid|wilf wilfred|wally walter walt|len leonard lennie|les leslie|ron ronald ronnie|ken kenneth kenny|stan stanley|reg reginald|phil philip phillip|pete peter
    ray raymond|gerry gerald gerard jerry|vic victor|don donald donny|doug douglas dougie|terry terence|archie archibald|hughie hugh|laurie lawrence lawrie larry|greg gregory gregor|jeff geoff geoffrey jeffrey|stu stuart stewart|tim timothy|ben benjamin benny
    jon jonathan|nat nathaniel nathan|percy percival|ernie ernest|gus augustus august|cliff clifford|norman norrie|eric erik|derek deryk|nobby norbert|bernie bernard|arthur artie|maurice morris|geordie george|josh joshua|gabe gabriel|ollie oliver|max maximilian""".replace("\n", "|").split("|")):
    for _w in _line.split():
        _SHORT.setdefault(_w, set()).add(_i)
_KOREAN = set("kim lee yi park pak choi choe jung jeong chung kang cho jo yoon yun jang chang lim im han oh seo shin sin kwon hwang ahn an song ryu yoo yu hong ko go moon mun son yang bae baek paik heo hur nam sim shim noh roh ha gwak kwak sung seong cha joo ju woo koo gu min jin ji ok bang byun byeon eom um pyo do ki ma seol hyun".split())


def korean_name(shown):
    """Lee Ki-hyung: the surname comes first. Only for people from Korea, when no page with a sort key says how the name divides."""
    words = shown.split()
    return (" ".join(words[1:]), words[0]) if len(words) >= 2 and words[0].lower() in _KOREAN and words[-1].lower() not in _KOREAN else None


def same_man(a, b):
    """Two folded names of people born on one day who were at one club: one man whose name is spelt in two ways, or twins? Twins share the surname, never the first name."""
    x, y = a.split(), b.split()
    if not x or not y:
        return False
    if set(x) <= set(y) or set(y) <= set(x):           # "Mario Mendoza", "Mario Rubén Mendoza"
        return True
    rest = lambda z: [w for w in z if _SHORT.get(w, 0) != _SHORT["mohamed"]]
    if rest(x) == rest(y) and max(map(len, rest(x)), default=0) > 3:                 # "Mohd Faizal Muhammad", "Faizal Muhamad"
        return True
    if x[-1] == y[-1] and min(len(x[0]), len(y[0])) == 1 and x[0][0] == y[0][0]:     # "P. J. Roberts", "Paul Roberts"
        return True
    ratio = lambda u, v: difflib.SequenceMatcher(None, u, v).ratio()
    once = lambda w: re.sub(r"(.)\1+", r"\1", w)
    bones = lambda w: re.sub(r"[aeiouyw]", "", once(w))                              # "Shoeil" and "Shuail": enough for a surname, but not for a first name (Marco and Mirco, Hassan and Hussein)
    soft = lambda w: once(w.translate(str.maketrans("eoyw", "iuiu")))                # "Tareq" and "Tariq", "Massoudi" and "Masoodi"
    like = lambda u, v: soft(u) == soft(v) or min(len(u), len(v)) >= 3 and (u.startswith(v) or v.startswith(u)) or ratio(u, v) > 0.85
    korean = lambda w: (w[0], "".join(w[1:])) if w[0] in _KOREAN and w[-1] not in _KOREAN else (w[-1], "".join(w[:-1])) if w[-1] in _KOREAN else None
    if len(x) > 1 and len(y) > 1 and (k := korean(x)) and (m := korean(y)):
        return (ratio(k[1], m[1]) > 0.9 or bones(k[1]) == bones(m[1]) and ratio(k[1], m[1]) >= 0.8) and ratio(k[0], m[0]) >= 0.5
    if (like(x[0], y[0]) or _SHORT.get(x[0], set()) & _SHORT.get(y[0], set())) and (like(x[-1], y[-1]) or len(bones(x[-1])) > 1 and bones(x[-1]) == bones(y[-1]) or ratio(x[-1], y[-1]) >= 0.75):
        return True
    return any(ratio("".join(z), "".join(y)) >= 0.85 and z[0] != x[0] for z in (x[1:] + x[:1], x[-1:] + x[:-1]))             # "Shin Kwang-hoon", "Kwang-hoon Shin"


def near_dates(a, b, clubs):
    """Two birth days given for men of one full name with this many clubs in common: one man, and a slip in one of the sources? Of one of the two only the year may be known, or nothing."""
    if not a or not b:
        return clubs > 1
    years = abs(int(a[:4]) - int(b[:4]))
    return years == 0 or years == 1 and (clubs > 1 or a[4:] == b[4:])


ONE_NAME = {"Brazil", "Portugal", "Spain", "Angola", "Mozambique", "Cape Verde", "Guinea-Bissau", "São Tomé and Príncipe", "Indonesia"}             # where many players go by one name (Cerezo); elsewhere one word is a surname without its first name


_NOBODY = re.compile(r"(?i)\d|[&/;=|]|\b(?:and|vacant|committee|unknown|board|directors?|various|none|others?|caretakers?|interim|selection|seasons?|managers?|coach|coaches|coaching|staff|own goals?|trialists?|total|see|list|not|no|with|by|tba|tbd|determined|announced|players?|positions?|first team|football club)\b")


def person_name(text):
    """The name in a cell of a list, without daggers and brackets: "Alexander Nisbet•", "Marvin Benítez \"La Perica\"". None when the cell names nobody ("Vacant", "Club committee", "Smith & Jones")."""
    x = re.sub(r"^[a-z]{2,3}:", "", re.sub(r"\s*[(\[].*$", "", (text or "").strip()))
    x = re.sub(r"[•+*†‡§#^~°¤¹²³⁴⁵⁶]|[\"“„«'‘][^\"“”»'’]+[\"”»'’](?=\s|$)", " ", x)
    x = "".join("" if (kind := unicodedata.category(c)) in ("Cc", "Cf", "Co") else " " if kind in ("So", "Sm") and c not in "=|" else c for c in x)
    x = re.sub(r"\s+", " ", x).strip(" ,.;:-–—")
    if "," in x:                                        # "Bartels, Rainer", but "Alex Williams, MBE"
        last, first = (w.strip() for w in x.split(",", 1))
        x = last if re.fullmatch(r"(?:[A-Z]{1,2}BE|[JSjs]n?r|I{1,3}|CM|BEM|Kt|QPM|MP)\.?(?:[ ,].*)?", first) or "," in first else f"{first} {last}"
    if sum(map(str.isalpha, x)) < 2:
        return None
    return None if len(x) < 3 or len(x.split()) > 6 or _NOBODY.search(x) else x
