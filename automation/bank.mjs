/* The prompt bank: prompts Yugo picked (Dec 2026) that the template catalog can't make.

   Each entry is a recipe, never an answer list: this repo is public. bankbuild.mjs turns a recipe into a draft in Supabase:
   Claude drafts the answers (reading the reference Wikipedia pages when there are any), every answer must exist on Wikipedia
   as the right kind of thing, a second source confirms it (the reference page, a fixed rule, or the answer's own article)
   or Claude checks it again and has to be certain, and the Olímpico gets the usual strict check. Yugo then reviews each
   draft in the Studio; he says yes to prompts in chat, so a built prompt with a certain Olímpico joins the bank without a
   Studio step (he can still edit or remove it there), and the autopilot puts 4 or 5 of them on each new day.

   Fields
     id       stable database id ("bank-…")          q, hint  what players see
     theme    for variety: at most one prompt of a theme per day
     type     what an answer is: player, club, nation, stadium, city, person, school, game, work, any (on Wikipedia), plain (words)
     max      how many answers Claude may list        min   fewest answers for a usable prompt (default 8)
     ask      extra guidance for Claude on what counts
     ref      English Wikipedia pages to read and check against (optional)
     rule     a fixed second-source test on the answer's name (optional)
     says     a fact the answer's own Wikipedia article must state, by FAMILY_RX key in wiki.mjs (optional)
     replaces catalog ideas that ask the same thing, so the two never both run
     on       for an event prompt: the date it runs ("2026-12-25"), and only then; it takes a slot even on a full day
     facts    build the list from Wikipedia's own records instead of Claude's memory (see facts.mjs)
     byName   the answer's name itself is what makes it right, so its article can't prove it
     strict   true to accept only answers the check is certain of
     review   true to hold it for Yugo's review in the Studio (by default a prompt he said yes to in chat goes straight in,
              once it has a certain Olímpico) */

const hasDigit = name => /\d/.test(name);
const saintWord = name => /\b(Saint|St\.?|San)\b|^(Saint|St)[- ]/.test(name);
const oneWord = name => !/\s/.test(name.trim());
const COLOURS = /\b(White|Black|Brown|Green|Gray|Grey|Blue|Gold|Golding|Pink|Scarlett|Silver|Redd?|Amber|Rose|Violet|Ivory)$/;
const surnameColour = name => COLOURS.test(name.trim()) && !/-\w+$/.test(name.trim());   /* not Gibbs-White */

/* the names a competition goes by in an Honours section */
const UCL = ["UEFA Champions League", "European Cup", "European Cup and UEFA Champions League", "UEFA Champions League/European Cup"], PL = ["Premier League", "FA Premier League"];

