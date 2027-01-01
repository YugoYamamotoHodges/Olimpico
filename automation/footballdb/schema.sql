-- The Olimpico football database.
--
-- Written for Postgres. build.py makes the same tables in SQLite (it swaps the types, nothing else), so the two never drift apart.
-- Every id is the thing's Wikidata number (Lionel Messi is Q615, so player_id 615). Things Wikidata doesn't have get an id above
-- 1,000,000,000. An id never changes once given.
-- A person who played and later managed has the same number in players and managers; managers.player_id links the two rows.

-- ---------------------------------------------------------------- where the facts come from
CREATE TABLE sources (
  source_code   TEXT PRIMARY KEY,                       -- one letter, used in every "sources" column below
  name          TEXT NOT NULL,
  url           TEXT NOT NULL,
  licence       TEXT NOT NULL,
  what          TEXT NOT NULL,                          -- what it is used for here
  retrieved     TEXT NOT NULL
);

-- ---------------------------------------------------------------- countries and competitions
CREATE TABLE countries (
  country_id    INTEGER PRIMARY KEY,
  name          TEXT NOT NULL UNIQUE,                   -- football nations: England, Scotland, Wales and Northern Ireland are separate
  fifa_code     TEXT UNIQUE CHECK (length(fifa_code) = 3),   -- empty for the few that play outside FIFA (Greenland, Jersey, Isle of Man …)
  confederation TEXT CHECK (confederation IN ('UEFA','CONMEBOL','CONCACAF','CAF','AFC','OFC')),
  is_former     BOOLEAN NOT NULL DEFAULT FALSE,         -- Yugoslavia, Soviet Union, East Germany …
  successor_id  INTEGER REFERENCES countries(country_id)      -- the country whose team took its place
);

CREATE TABLE competitions (
  competition_id   INTEGER PRIMARY KEY,
  name             TEXT NOT NULL,
  kind             TEXT NOT NULL CHECK (kind IN ('league','state league','cup','youth','reserve','other')),   -- 'league': a men's senior league. 'state league': Brazil's state championships.
  country_id       INTEGER REFERENCES countries(country_id),   -- the country whose league it is (East Germany for the DDR-Oberliga); empty for international competitions
  tier             SMALLINT CHECK (tier BETWEEN 1 AND 12),     -- 1 = top division. The level it has today, or had last; earlier ones are in competition_levels.
  wikipedia_title  TEXT UNIQUE,
  transfermarkt_id TEXT UNIQUE
);

-- the level a league had over the years: England's First Division was the first until 1991-92 and the second from 1992-93 to 2003-04
CREATE TABLE competition_levels (
  competition_id  INTEGER NOT NULL REFERENCES competitions(competition_id),
  period          SMALLINT NOT NULL,                    -- 1, 2, 3 in order of time
  level           SMALLINT NOT NULL CHECK (level BETWEEN 1 AND 12),
  first_season    SMALLINT,                             -- the years in which its first and last season at this level began; both empty: no years known, always this level
  last_season     SMALLINT,
  PRIMARY KEY (competition_id, period)
);

-- ---------------------------------------------------------------- stadiums
CREATE TABLE stadiums (
  stadium_id          INTEGER PRIMARY KEY,
  name                TEXT NOT NULL,
  full_name           TEXT,
  search_name         TEXT NOT NULL,                    -- lower case, no accents: how the game compares answers
  city                TEXT,
  metro_city          TEXT,                             -- the big city around it when that is another one: London for a ground in Welling
  country_id          INTEGER REFERENCES countries(country_id),
  latitude            REAL CHECK (latitude BETWEEN -90 AND 90),
  longitude           REAL CHECK (longitude BETWEEN -180 AND 180),
  capacity            INTEGER CHECK (capacity BETWEEN 0 AND 300000),       -- for football, today
  capacity_most       INTEGER CHECK (capacity_most BETWEEN 0 AND 300000),  -- the largest figure its page gives, for any use or any year
  opened              DATE,
  opened_precision    TEXT CHECK (opened_precision IN ('day','month','year')),
  closed              DATE,
  closed_precision    TEXT CHECK (closed_precision IN ('day','month','year')),
  is_open             BOOLEAN NOT NULL DEFAULT TRUE,
  is_training_ground  BOOLEAN NOT NULL DEFAULT FALSE,   -- not a match venue: leave these out of stadium questions
  surface             TEXT,
  owner               TEXT,
  architect           TEXT,
  record_attendance   INTEGER,
  record_details      TEXT,
  wikidata_id         TEXT,
  wikipedia_title     TEXT UNIQUE,
  languages           INTEGER NOT NULL DEFAULT 0,       -- how many Wikipedias have the page: a measure of fame for tiers
  sources             TEXT NOT NULL
);

