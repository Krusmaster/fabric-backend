-- SUPA1: an invented shop, shaped as a Supabase project is (an auth schema beside public). No real person or company.
CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY);
CREATE TABLE auth.sessions (id uuid PRIMARY KEY, user_id uuid REFERENCES auth.users);

CREATE TABLE public.profiles (id uuid PRIMARY KEY REFERENCES auth.users ON DELETE CASCADE, display_name text, password text);
CREATE TABLE public.customers (id bigint, name text, referred_by bigint);                 -- no key declared; holds
CREATE TABLE public.orders (id bigint PRIMARY KEY, customer_id bigint, placed_at timestamptz);   -- 7 of 500 point at nothing
CREATE TABLE public.products (id integer PRIMARY KEY, sku text UNIQUE, category_id integer);
CREATE TABLE public.categories (id integer PRIMARY KEY, name text, parent_id integer REFERENCES public.categories);  -- a self reference
CREATE TABLE public.order_items (order_id bigint REFERENCES public.orders, line_no integer, product_id bigint, qty integer,
                                 PRIMARY KEY (order_id, line_no));                          -- a composite key
CREATE TABLE public.shipments (id bigint PRIMARY KEY, order_id bigint, line_no integer, note jsonb);
ALTER TABLE public.shipments ADD CONSTRAINT shipments_line_fk FOREIGN KEY (order_id, line_no) REFERENCES public.order_items NOT VALID;
CREATE TABLE public."Invoice" ("Id" bigint, "OrderId" bigint, "Total" numeric(12,2));      -- mixed case; 3 repeated, 2 empty keys
CREATE TABLE public."Payment's ""log""" (id bigint, "order""id" bigint, customer_id bigint);     -- quotes in the names
CREATE TABLE public.events (id bigint, customer_id bigint, happened_on date NOT NULL) PARTITION BY RANGE (happened_on);
CREATE TABLE public.events_2025 PARTITION OF public.events FOR VALUES FROM ('2025-01-01') TO ('2026-01-01');
CREATE TABLE public.events_2026 PARTITION OF public.events FOR VALUES FROM ('2026-01-01') TO ('2027-01-01');
CREATE TABLE public.labels (id text PRIMARY KEY, product_id text);                          -- text against an integer key
CREATE TABLE public.carts (id bigint PRIMARY KEY, customer_id bigint);                       -- empty
CREATE VIEW public.open_orders AS SELECT * FROM public.orders;

INSERT INTO auth.users SELECT ('00000000-0000-0000-0000-' || lpad(n::text, 12, '0'))::uuid FROM generate_series(1, 20) n;
INSERT INTO public.profiles SELECT id, 'Person ' || right(id::text, 2), 'secret-row-value' FROM auth.users;
INSERT INTO public.customers SELECT n, 'Customer ' || n, NULLIF(n / 2, 0) FROM generate_series(1, 100) n;
INSERT INTO public.orders SELECT n, CASE WHEN n <= 7 THEN 9000 + n ELSE n % 100 + 1 END, '2026-01-01' FROM generate_series(1, 500) n;
INSERT INTO public.categories SELECT n, 'Category ' || n, NULLIF(n / 3, 0) FROM generate_series(1, 12) n;
INSERT INTO public.products SELECT n, 'SKU-' || n, n % 12 + 1 FROM generate_series(1, 40) n;
INSERT INTO public.order_items SELECT o, l, (o + l) % 40 + 1, l FROM generate_series(1, 500) o, generate_series(1, 2) l;
INSERT INTO public.shipments SELECT n, n, 1, '{"a": 1}' FROM generate_series(1, 60) n;
INSERT INTO public."Invoice" SELECT CASE WHEN n > 198 THEN NULL WHEN n > 195 THEN 1 ELSE n END, n, n FROM generate_series(1, 200) n;
INSERT INTO public."Payment's ""log""" SELECT n, n, n % 100 + 1 FROM generate_series(1, 50) n;
INSERT INTO public.events SELECT n, n % 100 + 1, date '2025-06-01' + n FROM generate_series(1, 400) n;
INSERT INTO public.labels SELECT 'L' || n, n::text FROM generate_series(1, 10) n;
ANALYZE;
