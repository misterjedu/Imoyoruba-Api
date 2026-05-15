-- Mirror of alembic 001 for Supabase CLI deploys.
-- Prefer `alembic upgrade head` in imoyoruba-api for local dev.

CREATE TABLE IF NOT EXISTS domains (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE,
  sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS entry_types (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE,
  domain_id INTEGER REFERENCES domains(id)
);

CREATE TABLE IF NOT EXISTS categories (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dialects (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS tags (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS source_types (
  id SERIAL PRIMARY KEY,
  slug VARCHAR(32) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS profiles (
  id UUID PRIMARY KEY,
  display_name VARCHAR(255),
  avatar_url TEXT,
  role VARCHAR(32) NOT NULL DEFAULT 'contributor',
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS entries (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  slug VARCHAR(128) NOT NULL,
  domain_id INTEGER NOT NULL REFERENCES domains(id),
  entry_type_id INTEGER NOT NULL REFERENCES entry_types(id),
  primary_dialect_id INTEGER REFERENCES dialects(id),
  created_by UUID REFERENCES profiles(id),
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now(),
  deleted_at TIMESTAMPTZ,
  UNIQUE (domain_id, slug)
);

CREATE TABLE IF NOT EXISTS entry_translations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entry_id UUID NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
  locale VARCHAR(8) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
  headline TEXT NOT NULL DEFAULT '',
  body JSONB NOT NULL DEFAULT '{}',
  body_schema_version INTEGER DEFAULT 1,
  updated_by UUID REFERENCES profiles(id),
  updated_at TIMESTAMPTZ DEFAULT now(),
  UNIQUE (entry_id, locale)
);

-- RLS: deny direct client access; API uses service role
ALTER TABLE entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE entry_translations ENABLE ROW LEVEL SECURITY;

CREATE POLICY "service_role_all_entries" ON entries
  FOR ALL USING (auth.role() = 'service_role');

CREATE POLICY "service_role_all_translations" ON entry_translations
  FOR ALL USING (auth.role() = 'service_role');