CREATE TABLE stadium_names (
  stadium_id  INTEGER NOT NULL REFERENCES stadiums(stadium_id),
  name        TEXT NOT NULL,
  kind        TEXT NOT NULL CHECK (kind IN ('former','nickname','other')),
  from_year   SMALLINT,
  to_year     SMALLINT,
  PRIMARY KEY (stadium_id, name, kind)
);

-- ---------------------------------------------------------------- teams
CREATE TABLE teams (
  team_id            INTEGER PRIMARY KEY,
  name               TEXT NOT NULL,                     -- the everyday name: Arsenal, Inter Milan, Spain
  full_name          TEXT,
  short_name         TEXT,
  search_name        TEXT NOT NULL,
  team_type          TEXT NOT NULL CHECK (team_type IN ('club','national','reserve','youth','national youth','representative','college','other')),
  parent_team_id     INTEGER REFERENCES teams(team_id),  -- Real Madrid Castilla -> Real Madrid; Spain under-21 -> Spain
  lineage_id         INTEGER REFERENCES teams(team_id),  -- clubs that carried one name one after the other share this number: AC Cesena until 2018, Cesena FC since. Everybody else has his own team_id here
  country_id         INTEGER REFERENCES countries(country_id),
  city               TEXT,                              -- the town it is known by: Getafe, Istanbul, London
  metro_city         TEXT,                              -- the big city around it when that is another one: Brussels for Anderlecht. "Clubs from Brussels": city = 'Brussels' OR metro_city = 'Brussels'
  founded            DATE,
  founded_precision  TEXT CHECK (founded_precision IN ('day','month','year')),
  dissolved          DATE,
  is_active          BOOLEAN NOT NULL DEFAULT TRUE,
  league_id          INTEGER REFERENCES competitions(competition_id),  -- the league it plays in now; empty for a club that has gone or is in none that we know
  stadium_id         INTEGER REFERENCES stadiums(stadium_id),          -- the ground it plays at now
  shirt_colour       TEXT,                              -- home kit, as #RRGGBB
  shorts_colour      TEXT,
  socks_colour       TEXT,
  owner              TEXT,
  chairman           TEXT,
  website            TEXT,
  wikidata_id        TEXT,
  wikipedia_title    TEXT UNIQUE,
  transfermarkt_id   INTEGER UNIQUE,
  languages          INTEGER NOT NULL DEFAULT 0,
  sources            TEXT NOT NULL,
  CHECK (parent_team_id IS NULL OR parent_team_id <> team_id)
);

CREATE TABLE team_names (
  team_id  INTEGER NOT NULL REFERENCES teams(team_id),
  name     TEXT NOT NULL,
  kind     TEXT NOT NULL CHECK (kind IN ('nickname','other')),                          -- a nickname in its own language (Les Lions Indomptables) and in English (The Indomitable Lions)
  PRIMARY KEY (team_id, name, kind)
);

