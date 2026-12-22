PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS beverages (
  id TEXT PRIMARY KEY,               -- addon item id, e.g. alc:beer or cc:espresso
  slug TEXT UNIQUE NOT NULL,
  addon TEXT NOT NULL,               -- 'brewin' | 'coffee' | other future addon keys
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  grp TEXT DEFAULT '',
  rarity TEXT DEFAULT '',
  rarity_rank INTEGER DEFAULT 0,
  description TEXT DEFAULT '',
  lore TEXT DEFAULT '',
  ingredients TEXT DEFAULT '[]',     -- JSON [{item,count}]
  preparation TEXT DEFAULT '[]',     -- JSON [step,...]
  effects TEXT DEFAULT '[]',         -- JSON
  properties TEXT DEFAULT '{}',      -- JSON (caffeine, alcohol points, brew time ...)
  secret INTEGER DEFAULT 0,          -- secret/master brew: recipe hidden publicly unless revealed
  recipe_revealed INTEGER DEFAULT 0,
  icon TEXT,                         -- file name under data/uploads/icons
  intermediate_icon TEXT,
  ages_from TEXT, ages_into TEXT,
  sort_index INTEGER DEFAULT 0,
  status TEXT DEFAULT 'published',   -- published | draft
  featured INTEGER DEFAULT 0,
  overrides TEXT DEFAULT '[]',       -- JSON list of fields edited in the admin panel; reimport never touches these
  source TEXT DEFAULT 'import',      -- import | manual
  addon_version TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_bev_addon ON beverages(addon, category);
CREATE TABLE IF NOT EXISTS categories (
  addon TEXT NOT NULL, name TEXT NOT NULL, blurb TEXT DEFAULT '', sort_index INTEGER DEFAULT 0,
  PRIMARY KEY(addon, name)
);
CREATE TABLE IF NOT EXISTS addons (
  key TEXT PRIMARY KEY, title TEXT NOT NULL, blurb TEXT DEFAULT '', version TEXT DEFAULT '', imported_at TEXT
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT, discord_id TEXT UNIQUE NOT NULL, username TEXT NOT NULL,
  avatar TEXT, is_admin INTEGER DEFAULT 0, created_at TEXT NOT NULL, last_login TEXT
);
CREATE TABLE IF NOT EXISTS favorites (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  beverage_id TEXT NOT NULL REFERENCES beverages(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL, PRIMARY KEY(user_id, beverage_id)
);
CREATE TABLE IF NOT EXISTS players (        -- Minecraft (Bedrock) players known to the site
  id INTEGER PRIMARY KEY AUTOINCREMENT, gamertag TEXT UNIQUE NOT NULL, xuid TEXT,
  user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
  link_status TEXT DEFAULT 'unlinked',      -- unlinked | pending | verified
  link_code TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discoveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
  beverage_id TEXT NOT NULL REFERENCES beverages(id) ON DELETE CASCADE,
  discovered_at TEXT NOT NULL, source TEXT DEFAULT 'manual',   -- manual | ingest
  UNIQUE(player_id, beverage_id)
);
CREATE INDEX IF NOT EXISTS ix_disc_time ON discoveries(discovered_at);
CREATE TABLE IF NOT EXISTS announcements (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL,
  pinned INTEGER DEFAULT 0, source TEXT DEFAULT 'site', external_id TEXT UNIQUE,
  author TEXT DEFAULT '', published_at TEXT NOT NULL, visible INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT, action TEXT, detail TEXT
);
