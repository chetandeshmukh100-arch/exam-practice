-- Run once in the Supabase SQL editor after the API has created its tables.
-- The browser never reads tables directly (it only signs in and calls the API),
-- so turn on row-level security with NO policies: the public anon/authenticated
-- keys then see nothing. The API connects with the database owner role, which
-- bypasses RLS, so it is unaffected.
alter table profiles          enable row level security;
alter table questions         enable row level security;
alter table papers            enable row level security;
alter table paper_questions   enable row level security;
alter table assignments       enable row level security;
alter table attempts          enable row level security;
alter table attempt_answers   enable row level security;