-- which team played at which ground, and when
CREATE TABLE team_stadiums (
  team_id     INTEGER NOT NULL REFERENCES teams(team_id),
  stadium_id  INTEGER NOT NULL REFERENCES stadiums(stadium_id),
  from_year   SMALLINT,                                 -- empty when no source says; team_seasons.stadium_id shows the seasons it is known for
  to_year     SMALLINT,
  is_current  BOOLEAN NOT NULL DEFAULT FALSE,
  sources     TEXT NOT NULL,
  n_sources   SMALLINT NOT NULL,
  PRIMARY KEY (team_id, stadium_id)
);

-- which league each team played in, season by season
CREATE TABLE team_seasons (
  team_id          INTEGER NOT NULL REFERENCES teams(team_id),
  season           TEXT NOT NULL,                       -- '2005–06', or '2005' where the league follows the calendar year
  start_year       SMALLINT NOT NULL,
  league_id        INTEGER REFERENCES competitions(competition_id),
  league_position  SMALLINT,                            -- place in the final table; empty for half-year championships and the season going on now
  stadium_id       INTEGER REFERENCES stadiums(stadium_id),      -- where it played its home games that season, when a source says so
  sources          TEXT NOT NULL,
  PRIMARY KEY (team_id, season)
);

-- ---------------------------------------------------------------- players
CREATE TABLE players (
  player_id          INTEGER PRIMARY KEY,
  first_name         TEXT,                              -- empty for one-word names such as Ronaldinho
  last_name          TEXT NOT NULL,
  known_as           TEXT NOT NULL,                     -- the name shown as an answer
  full_name          TEXT,
  search_name        TEXT NOT NULL,
  date_of_birth      DATE,
  dob_precision      TEXT CHECK (dob_precision IN ('day','month','year')),
  date_of_death      DATE,
  birth_place        TEXT,                        -- "town, region, country" as the page has it; in the United States always with the state when it is known
  birth_country_id   INTEGER REFERENCES countries(country_id),   -- today's country of his birthplace, where that is known
  nationality_id     INTEGER REFERENCES countries(country_id),   -- the country he played for, otherwise his citizenship; today's name for it (a Soviet international from Kyiv: Ukraine). All his countries: player_nationalities
  position           TEXT CHECK (position IN ('Goalkeeper','Defender','Midfielder','Forward')),
  position_detail    TEXT,                              -- his exact positions, each under one name: 'Left winger, Second striker'; empty when the sources only say defender, midfielder or forward
  foot               TEXT CHECK (foot IN ('left','right','both')),
  height_cm          SMALLINT CHECK (height_cm BETWEEN 140 AND 215),
  career_start       SMALLINT,                          -- first and last year of his senior career
  career_end         SMALLINT,                          -- empty while he is still playing
  is_active          BOOLEAN NOT NULL DEFAULT FALSE,
  current_team_id    INTEGER REFERENCES teams(team_id),
  current_number     SMALLINT,
  national_team_id   INTEGER REFERENCES teams(team_id),  -- the senior national team he won most caps for
  caps               SMALLINT,                          -- caps and goals for that team; a country that is gone and its successor (East Germany and Germany, Yugoslavia and Serbia) are added up, as FIFA does
  international_goals SMALLINT,
  wikidata_id        TEXT,                              -- Q + player_id
  wikipedia_title    TEXT UNIQUE,
  transfermarkt_id   INTEGER UNIQUE,
  languages          INTEGER NOT NULL DEFAULT 0,
  sources            TEXT NOT NULL,
  n_sources          SMALLINT NOT NULL,
  page_checked       DATE,                              -- date of the Wikipedia version that was read
  CHECK (career_end IS NULL OR career_start IS NULL OR career_end >= career_start)
);

-- other names an answer can be typed as
CREATE TABLE player_names (
  player_id  INTEGER NOT NULL REFERENCES players(player_id),
  name       TEXT NOT NULL,
  PRIMARY KEY (name, player_id)
);

CREATE TABLE player_nationalities (
  player_id   INTEGER NOT NULL REFERENCES players(player_id),
  country_id  INTEGER NOT NULL REFERENCES countries(country_id),
  sources     TEXT NOT NULL,
  PRIMARY KEY (player_id, country_id)
);

