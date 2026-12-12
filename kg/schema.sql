-- Toro Seduto: temporal knowledge graph (DuckDB). Bitemporal, append-only.
-- valid_from/valid_to = when true in the world; recorded_at = when we learned it.
-- Every point-in-time query MUST filter: recorded_at <= :asof

CREATE TABLE IF NOT EXISTS source (
  source_id    TEXT PRIMARY KEY,
  name         TEXT NOT NULL,
  kind         TEXT NOT NULL,           -- rss | api | filing | onchain | social
  tier         TEXT NOT NULL CHECK (tier IN ('T1','T2','T3','T4')),
  url          TEXT
);

CREATE TABLE IF NOT EXISTS evidence (
  ev_id        TEXT PRIMARY KEY,        -- e.g. ev_<sha256 prefix>
  source_id    TEXT NOT NULL REFERENCES source(source_id),
  url          TEXT,
  published_at TIMESTAMPTZ,             -- as stated by the source
  recorded_at  TIMESTAMPTZ NOT NULL,    -- when we ingested it
  sha256       TEXT NOT NULL,
  raw_text     TEXT,
  sanitized    BOOLEAN NOT NULL DEFAULT FALSE,
  quarantined  BOOLEAN NOT NULL DEFAULT FALSE,
  embedding    FLOAT[384]               -- local sentence-transformers
);

CREATE TABLE IF NOT EXISTS entity (
  entity_id    TEXT PRIMARY KEY,
  type         TEXT NOT NULL CHECK (type IN ('asset','venue','issuer','regulator','person','stablecoin','macro_indicator','edge')),
  name         TEXT NOT NULL,
  aliases      TEXT[],
  recorded_at  TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS relation (
  rel_id       TEXT PRIMARY KEY,
  type         TEXT NOT NULL,           -- listed_on | issued_by | pegged_to | regulates | party_to | unlock_schedule | correlated_with
  src          TEXT NOT NULL REFERENCES entity(entity_id),
  dst          TEXT NOT NULL REFERENCES entity(entity_id),
  attrs        JSON,
  valid_from   TIMESTAMPTZ NOT NULL,
  valid_to     TIMESTAMPTZ,             -- NULL = still valid
  recorded_at  TIMESTAMPTZ NOT NULL,
  ev_id        TEXT NOT NULL REFERENCES evidence(ev_id),
  confidence   DOUBLE NOT NULL CHECK (confidence BETWEEN 0 AND 1)
);

CREATE TABLE IF NOT EXISTS event (
  event_id     TEXT PRIMARY KEY,
  type         TEXT NOT NULL CHECK (type IN ('EXPLOIT','INSOLVENCY','DELIST','LIST','REGULATORY','ETF_FLOW','UNLOCK','OUTAGE','FORK','MACRO_RELEASE','DEPEG')),
  event_time   TIMESTAMPTZ NOT NULL,    -- when it happens / happened
  recorded_at  TIMESTAMPTZ NOT NULL,    -- first time we knew
  severity     TEXT CHECK (severity IN ('low','med','high')),
  direction    TEXT CHECK (direction IN ('bullish','bearish','unclear')),
  attrs        JSON,                    -- e.g. {"amount_usd":..,"consensus":..,"actual":..}
  confidence   DOUBLE NOT NULL,
  superseded_by TEXT                    -- correction chain, never overwrite
);

CREATE TABLE IF NOT EXISTS event_entity (
  event_id     TEXT REFERENCES event(event_id),
  entity_id    TEXT REFERENCES entity(entity_id),
  role         TEXT,                    -- subject | venue | counterparty
  PRIMARY KEY (event_id, entity_id)
);

CREATE TABLE IF NOT EXISTS event_evidence (
  event_id     TEXT REFERENCES event(event_id),
  ev_id        TEXT REFERENCES evidence(ev_id),
  PRIMARY KEY (event_id, ev_id)
);

-- Episodic memory: one row per decision dossier
CREATE TABLE IF NOT EXISTS episode (
  dossier_id   TEXT PRIMARY KEY,
  as_of        TIMESTAMPTZ NOT NULL,
  symbol       TEXT NOT NULL,
  edge_id      TEXT NOT NULL,
  regime       TEXT,
  verdicts     JSON NOT NULL,           -- {agent: verdict}
  decision     TEXT NOT NULL,
  shadow       BOOLEAN NOT NULL,        -- true = agent verdicts recorded, not applied
  outcome_r    DOUBLE,                  -- filled at close
  summary      TEXT,                    -- <=100 words
  embedding    FLOAT[384]
);

CREATE TABLE IF NOT EXISTS episode_event (
  dossier_id   TEXT REFERENCES episode(dossier_id),
  event_id     TEXT REFERENCES event(event_id),
  PRIMARY KEY (dossier_id, event_id)
);

CREATE TABLE IF NOT EXISTS lesson (
  lesson_id    TEXT PRIMARY KEY,
  level        TEXT NOT NULL CHECK (level IN ('episode','week','regime')),
  text         TEXT NOT NULL,           -- <=25 words
  agent        TEXT,
  created_at   TIMESTAMPTZ NOT NULL,
  expires_at   TIMESTAMPTZ,
  status       TEXT NOT NULL DEFAULT 'hypothesis'  -- hypothesis | validated | rejected
);

-- Example point-in-time query: high-severity events on SOL known at :asof, last 72h
-- SELECT e.* FROM event e JOIN event_entity x USING (event_id)
-- WHERE x.entity_id = 'asset:SOL' AND e.recorded_at <= :asof
--   AND e.event_time BETWEEN :asof - INTERVAL 72 HOUR AND :asof + INTERVAL 72 HOUR
--   AND e.severity = 'high' AND e.superseded_by IS NULL;
