-- Sir Edward's online ordering: the database.
-- Run this once in Supabase: SQL Editor > New query > paste all of it > Run.
-- It is safe to run again (after a change, for example): it updates what is there.
--
-- What it sets up
--   menu_items     the dishes and drinks that can be ordered, with their prices
--   shop_settings  the delivery fee
--   staff          who can use the staff page (staff.html)
--   orders         one row per order, with its current stage
--   order_items    the dishes in each order
--   order_events   every change of stage: when, and which staff member made it
--
-- Who can do what
--   Customers (not signed in) can only call place_order and get_order. They cannot read
--   or change the tables, so they never see anyone else's order.
--   Signed-in staff (listed in the staff table) read orders with staff_orders and move
--   them along with set_order_status.

-- ---------------------------------------------------------------- tables

create table if not exists public.menu_items (
  id        text primary key,               -- the data-id on menu.html
  name      text not null,
  price     numeric(10,2) not null check (price >= 0),
  available boolean not null default true   -- false: can't be ordered online
);

create table if not exists public.shop_settings (
  id           int primary key default 1 check (id = 1),  -- one row only
  delivery_fee numeric(10,2) not null default 3.50 check (delivery_fee >= 0)
);
insert into public.shop_settings (id) values (1) on conflict (id) do nothing;

create table if not exists public.staff (
  user_id    uuid primary key references auth.users on delete cascade,
  name       text not null,
  active     boolean not null default true,  -- false: can no longer sign in to orders
  created_at timestamptz not null default now()
);

create table if not exists public.orders (
  id                bigint generated always as identity (start with 1001) primary key,  -- the order number
  token             uuid not null unique default gen_random_uuid(),  -- the private part of the tracking link
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  status            text not null default 'new'
                    check (status in ('new','confirmed','preparing','ready','out_for_delivery','completed','cancelled')),
  fulfilment        text not null check (fulfilment in ('delivery','collection')),
  customer_name     text not null,
  phone             text not null,
  address           text,
  lat               double precision,
  lng               double precision,
  location_accuracy int,                       -- metres
  wanted_time       time,                      -- empty: as soon as possible
  notes             text,
  subtotal          numeric(10,2) not null,
  delivery_fee      numeric(10,2) not null,
  total             numeric(10,2) not null
);
create index if not exists orders_status_idx on public.orders (status);
create index if not exists orders_phone_idx on public.orders (phone, created_at);

create table if not exists public.order_items (
  id         bigint generated always as identity primary key,
  order_id   bigint not null references public.orders on delete cascade,
  item_id    text not null references public.menu_items,
  name       text not null,                   -- as it was when ordered
  unit_price numeric(10,2) not null,          -- as it was when ordered
  qty        int not null check (qty between 1 and 20)
);
create index if not exists order_items_order_idx on public.order_items (order_id);

create table if not exists public.order_events (
  id         bigint generated always as identity primary key,
  order_id   bigint not null references public.orders on delete cascade,
  status     text not null,
  at         timestamptz not null default now(),
  staff_id   uuid references public.staff (user_id) on delete set null,  -- empty: the customer placed it
  staff_name text
);
create index if not exists order_events_order_idx on public.order_events (order_id);

-- ---------------------------------------------------------------- the menu
-- Matches the starting menu in the Django admin (menu/management/commands/load_menu.py); each id
-- is the item's slug there. Until orders move to Django, the order total is worked out here, so a
-- price changed in the admin must be changed here too (Table Editor > menu_items), and a new item
-- needs a row here with its slug as the id before it can be ordered.