CREATE TABLE player_positions (
  player_id  INTEGER NOT NULL REFERENCES players(player_id),
  position   TEXT NOT NULL CHECK (position IN ('Goalkeeper','Defender','Midfielder','Forward')),
  rank       SMALLINT NOT NULL,                         -- 1 = main position; a winger is a forward first and a midfielder last
  sources    TEXT NOT NULL,                             -- which sources say so
  PRIMARY KEY (player_id, position)
);

-- his career in order: one row per spell. Two spells at one club are two rows, and a loan is a row of its own.
CREATE TABLE player_spells (
  player_id   INTEGER NOT NULL REFERENCES players(player_id),
  spell_no    SMALLINT NOT NULL,                        -- order in his career; national teams come after clubs
  team_id     INTEGER NOT NULL REFERENCES teams(team_id),
  start_year  SMALLINT,
  end_year    SMALLINT,                                 -- empty when the spell is still going or the end isn't known
  start_date  DATE,                                     -- exact dates where a source has them
  end_date    DATE,
  is_current  BOOLEAN NOT NULL DEFAULT FALSE,
  is_loan     BOOLEAN NOT NULL DEFAULT FALSE,
  appearances SMALLINT,                                 -- clubs: league matches only. National teams: caps.
  goals       SMALLINT,
  note        TEXT,                                     -- guest, trial, reserves, futsal, army …: one with "guest", "trial", "reserves", "indoor", "futsal" or "beach" doesn't by itself make him a player of the club
  sources     TEXT NOT NULL,
  PRIMARY KEY (player_id, spell_no),
  CHECK (end_year IS NULL OR start_year IS NULL OR end_year >= start_year)
);

-- THE table for "who played for …": one row per player and team, all his spells there added up
CREATE TABLE player_teams (
  player_id           INTEGER NOT NULL REFERENCES players(player_id),
  team_id             INTEGER NOT NULL REFERENCES teams(team_id),
  first_year          SMALLINT,
  last_year           SMALLINT,                         -- empty while he is still there
  is_current          BOOLEAN NOT NULL DEFAULT FALSE,
  spells              SMALLINT NOT NULL DEFAULT 1,
  only_on_loan        BOOLEAN NOT NULL DEFAULT FALSE,
  league_appearances  SMALLINT,                         -- national teams: caps
  league_goals        SMALLINT,
  all_appearances     SMALLINT,                         -- every competition
  all_goals           SMALLINT,
  all_assists         SMALLINT,
  totals_cover        TEXT CHECK (totals_cover IN ('whole spell','part of it')),   -- how much of his time there the "all" columns cover
  assists_since       SMALLINT,                         -- first season with assist records (2012 at the earliest)
  main_number         SMALLINT,                         -- the shirt number he wore longest there
  has_played          BOOLEAN,                          -- TRUE: at least one match. FALSE: in the squad but never played. Empty: not known.
  sources             TEXT NOT NULL,                    -- which sources say he was there
  n_sources           SMALLINT NOT NULL,
  confirmed           BOOLEAN NOT NULL,                 -- TRUE when two or more independent records agree
  PRIMARY KEY (player_id, team_id)
);

-- season by season, where a full table exists
CREATE TABLE player_seasons (
  player_id           INTEGER NOT NULL REFERENCES players(player_id),
  team_id             INTEGER NOT NULL REFERENCES teams(team_id),
  season              TEXT NOT NULL,                    -- '2005–06', or '2005' for calendar-year leagues and national teams
  start_year          SMALLINT NOT NULL,
  league_id           INTEGER REFERENCES competitions(competition_id),
  league_appearances  SMALLINT,
  league_goals        SMALLINT,
  all_appearances     SMALLINT,
  all_goals           SMALLINT,
  all_assists         SMALLINT,
  minutes             INTEGER,
  sources             TEXT NOT NULL,
  PRIMARY KEY (player_id, team_id, season)
);

