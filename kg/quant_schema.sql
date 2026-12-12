-- Toro Seduto: Quant Knowledge Graph (DuckDB). What we know about HOW to do quantitative analysis.
-- Separate layer from the market KG (kg/schema.sql), same database file.
-- Tiers: gold = human-verified · silver = LLM-extracted with citation and confidence · bronze = proposed, not used by agents.

CREATE TABLE IF NOT EXISTS q_source (
  source_id    TEXT PRIMARY KEY,            -- = id in kg/corpus_manifest.yaml
  title        TEXT NOT NULL,
  authors      TEXT,
  year         INTEGER,
  kind         TEXT CHECK (kind IN ('book','course','paper','notes')),
  url          TEXT,
  license      TEXT,
  sha256       TEXT,                        -- of the downloaded file
  route        TEXT,                        -- arxiv_html | html | pdf | ocr | manual
  converted_at TIMESTAMPTZ,
  quality      JSON                         -- conversion checks: pages, garbled_ratio, formulas_ok
);

CREATE TABLE IF NOT EXISTS q_chunk (
  chunk_id     TEXT PRIMARY KEY,
  source_id    TEXT NOT NULL REFERENCES q_source(source_id),
  section_path TEXT,                        -- e.g. "3 Volatility > 3.2 Realized variance"
  kind         TEXT CHECK (kind IN ('text','equation','theorem','definition','table','algorithm','figure_caption')),
  page_from    INTEGER,
  page_to      INTEGER,
  text_md      TEXT NOT NULL,               -- Markdown with LaTeX formulas
  embedding    FLOAT[768]
);

-- Typed nodes
CREATE TABLE IF NOT EXISTS q_node (
  node_id      TEXT PRIMARY KEY,            -- e.g. method:har_rv, concept:volatility_clustering
  type         TEXT NOT NULL CHECK (type IN ('concept','method','phenomenon','claim','pitfall','skill','assumption','dataset')),
  name         TEXT NOT NULL,
  aliases      TEXT[],
  summary      TEXT,                        -- <= 60 words, our own words
  card         JSON,                        -- type-specific fields, see below
  tier         TEXT NOT NULL DEFAULT 'bronze' CHECK (tier IN ('gold','silver','bronze')),
  confidence   DOUBLE CHECK (confidence BETWEEN 0 AND 1),
  verified_by  TEXT,                        -- human reviewer for gold
  created_at   TIMESTAMPTZ NOT NULL,
  updated_at   TIMESTAMPTZ NOT NULL,
  embedding    FLOAT[768]
);
-- card fields by type:
--  method:     {formula_latex, parameters:[{name, meaning, typical}], inputs, outputs, assumptions:[node_id],
--               failure_modes, complexity, implemented_in: "toro.quant.<module>.<fn>" | null}
--  claim:      {statement, effect_size, sample, period, asset_class, frequency, replicated: true|false|unknown}
--  pitfall:    {description, detection, mitigation}
--  skill:      {level: foundation|core|advanced, demand_count: int (docs/research/SKILLS.md)}
--  phenomenon: {description, asset_classes}

-- Typed relations
CREATE TABLE IF NOT EXISTS q_edge (
  src          TEXT NOT NULL REFERENCES q_node(node_id),
  rel          TEXT NOT NULL CHECK (rel IN (
                 'estimates','assumes','extends','alternative_to','special_case_of',
                 'supports','contradicts','replicates',
                 'requires_skill','prerequisite_of',
                 'affects','mitigates',
                 'used_by_agent','implemented_in')),
  dst          TEXT NOT NULL,               -- node_id, or agent/code reference for used_by_agent/implemented_in
  strength     DOUBLE,                      -- for supports/contradicts
  context      TEXT,                        -- e.g. "crypto, daily, 2015-2020"
  tier         TEXT NOT NULL DEFAULT 'bronze' CHECK (tier IN ('gold','silver','bronze')),
  PRIMARY KEY (src, rel, dst)
);

-- Provenance: every node and edge is backed by exact passages
CREATE TABLE IF NOT EXISTS q_citation (
  node_id      TEXT NOT NULL REFERENCES q_node(node_id),
  chunk_id     TEXT NOT NULL REFERENCES q_chunk(chunk_id),
  page         INTEGER,
  quote        TEXT,                        -- short supporting excerpt (<= 40 words)
  PRIMARY KEY (node_id, chunk_id)
);

-- Citation graph between sources (from bibliographies)
CREATE TABLE IF NOT EXISTS q_cites (
  citing       TEXT NOT NULL REFERENCES q_source(source_id),
  cited_title  TEXT NOT NULL,
  cited_source TEXT,                        -- q_source id if in corpus
  PRIMARY KEY (citing, cited_title)
);

-- Human review queue (human + AI curation)
CREATE TABLE IF NOT EXISTS q_review (
  node_id      TEXT NOT NULL REFERENCES q_node(node_id),
  proposed_at  TIMESTAMPTZ NOT NULL,
  decision     TEXT CHECK (decision IN ('accept','reject','edit')),
  reviewer     TEXT,
  note         TEXT,
  decided_at   TIMESTAMPTZ,
  PRIMARY KEY (node_id, proposed_at)
);

-- Evaluation: gold questions to measure whether the KG makes answers better
CREATE TABLE IF NOT EXISTS q_benchmark (
  q_id         TEXT PRIMARY KEY,
  question     TEXT NOT NULL,
  answer       TEXT NOT NULL,
  source_id    TEXT REFERENCES q_source(source_id),
  page         INTEGER,
  skill        TEXT
);