insert into public.menu_items (id, name, price) values
  ('scallops',   'Seared Scallops',          16.90),
  ('caprese',    'Caprese Salad',            11.90),
  ('carbonara',  'Spaghetti Carbonara',      15.90),
  ('risotto',    'Truffle Risotto',          19.90),
  ('lasagne',    'Baked Beef Lasagne',       14.90),
  ('salmon',     'Pan-Seared Salmon',        22.90),
  ('ribeye',     'Grilled Rib-Eye Steak',    24.90),
  ('chicken',    'Roast Half Chicken',       18.90),
  ('burger',     'Classic Beef Burger',      12.90),
  ('cake',       'Chocolate Fudge Cake',      8.90),
  ('orange',     'Fresh Orange Juice',        4.50),
  ('lemonade',   'Homemade Lemonade',         3.90),
  ('icedtea',    'Peach Iced Tea',            3.50),
  ('shake',      'Milkshake',                 5.50),
  ('soda',       'Soft Drinks',               2.90),
  ('water',      'Still or Sparkling Water',  3.00),
  ('espresso',   'Espresso',                  2.50),
  ('cappuccino', 'Cappuccino',                3.80),
  ('latte',      'Caffè Latte',               3.80),
  ('chocolate',  'Hot Chocolate',             4.00),
  ('tea',        'Tea',                       2.80)
on conflict (id) do update set name = excluded.name, price = excluded.price;

-- ---------------------------------------------------------------- access rules

alter table public.menu_items    enable row level security;
alter table public.shop_settings enable row level security;
alter table public.staff         enable row level security;
alter table public.orders        enable row level security;
alter table public.order_items   enable row level security;
alter table public.order_events  enable row level security;

-- nobody writes to the tables directly: orders come in through place_order and
-- change through set_order_status, which check everything first
revoke insert, update, delete on public.menu_items, public.shop_settings, public.staff,
  public.orders, public.order_items, public.order_events from anon, authenticated;

create or replace function public.is_staff() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.staff where user_id = auth.uid() and active);
$$;

drop policy if exists "menu is public" on public.menu_items;
create policy "menu is public" on public.menu_items for select to anon, authenticated using (true);
drop policy if exists "settings are public" on public.shop_settings;
create policy "settings are public" on public.shop_settings for select to anon, authenticated using (true);
drop policy if exists "staff see staff" on public.staff;
create policy "staff see staff" on public.staff for select to authenticated using (public.is_staff());
drop policy if exists "staff see orders" on public.orders;
create policy "staff see orders" on public.orders for select to authenticated using (public.is_staff());
drop policy if exists "staff see order items" on public.order_items;
create policy "staff see order items" on public.order_items for select to authenticated using (public.is_staff());
drop policy if exists "staff see order events" on public.order_events;
create policy "staff see order events" on public.order_events for select to authenticated using (public.is_staff());

-- ---------------------------------------------------------------- placing an order (customers)
-- Takes { items: [{id, qty}], how, name, phone, address, lat, lng, acc, time, notes }.
-- Prices come from menu_items, never from the browser. Returns { number, token }.
-- Errors are short codes the menu page turns into a message.

create or replace function public.place_order(p jsonb) returns jsonb
language plpgsql security definer set search_path = '' as $$
declare
  v_how     text := p->>'how';
  v_name    text := btrim(coalesce(p->>'name', ''));
  v_phone   text := btrim(coalesce(p->>'phone', ''));
  v_address text := nullif(btrim(coalesce(p->>'address', '')), '');
  v_notes   text := nullif(btrim(coalesce(p->>'notes', '')), '');
  v_time    time;
  v_lat     double precision;
  v_lng     double precision;
  v_acc     int;
  v_fee     numeric(10,2) := 0;
  v_sub     numeric(10,2) := 0;
  v_id      bigint;
  v_token   uuid;
  v_line    record;
  v_menu    public.menu_items;