-- THE table for "who played in the Premier League / Serie A …": one row per player and league
CREATE TABLE player_leagues (
  player_id     INTEGER NOT NULL REFERENCES players(player_id),
  league_id     INTEGER NOT NULL REFERENCES competitions(competition_id),
  first_season  SMALLINT NOT NULL,                      -- start year of the first and last season he was at a club in this league
  last_season   SMALLINT NOT NULL,
  level         SMALLINT,                               -- the level of the league in those years, 1 = top flight. A league that changed level in his time gives two rows.
  appearances   SMALLINT,                               -- matches that a season table or match record shows (can be fewer than he really played)
  certain       BOOLEAN NOT NULL,                       -- TRUE: he surely played in it. FALSE: his club was in it for part of his time there, and nothing shows when he played.
  sources       TEXT NOT NULL,                          -- S = season table, T = match records, C = Wikipedia's list of that league's players, W = his years at the club and the club's league in them
  PRIMARY KEY (player_id, league_id, first_season)
);

CREATE TABLE player_shirt_numbers (
  player_id   INTEGER NOT NULL REFERENCES players(player_id),
  team_id     INTEGER NOT NULL REFERENCES teams(team_id),
  season      TEXT NOT NULL,                            -- '2005–06', or the tournament: '2010 FIFA World Cup'
  number      SMALLINT NOT NULL CHECK (number BETWEEN 0 AND 999),
  start_year  SMALLINT NOT NULL,
  sources     TEXT NOT NULL,
  PRIMARY KEY (player_id, team_id, season, number)
);

-- youth football is kept apart, so that "played for" never picks up an academy player by mistake
CREATE TABLE player_youth_spells (
  player_id   INTEGER NOT NULL REFERENCES players(player_id),
  spell_no    SMALLINT NOT NULL,
  team_id     INTEGER REFERENCES teams(team_id),         -- empty when the youth side has no page of its own
  team_name   TEXT NOT NULL,
  start_year  SMALLINT,
  end_year    SMALLINT,
  is_college  BOOLEAN NOT NULL DEFAULT FALSE,            -- a university's or college's team, from the box or from Wikipedia's list of that team's players (then without years)
  PRIMARY KEY (player_id, spell_no)
);

-- squads named for World Cups, continental championships and other tournaments
CREATE TABLE tournament_squads (
  player_id   INTEGER NOT NULL REFERENCES players(player_id),
  team_id     INTEGER NOT NULL REFERENCES teams(team_id),
  tournament  TEXT NOT NULL,                            -- '2010 FIFA World Cup'
  year        SMALLINT NOT NULL,
  number      SMALLINT,
  club_id     INTEGER REFERENCES teams(team_id),         -- his club at the time
  caps_before SMALLINT,
  PRIMARY KEY (player_id, team_id, tournament)
);

-- ---------------------------------------------------------------- managers
CREATE TABLE managers (
  manager_id        INTEGER PRIMARY KEY,
  player_id         INTEGER UNIQUE REFERENCES players(player_id),   -- filled when he was also a player
  first_name        TEXT,
  last_name         TEXT NOT NULL,
  known_as          TEXT NOT NULL,
  full_name         TEXT,
  search_name       TEXT NOT NULL,
  date_of_birth     DATE,
  dob_precision     TEXT CHECK (dob_precision IN ('day','month','year')),
  date_of_death     DATE,
  birth_place       TEXT,
  birth_country_id  INTEGER REFERENCES countries(country_id),
  nationality_id    INTEGER REFERENCES countries(country_id),
  career_start      SMALLINT,                           -- first and last year as a head coach
  career_end        SMALLINT,
  is_active         BOOLEAN NOT NULL DEFAULT FALSE,     -- in charge of a team now
  current_team_id   INTEGER REFERENCES teams(team_id),
  wikidata_id       TEXT,
  wikipedia_title   TEXT UNIQUE,
  transfermarkt_id  INTEGER UNIQUE,
  languages         INTEGER NOT NULL DEFAULT 0,
  sources           TEXT NOT NULL,
  n_sources         SMALLINT NOT NULL
);