export const BANK = [
  /* ---------- clubs ---------- */
  { id: "bank-club-animal-badge", q: "Name a club with an animal on its badge", theme: "badges", type: "club", max: 200,
    ask: "Men's clubs anywhere in the world whose current badge or crest shows a real animal (birds and fish count; mythical creatures like dragons or griffins don't). Professional or historically notable clubs only." },
  { id: "bank-club-animal-nickname", q: "Name a club nicknamed after an animal", theme: "badges", type: "club", max: 160,
    ask: "Men's clubs whose common nickname is an animal (The Wolves, The Foxes, The Magpies, The Canaries, Les Lionceaux…). Give the club, with the nickname among the other names players might type." },
  { id: "bank-club-red-white-stripes", q: "Name a club that plays in red-and-white stripes", theme: "kits", type: "club", max: 90,
    ask: "Men's clubs whose traditional home shirt is red-and-white vertical stripes (not hoops, halves or sashes)." },
  { id: "bank-club-all-white", q: "Name a club that plays in an all-white home kit", hint: "White shirts and white shorts at home.", theme: "kits", type: "club", max: 60,
    ask: "Men's clubs whose traditional home kit is white shirt and white shorts." },
  { id: "bank-club-number", q: "Name a club with a number in its name", hint: "Like Schalke 04.", theme: "club names", type: "club", max: 80, rule: hasDigit,
    ask: "Men's clubs whose usual name includes a number written in digits (often a founding year). Use the club's English Wikipedia title." },
  { id: "bank-club-saint", q: "Name a club with \"Saint\", \"San\" or \"St\" in its name", theme: "club names", type: "club", max: 80, rule: saintWord,
    ask: "Men's clubs whose usual name contains the word Saint, San or St (St. Pauli, San Lorenzo, Saint-Étienne, St Mirren…). Not Santa, Santos or Sankt." },
  { id: "bank-club-med-island", q: "Name a club from a Mediterranean island", hint: "Mallorca, Sicily, Sardinia, Corsica, Cyprus, Malta, Crete…", theme: "geography", type: "club", max: 60,
    ask: "Men's clubs based on an island in the Mediterranean Sea that have played in their country's top division." },
  { id: "bank-club-statue", q: "Name a club that has a statue of a player or manager outside its stadium", theme: "clubs & history", type: "club", max: 60,
    ask: "Men's clubs with a statue of one of their own players or managers at or outside their home stadium today." },
  { id: "bank-club-relegated-pl", q: "Name a club that has been relegated from the Premier League", theme: "clubs & history", type: "club", max: 60,
    ref: ["List of Premier League clubs"], ask: "Every club relegated from the Premier League since 1992–93, all seasons up to the latest finished one." },
  { id: "bank-club-libertadores", q: "Name a club that has won the Copa Libertadores", theme: "south america", type: "club", max: 40,
    ref: ["List of Copa Libertadores finals"], ask: "Every club that has won the Copa Libertadores, including the latest final on the page." },
  { id: "bank-club-saudi", q: "Name a club in the Saudi Pro League this season", hint: "The 2026–27 season.", theme: "leagues", type: "club", max: 25, min: 12,
    ref: ["2026–27 Saudi Pro League"], ask: "The clubs taking part in the 2026–27 Saudi Pro League, as the reference page lists them." },
  { id: "bank-club-serie-a-brazil", q: "Name a club that has played in Brazil's Série A", theme: "south america", type: "club", max: 160,
    ref: ["Campeonato Brasileiro Série A"], ask: "Clubs that have played at least one season in the Campeonato Brasileiro Série A (since 1971)." },

  /* ---------- stadiums and places ---------- */
  { id: "bank-stadium-london", q: "Name a football stadium in London, past or present", theme: "stadiums", facts: { any: ["Football venues in London", "Defunct football venues in London"] }, type: "stadium", max: 50,
    ask: "Grounds in Greater London used by professional men's clubs or the national team, now or in the past (Wembley, Highbury, The Den…)." },
  { id: "bank-stadium-wc-final", q: "Name a stadium that has hosted a men's World Cup final", theme: "stadiums", type: "stadium", max: 25, min: 6,
    ref: ["List of FIFA World Cup finals"], ask: "Every stadium that hosted a men's World Cup final, 1930 to the latest." },
  { id: "bank-city-ucl-final", q: "Name a city that has hosted a Champions League final since 2000", theme: "geography", type: "city", max: 30, min: 8,
    ref: ["List of European Cup and UEFA Champions League finals"], ask: "Every city that hosted the Champions League final from 2000 to the latest one." },
  { id: "bank-city-wc-north-america", q: "Name a US or Canadian city that has hosted a men's World Cup match", hint: "The 1994 and 2026 World Cups.", theme: "geography", type: "city", max: 30, min: 8,
    ref: ["1994 FIFA World Cup", "2026 FIFA World Cup"], ask: "Cities in the US or Canada where men's World Cup matches were played in 1994 or 2026. Use the city the stadium is in, and add the metro area name players would type (Pontiac → Detroit, East Rutherford → New York, Foxborough → Boston, Santa Clara → San Francisco, Arlington → Dallas, Inglewood → Los Angeles)." },

  /* ---------- players ---------- */
  { id: "bank-player-one-name", q: "Name a footballer known by a single name", hint: "Since 1990.", theme: "names", type: "player", max: 300, rule: oneWord,
    ask: "Men's footballers who played professionally from 1990 on and are known by one name (Ronaldinho, Kaká, Pedri). Use their English Wikipedia title; a title with a bracket like \"Marcelo (footballer, born 1988)\" counts as one name." },
  { id: "bank-player-surname-word", q: "Name a footballer whose surname is also an everyday English word", hint: "Since 1990, like Gareth Bale.", theme: "names", byName: true, type: "player", max: 300,
    ask: "Men's footballers active from 1990 on, with an English Wikipedia article, whose surname is an ordinary English word in its own right (Bale, Walker, Stones, Rice, Burn). Not names that only sound like words." },
  { id: "bank-player-surname-colour", q: "Name a footballer whose surname is a colour", hint: "Since 1990.", theme: "names", facts: { any: ["Premier League players", "Major League Soccer players", "Scottish Premier League players", "Scottish Professional Football League players"], name: surnameColour, plus: true }, type: "player", max: 80, rule: surnameColour,
    ask: "Men's footballers active from 1990 on whose surname is a colour word (White, Brown, Black, Green, Gray/Grey…)." },
  { id: "bank-player-wc-final-scorer", q: "Name a player who scored in a men's World Cup final", hint: "From 1990 on. Shoot-out penalties don't count.", theme: "world cup", type: "player", max: 30, min: 8,
    ref: ["List of FIFA World Cup finals"], ask: "Every player who scored in a men's World Cup final from 1990 to the latest, in normal or extra time (not shoot-outs, not own goals)." },
  { id: "bank-player-ucl-final-scorer", q: "Name a player who has scored in a Champions League final", hint: "Since 1993. Shoot-out penalties don't count.", theme: "champions league", type: "player", max: 120,
    ref: ["List of European Cup and UEFA Champions League finals"], ask: "Every player who scored in a Champions League final from 1993 to the latest, in normal or extra time (not shoot-outs, not own goals). Use each final's own page if you know it." },
  { id: "bank-player-ucl-two-clubs", q: "Name a player who has won the Champions League with two different clubs", hint: "Since 1993.", theme: "champions league", facts: { all: ["UEFA Champions League–winning players"], honours: [{ comp: UCL, from: 1992, clubs: 2 }] }, type: "player", max: 80,
    ref: ["European Cup and UEFA Champions League records and statistics"], ask: "Players who won the Champions League (1993 on) with at least two different clubs, counting only titles won in the Champions League era." },
  { id: "bank-player-wc-and-ucl", q: "Name a player who has won both the World Cup and the Champions League", hint: "Since 1990.", theme: "world cup", facts: { all: ["UEFA Champions League–winning players", "FIFA World Cup–winning players"], honours: [{ comp: "FIFA World Cup", from: 1990 }, { comp: UCL, from: 1992 }] }, type: "player", max: 150,
    ask: "Men's players who won the World Cup (1990 on) and also the Champions League (1993 on), as part of the winning squad." },
  { id: "bank-player-pl-two-clubs", q: "Name a player who has won the Premier League with two different clubs", theme: "premier league", facts: { all: ["Premier League players"], honours: [{ comp: PL, from: 1992, clubs: 2 }] }, type: "player", max: 40, min: 6,
    ask: "Players who won the Premier League title with two or more different clubs (counting players who qualified for a winner's medal)." },
  { id: "bank-player-pl-five-goals", q: "Name a player who has scored five goals in one Premier League game", theme: "records", type: "player", max: 10, min: 4,
    ref: ["List of Premier League hat-tricks"], ask: "Every player who scored five goals in a single Premier League match." },
  { id: "bank-player-pl-100-goals", q: "Name a player who has scored 100 Premier League goals", theme: "records", type: "player", max: 60,
    ref: ["Premier League 100 Club"], ask: "Every player with 100 or more Premier League goals, as the page lists them now." },
  { id: "bank-player-gk-scored", q: "Name a goalkeeper who has scored a goal in a professional match", theme: "records", facts: { all: ["Men's association football goalkeepers"], page: ["List of goalscoring goalkeepers", "List of goalkeepers who have scored in the Premier League"] }, type: "player", max: 150,
    ref: ["List of goalscoring goalkeepers"], ask: "Goalkeepers who scored at least one goal in a professional match (penalties, free kicks and open play all count)." },
  { id: "bank-player-father-intl", q: "Name a player whose father also played international football", hint: "Since 1990.", theme: "families", type: "player", max: 150, says: "father", on: "2027-06-20",
    replaces: ["fun:father"], ask: "Men's footballers active from 1990 on whose father played for a senior men's national team." },
  { id: "bank-player-messi-ronaldo", q: "Name a player who has been a club teammate of both Messi and Cristiano Ronaldo", theme: "messi & ronaldo", type: "player", max: 40, min: 5,
    ask: "Players who were in the same club squad as Lionel Messi at one club and as Cristiano Ronaldo at a club, at any point in their careers." },
  { id: "bank-player-fifa-cover", q: "Name a player who has been on the cover of a FIFA or EA FC game", hint: "Any edition, any region.", theme: "games", type: "player", max: 90,
    ref: ["FIFA (video game series)", "EA Sports FC"], ask: "Footballers who appeared on the cover of any FIFA or EA Sports FC game (any edition or regional cover, World Cup editions too)." },
  { id: "bank-player-olimpico", q: "Name a player who has scored an Olímpico", hint: "A goal straight from a corner kick.", theme: "records", type: "player", max: 60, min: 6,
    ref: ["Olympic goal"], ask: "Men's players who scored directly from a corner kick in a professional or international match." },
  { id: "bank-player-usmnt-pl", q: "Name a USMNT player who has played in the Premier League", theme: "usa", facts: { all: ["United States men's international soccer players", "Premier League players"] }, type: "player", max: 60,
    ask: "Men who played for the US men's national team and also made at least one Premier League appearance." },
  { id: "bank-player-college", q: "Name a pro player who played US college soccer", theme: "usa", facts: { any: ["Major League Soccer players", "Premier League players", "English Football League players", "USL Championship players"], college: true }, type: "player", max: 300,
    ask: "Men who played NCAA college soccer in the US and then played professionally (MLS, Europe or elsewhere). The best known first." },

  /* ---------- awards and managers ---------- */
  { id: "bank-award-golden-boy", q: "Name a winner of the Golden Boy award", theme: "awards", type: "player", max: 30, min: 10,
    ref: ["Golden Boy (award)"], replaces: ["award:Q1588911"], ask: "Every winner of Tuttosport's Golden Boy award, to the latest." },
  { id: "bank-award-african-foty", q: "Name a winner of African Footballer of the Year", hint: "CAF's award.", theme: "awards", type: "player", max: 40, min: 10,
    ref: ["African Footballer of the Year"], replaces: ["award:Q387787"], ask: "Every winner of the CAF African Footballer of the Year award (and France Football's earlier African award), to the latest." },
  { id: "bank-award-wc-golden-boot", q: "Name a winner of the World Cup Golden Boot", hint: "Since 1990.", theme: "world cup", type: "player", max: 15, min: 6,
    ref: ["FIFA World Cup awards"], ask: "Every men's World Cup top scorer (Golden Boot or Golden Shoe winner) from 1990 to the latest, including shared winners." },
  { id: "bank-award-pl-golden-boot", q: "Name a winner of the Premier League Golden Boot", theme: "premier league", type: "player", max: 40,
    ref: ["Premier League Golden Boot"], ask: "Every Premier League top scorer (outright or shared), 1992–93 to the latest finished season." },
  { id: "bank-manager-ucl", q: "Name a manager who has won the Champions League", hint: "Since 1993.", theme: "managers", type: "person", max: 30, min: 10,
    ref: ["List of European Cup and UEFA Champions League winning managers"], ask: "Every manager who won the Champions League from 1993 to the latest final." },
  { id: "bank-manager-pl", q: "Name a manager who has won the Premier League", theme: "managers", type: "person", max: 20, min: 8,
    ref: ["List of English football champions"], ask: "Every manager who won the Premier League title, 1992–93 to the latest finished season." },
  { id: "bank-manager-chelsea-abramovich", q: "Name someone who managed Chelsea under Roman Abramovich", hint: "2003–2022, caretakers included.", theme: "managers", type: "person", max: 20, min: 8,
    ref: ["List of Chelsea F.C. managers"], ask: "Everyone who managed Chelsea, permanent or caretaker, between July 2003 and May 2022." },

  /* ---------- countries and tournaments ---------- */
  { id: "bank-nation-wc-semi", q: "Name a country that has reached a men's World Cup semi-final since 1990", theme: "world cup", type: "nation", max: 25, min: 8,
    ref: ["FIFA World Cup"], ask: "Every national team that reached a men's World Cup semi-final from 1990 to the latest tournament." },
  { id: "bank-nation-euros-winner", q: "Name a country that has won the Euros", theme: "euros", type: "nation", max: 15, min: 6,
    ref: ["UEFA European Championship"], ask: "Every winner of the men's European Championship (West Germany, the Soviet Union and Czechoslovakia count as they were)." },
  { id: "bank-nation-euros-host", q: "Name a country that has hosted the Euros", hint: "Co-hosts count.", theme: "euros", type: "any", max: 30, min: 8,
    ref: ["UEFA European Championship"], ask: "Every country that hosted or co-hosted a men's European Championship, to the latest awarded tournament that has been played (Euro 2020's host countries count)." },
  { id: "bank-nation-animal-nickname", q: "Name a national team nicknamed after an animal", hint: "Like the Super Eagles.", theme: "nicknames", type: "nation", max: 60,
    ref: ["List of UEFA national association football teams by nickname", "List of CAF national association football teams by nickname", "List of CONMEBOL national association football teams by nickname", "List of CONCACAF national association football teams by nickname", "List of AFC national association football teams by nickname", "List of OFC national association football teams by nickname"], ask: "Men's national teams whose common nickname is an animal (Super Eagles, Socceroos, Indomitable Lions…). Give the team, with the nickname among the other names players might type." },
  { id: "bank-school-ncaa", q: "Name a school that has won the NCAA D1 men's soccer title", theme: "usa", type: "school", max: 30, min: 10,
    ref: ["NCAA Division I men's soccer tournament"], ask: "Every school that has won the NCAA Division I men's soccer championship (shared titles count), to the latest." },

  /* ---------- culture, kits and gear ---------- */
  { id: "bank-brand-pl-shirt", q: "Name a brand that has sponsored a Premier League shirt", hint: "On the front of the shirt.", theme: "kits", type: "any", max: 200,
    ask: "Companies or brands that have been the main front-of-shirt sponsor of a Premier League club since 1992. Use the brand's English Wikipedia title." },
  { id: "bank-boot-model", q: "Name a football boot model", hint: "Like the Predator.", theme: "gear", type: "plain", max: 60,
    ask: "Football boot models or lines from any brand (Predator, Mercurial, Copa Mundial, Total 90, Tiempo, Phantom, Future…). Give the model name players would type." },
  { id: "bank-game-not-fifa", q: "Name a football video game that isn't FIFA or EA FC", theme: "games", type: "game", max: 60,
    ref: ["List of association football video games"], ask: "Video games mainly about association football, other than the FIFA and EA Sports FC series (Pro Evolution Soccer, Football Manager, Sensible Soccer, Mario Strikers…)." },
  { id: "bank-work-film-tv", q: "Name a football film or TV show", hint: "Fiction or documentary.", theme: "film & tv", type: "work", max: 120,
    ref: ["List of association football films"], ask: "Films and TV series (fiction or documentary) mainly about association football." },
  { id: "bank-person-commentator", q: "Name a football commentator", hint: "On TV or radio, any country.", theme: "media", type: "person", max: 120,
    ask: "Well-known play-by-play commentators or co-commentators of men's football on TV or radio, in any language. Not studio pundits only." },

  /* ---------- the game itself ---------- */
  { id: "bank-plain-formation", q: "Name a team formation", hint: "Like 4-4-2.", theme: "tactics", type: "plain", max: 25, min: 8,
    ref: ["Formation (association football)"], ask: "Team formations as numbers (4-4-2, 4-3-3, 3-5-2…), plus named ones (Christmas tree, diamond, WM). Accept the digits without dashes as another spelling." },
  { id: "bank-plain-restart", q: "Name a way play restarts in a football match", theme: "rules", type: "plain", max: 10, min: 5,
    ref: ["Laws of the Game (association football)"], ask: "The ways play is restarted under the Laws of the Game (kick-off, throw-in, goal kick, corner kick, free kick, penalty kick, dropped ball)." },
  { id: "bank-plain-referee", q: "Name something a referee carries or wears", theme: "rules", type: "plain", max: 20, min: 6,
    ask: "Things a professional match referee carries or wears during a game (whistle, yellow card, red card, watch, notebook, coin…)." },
  { id: "bank-plain-body-part", q: "Name a part of the body a player can legally score with", theme: "rules", type: "plain", max: 20, min: 6,
    ask: "Parts of the body an outfield player may legally score with under the Laws of the Game (anything but the hand and arm)." },
  { id: "bank-plain-training", q: "Name a piece of football training equipment", theme: "gear", type: "plain", max: 40, min: 8,
    ask: "Equipment used in football training sessions (cones, bibs, poles, ladders, mannequins, rebounders…)." },
  { id: "bank-plain-skill-named", q: "Name a skill move named after a player", hint: "Like the Cruyff turn.", theme: "tactics", type: "plain", max: 20, min: 5,
    ask: "Skill moves or techniques commonly named after a player (Cruyff turn, Panenka, Zidane roulette, Ronaldo chop…)." },
  /* ---------- event prompts (Yugo kept these Dec 24, 2026): each runs only on its own day ---------- */
  { id: "bank-event-lunar-ny", q: "Name a Chinese, Japanese or South Korean player who has played in the Premier League", on: "2027-02-06",
    theme: "event: lunar new year", type: "player", max: 60, min: 8,
    ask: "Men's footballers from China, Japan or South Korea (by national team) who have played at least one Premier League match, 1992–93 to today." },
  { id: "bank-event-irish-pl", q: "Name an Irish player who has played in the Premier League", hint: "Republic of Ireland or Northern Ireland internationals.", on: "2027-03-17",
    theme: "event: st patrick's players", type: "player", max: 200,
    ask: "Men's footballers capped by the Republic of Ireland or Northern Ireland senior national team who have played at least one Premier League match, 1992–93 to today." },
  { id: "bank-event-green-clubs", q: "Name a club that plays in green", hint: "Green home shirts.", on: "2027-03-17",
    theme: "event: st patrick's kits", type: "club", max: 80,
    ask: "Men's professional clubs whose traditional home shirt is mainly green (all green, or green-and-white hoops or stripes, like Celtic, Sporting CP, Werder Bremen, Saint-Étienne, Plymouth Argyle)." },
  { id: "bank-event-ucl-finalists", q: "Name a club that has reached a Champions League final", hint: "Since 1993, when it became the Champions League.", on: "2027-06-05",
    theme: "event: champions league final", type: "club", max: 40, min: 10,
    ref: ["List of European Cup and UEFA Champions League finals"], ask: "Every club that played in a UEFA Champions League final from 1993 to the latest one on the page, winners and runners-up." },
  { id: "bank-event-usa-wc-scorers", q: "Name an American player who has scored at a men's World Cup", hint: "Own goals and shoot-outs don't count.", on: "2027-07-04",
    theme: "event: july 4", type: "player", max: 40, min: 8,
    ref: ["United States at the FIFA World Cup"], ask: "Every player who has scored for the United States men's national team at a FIFA World Cup finals tournament, 1930 to the latest." },
  { id: "bank-event-devils", q: "Name a club or national team nicknamed the Devils, Demons or Ghosts", hint: "Red Devils count.", on: "2027-10-31",
    theme: "event: halloween", type: "any", max: 60, min: 6,
    ask: "Men's clubs or national teams whose common nickname is the Devils, Red Devils, Demons or Ghosts (Manchester United, Belgium, Crawley Town…). Give the club or team's English Wikipedia title." },
  { id: "bank-event-usmnt-big5", q: "Name a USMNT player who has played in one of Europe's big five leagues", hint: "Premier League, La Liga, Bundesliga, Serie A or Ligue 1.", on: "2027-11-25",
    theme: "event: thanksgiving", type: "player", max: 200,
    ask: "Men's footballers capped by the United States senior national team who have played at least one league match in the Premier League, La Liga, Bundesliga, Serie A or Ligue 1." },
];

/* the catalog ideas the bank replaces */
export const REPLACED = new Set(BANK.flatMap(b => b.replaces || []));