begin
  if jsonb_typeof(p) is distinct from 'object' then raise exception 'bad_request'; end if;
  if v_how is null or v_how not in ('delivery', 'collection') then raise exception 'bad_request'; end if;
  if v_name = '' then raise exception 'missing_name'; end if;
  if length(regexp_replace(v_phone, '[^0-9]', '', 'g')) < 5 then raise exception 'missing_phone'; end if;  -- at least 5 digits
  if length(v_name) > 80 or length(v_phone) > 30 or length(coalesce(v_address, '')) > 300 or length(coalesce(v_notes, '')) > 500 then
    raise exception 'too_long';
  end if;

  -- location from 'Use my current location', if shared
  if jsonb_typeof(p->'lat') = 'number' and jsonb_typeof(p->'lng') = 'number' and jsonb_typeof(p->'acc') = 'number' then
    v_lat := (p->>'lat')::double precision; v_lng := (p->>'lng')::double precision; v_acc := round((p->>'acc')::numeric);
    if v_lat not between -90 and 90 or v_lng not between -180 and 180 or v_acc < 0 then
      v_lat := null; v_lng := null; v_acc := null;
    end if;
  end if;

  if v_how = 'delivery' then
    -- an address, or a location exact enough to find on its own (the menu page asks the same)
    if v_address is null and not (v_lat is not null and v_acc <= 100) then raise exception 'missing_address'; end if;
    select delivery_fee into v_fee from public.shop_settings where id = 1;
  else
    v_address := null; v_lat := null; v_lng := null; v_acc := null;
  end if;

  if coalesce(p->>'time', '') ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$' then v_time := (p->>'time')::time; end if;

  if jsonb_typeof(p->'items') is distinct from 'array' or jsonb_array_length(p->'items') not between 1 and 30 then
    raise exception 'no_items';
  end if;

  -- a few orders a phone number can place in 10 minutes, to stop accidental repeats and spam
  if (select count(*) from public.orders where phone = v_phone and created_at > now() - interval '10 minutes') >= 3 then
    raise exception 'too_many_orders';
  end if;

  insert into public.orders (fulfilment, customer_name, phone, address, lat, lng, location_accuracy, wanted_time, notes, subtotal, delivery_fee, total)
  values (v_how, v_name, v_phone, v_address, v_lat, v_lng, v_acc, v_time, v_notes, 0, v_fee, 0)
  returning id, token into v_id, v_token;

  for v_line in
    select it->>'id' as item_id, sum((it->>'qty')::int) as qty
    from jsonb_array_elements(p->'items') with ordinality as l(it, n)
    where coalesce(it->>'qty', '') ~ '^[0-9]{1,2}$'
    group by 1
    order by min(n)  -- keep the order the customer added them in
  loop
    select * into v_menu from public.menu_items where id = v_line.item_id;
    if not found or not v_menu.available then raise exception 'unknown_item'; end if;
    if v_line.qty not between 1 and 20 then raise exception 'bad_quantity'; end if;
    insert into public.order_items (order_id, item_id, name, unit_price, qty) values (v_id, v_menu.id, v_menu.name, v_menu.price, v_line.qty);
    v_sub := v_sub + v_menu.price * v_line.qty;
  end loop;
  if v_sub = 0 then raise exception 'no_items'; end if;

  update public.orders set subtotal = v_sub, total = v_sub + v_fee where id = v_id;
  insert into public.order_events (order_id, status) values (v_id, 'new');

  return jsonb_build_object('number', v_id, 'token', v_token);
end $$;

-- ---------------------------------------------------------------- tracking an order (customers)
-- The tracking link carries the order's token, which can't be guessed. Returns null for an unknown token.