-- head coaches only. Assistants, youth coaches and directors are in staff_spells.
CREATE TABLE manager_spells (
  manager_id      INTEGER NOT NULL REFERENCES managers(manager_id),
  spell_no        SMALLINT NOT NULL,
  team_id         INTEGER NOT NULL REFERENCES teams(team_id),
  start_date      DATE,
  start_precision TEXT CHECK (start_precision IN ('day','month','year')),
  end_date        DATE,
  end_precision   TEXT CHECK (end_precision IN ('day','month','year')),
  is_current      BOOLEAN NOT NULL DEFAULT FALSE,
  role            TEXT NOT NULL CHECK (role IN ('manager','caretaker','player-manager')),
  played          SMALLINT,
  won             SMALLINT,
  drawn           SMALLINT,
  lost            SMALLINT,
  sources         TEXT NOT NULL,
  n_sources       SMALLINT NOT NULL,
  confirmed       BOOLEAN NOT NULL,
  PRIMARY KEY (manager_id, spell_no)
);

CREATE TABLE staff_spells (
  manager_id  INTEGER NOT NULL REFERENCES managers(manager_id),
  spell_no    SMALLINT NOT NULL,
  team_id     INTEGER REFERENCES teams(team_id),
  team_name   TEXT NOT NULL,
  role        TEXT NOT NULL,                            -- assistant, youth, goalkeeping coach, executive …
  start_year  SMALLINT,
  end_year    SMALLINT,
  is_current  BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (manager_id, spell_no)
);

-- ---------------------------------------------------------------- quality control
-- every disagreement between sources, and what was done about it
CREATE TABLE data_issues (
  issue_id    INTEGER PRIMARY KEY,
  table_name  TEXT NOT NULL,
  row_id      INTEGER NOT NULL,                         -- player_id, manager_id, team_id or stadium_id
  team_id     INTEGER,
  field       TEXT NOT NULL,
  used        TEXT,                                     -- what the database says
  rejected    TEXT,                                     -- what another source says
  used_from   TEXT,
  other_from  TEXT,
  severity    SMALLINT NOT NULL CHECK (severity BETWEEN 1 AND 3)   -- 3 = could change an answer
);

-- corrections made by hand. They win over every source and are applied again on every rebuild.
CREATE TABLE corrections (
  correction_id INTEGER PRIMARY KEY,
  table_name    TEXT NOT NULL,
  row_key       TEXT NOT NULL,
  field         TEXT NOT NULL,
  value         TEXT,
  reason        TEXT NOT NULL,
  made_on       DATE NOT NULL
);

CREATE TABLE build_info (
  key    TEXT PRIMARY KEY,
  value  TEXT NOT NULL
);

-- ---------------------------------------------------------------- indexes: every question starts from a team, a country or a name
CREATE INDEX ix_player_teams_team     ON player_teams (team_id);
CREATE INDEX ix_player_spells_team    ON player_spells (team_id);
CREATE INDEX ix_player_seasons_team   ON player_seasons (team_id, start_year);
CREATE INDEX ix_player_seasons_league ON player_seasons (league_id, start_year);
CREATE INDEX ix_player_leagues_league ON player_leagues (league_id);
CREATE INDEX ix_team_seasons_league   ON team_seasons (league_id, start_year);
CREATE INDEX ix_shirt_numbers_team    ON player_shirt_numbers (team_id, number);
CREATE INDEX ix_players_search        ON players (search_name);
CREATE INDEX ix_players_nationality   ON players (nationality_id, position);
CREATE INDEX ix_player_names_player   ON player_names (player_id);
CREATE INDEX ix_nationalities_country ON player_nationalities (country_id);
CREATE INDEX ix_manager_spells_team   ON manager_spells (team_id);
CREATE INDEX ix_managers_search       ON managers (search_name);
CREATE INDEX ix_teams_search          ON teams (search_name);
CREATE INDEX ix_teams_country         ON teams (country_id, team_type);
CREATE INDEX ix_team_stadiums_stadium ON team_stadiums (stadium_id);
CREATE INDEX ix_tournament_squads     ON tournament_squads (team_id, tournament);
CREATE INDEX ix_data_issues_row       ON data_issues (table_name, row_id);

