-- Created once when the database volume is initialised. The core app also creates
-- pg_trgm in a migration, so non-Docker databases work too.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