create or replace function public.get_order(p_token uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object(
    'number', o.id, 'status', o.status, 'how', o.fulfilment, 'name', o.customer_name,
    'address', o.address, 'has_location', o.lat is not null, 'time', to_char(o.wanted_time, 'HH24:MI'),
    'created_at', o.created_at, 'updated_at', o.updated_at,
    'subtotal', o.subtotal, 'delivery_fee', o.delivery_fee, 'total', o.total,
    'items',  (select jsonb_agg(jsonb_build_object('name', i.name, 'qty', i.qty, 'price', i.unit_price) order by i.id) from public.order_items i where i.order_id = o.id),
    'events', (select jsonb_agg(jsonb_build_object('status', e.status, 'at', e.at) order by e.id) from public.order_events e where e.order_id = o.id)
  )
  from public.orders o where o.token = p_token;
$$;

-- Finding an order without its link (Track Order): the order number and the phone number it
-- was placed with must both match. Phone numbers are compared by their last 9 digits, so
-- "024 123 4567" and "+233 24 123 4567" match. Only orders from the last 7 days.
-- Returns the order's token (which opens it with get_order), or null.

create or replace function public.find_order(p_number bigint, p_phone text) returns uuid
language sql stable security definer set search_path = '' as $$
  select o.token from public.orders o
  where o.id = p_number
    and o.created_at > now() - interval '7 days'
    and length(regexp_replace(coalesce(p_phone, ''), '[^0-9]', '', 'g')) >= 7
    and right(regexp_replace(o.phone, '[^0-9]', '', 'g'), 9) = right(regexp_replace(p_phone, '[^0-9]', '', 'g'), 9);
$$;

-- ---------------------------------------------------------------- the staff page

-- Orders still in progress, plus those finished since p_since (the start of today on the staff page).
create or replace function public.staff_orders(p_since timestamptz) returns jsonb
language plpgsql stable security definer set search_path = '' as $$
begin
  if not public.is_staff() then raise exception 'not_staff'; end if;
  return coalesce((
    select jsonb_agg(to_jsonb(x) order by x.id) from (
      select o.id, o.status, o.fulfilment, o.created_at, o.updated_at, o.customer_name, o.phone, o.address,
             o.lat, o.lng, o.location_accuracy, to_char(o.wanted_time, 'HH24:MI') as wanted_time, o.notes,
             o.subtotal, o.delivery_fee, o.total,
             (select jsonb_agg(jsonb_build_object('name', i.name, 'qty', i.qty, 'price', i.unit_price) order by i.id)
                from public.order_items i where i.order_id = o.id) as items,
             (select jsonb_agg(jsonb_build_object('status', e.status, 'at', e.at, 'by', e.staff_name) order by e.id)
                from public.order_events e where e.order_id = o.id) as events
      from public.orders o
      where o.status not in ('completed', 'cancelled') or o.updated_at >= p_since
    ) x), '[]'::jsonb);
end $$;

-- The signed-in staff member's name, or null when they aren't (or are no longer) staff.
create or replace function public.staff_me() returns text
language sql stable security definer set search_path = '' as $$
  select name from public.staff where user_id = auth.uid() and active;
$$;

-- Move an order to another stage. Every change is logged in order_events with who made it.
create or replace function public.set_order_status(p_order bigint, p_status text) returns void
language plpgsql security definer set search_path = '' as $$
declare
  v_staff public.staff;
  v_order public.orders;
begin
  select * into v_staff from public.staff where user_id = auth.uid() and active;
  if not found then raise exception 'not_staff'; end if;
  if p_status not in ('new','confirmed','preparing','ready','out_for_delivery','completed','cancelled') then raise exception 'bad_status'; end if;
  select * into v_order from public.orders where id = p_order for update;
  if not found then raise exception 'no_order'; end if;
  if p_status = 'out_for_delivery' and v_order.fulfilment <> 'delivery' then raise exception 'bad_status'; end if;
  if v_order.status = p_status then return; end if;  -- someone else got there first
  update public.orders set status = p_status, updated_at = now() where id = p_order;
  insert into public.order_events (order_id, status, staff_id, staff_name) values (p_order, p_status, v_staff.user_id, v_staff.name);
end $$;

revoke execute on function public.is_staff(), public.place_order(jsonb), public.get_order(uuid), public.find_order(bigint, text),
  public.staff_orders(timestamptz), public.staff_me(), public.set_order_status(bigint, text) from public, anon;
grant execute on function public.place_order(jsonb), public.get_order(uuid), public.find_order(bigint, text) to anon, authenticated;
grant execute on function public.is_staff(), public.staff_orders(timestamptz), public.staff_me(),
  public.set_order_status(bigint, text) to authenticated;

-- ---------------------------------------------------------------- live updates
-- The staff page listens for new and changed orders (only staff receive them, by the rules above).

do $$ begin
  if not exists (select 1 from pg_publication_tables where pubname = 'supabase_realtime' and schemaname = 'public' and tablename = 'orders') then
    alter publication supabase_realtime add table public.orders;
  end if;
end $$;

-- ---------------------------------------------------------------- adding a staff member
-- 1. Authentication > Users > Add user > Create new user: their email and a password,
--    with "Auto Confirm User" ticked.
-- 2. Then run this here, with their name and that email:
--
--    insert into public.staff (user_id, name)
--    select id, 'Ama' from auth.users where email = 'ama@example.com';
--
-- To remove someone's access: update public.staff set active = false where name = 'Ama';