-- ---------------------------------------------------------------- ready-made views
-- a player on one line, with his clubs written out
CREATE VIEW player_cards AS
SELECT p.player_id, p.first_name, p.last_name, p.known_as, p.date_of_birth, p.position, c.name AS nationality, n.name AS national_team, p.caps, p.international_goals,
       p.career_start, p.career_end, p.is_active, t.name AS current_team, p.current_number,
       (SELECT string_agg(x.line, ' | ') FROM (
          SELECT k.name || ' ' || coalesce(CAST(s.start_year AS TEXT), '?') || '–' || coalesce(CAST(s.end_year AS TEXT), '') || CASE WHEN s.is_loan THEN ' (loan)' ELSE '' END
                 || ' ' || coalesce(CAST(s.appearances AS TEXT), '?') || ' (' || coalesce(CAST(s.goals AS TEXT), '?') || ')' AS line
          FROM player_spells s JOIN teams k ON k.team_id = s.team_id WHERE s.player_id = p.player_id ORDER BY s.spell_no) x) AS career
FROM players p LEFT JOIN countries c ON c.country_id = p.nationality_id LEFT JOIN teams n ON n.team_id = p.national_team_id LEFT JOIN teams t ON t.team_id = p.current_team_id;

-- everyone who played for a club or country, with the numbers most prompts need
CREATE VIEW team_players AS
SELECT t.team_id, t.name AS team, t.team_type, p.player_id, p.known_as AS player, p.position, p.date_of_birth, pt.first_year, pt.last_year, pt.is_current, pt.league_appearances, pt.league_goals,
       pt.all_appearances, pt.all_goals, pt.all_assists, pt.totals_cover, pt.main_number, pt.has_played, pt.confirmed, pt.n_sources, p.languages
FROM player_teams pt JOIN teams t ON t.team_id = pt.team_id JOIN players p ON p.player_id = pt.player_id;

-- who was in a team's squad in a season or at a tournament, with his shirt number and figures
CREATE VIEW season_squads AS
SELECT x.team_id, t.name AS team, x.season, x.start_year, x.player_id, p.known_as AS player, p.position,
       (SELECT min(n.number) FROM player_shirt_numbers n WHERE n.player_id = x.player_id AND n.team_id = x.team_id AND n.season = x.season) AS number,
       s.league_id, s.league_appearances, s.league_goals, s.all_appearances, s.all_goals, s.all_assists
FROM (SELECT player_id, team_id, season, start_year FROM player_seasons UNION SELECT player_id, team_id, season, start_year FROM player_shirt_numbers) x
JOIN teams t ON t.team_id = x.team_id JOIN players p ON p.player_id = x.player_id
LEFT JOIN player_seasons s ON s.player_id = x.player_id AND s.team_id = x.team_id AND s.season = x.season;

-- everyone who was head coach of a team
CREATE VIEW team_managers AS
SELECT t.team_id, t.name AS team, m.manager_id, m.known_as AS manager, s.start_date, s.end_date, s.is_current, s.role, s.played, s.won, s.drawn, s.lost, s.confirmed, m.languages
FROM manager_spells s JOIN teams t ON t.team_id = s.team_id JOIN managers m ON m.manager_id = s.manager_id;

-- grounds with the teams that play or played there
CREATE VIEW stadium_teams AS
SELECT g.stadium_id, g.name AS stadium, g.city, c.name AS country, g.capacity, g.opened, g.is_open, t.team_id, t.name AS team, ts.from_year, ts.to_year, ts.is_current
FROM team_stadiums ts JOIN stadiums g ON g.stadium_id = ts.stadium_id JOIN teams t ON t.team_id = ts.team_id LEFT JOIN countries c ON c.country_id = g.country_id;
