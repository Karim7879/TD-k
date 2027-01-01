-- ============ USERS ============
create table if not exists users (
  id bigserial primary key,
  telegram_id text unique not null,
  username text,
  is_owner boolean default false,
  trial_ends_at timestamptz default (now() + interval '7 days'),
  created_at timestamptz default now()
);
create index if not exists idx_users_tg on users(telegram_id);

-- ============ PLANS ============
create table if not exists plans (
  id bigserial primary key,
  name text not null,
  price_usdt numeric(10,2),
  duration_days integer,
  active boolean default true
);
insert into plans (name, price_usdt, duration_days) values
  ('شهري', 15, 30), ('ربع سنوي', 40, 90), ('سنوي', 130, 365)
on conflict do nothing;

-- ============ SUBSCRIPTIONS ============
create table if not exists subscriptions (
  id bigserial primary key,
  user_id bigint references users(id),
  plan_id bigint references plans(id),
  ends_at timestamptz not null,
  status text default 'active',
  created_at timestamptz default now()
);

-- ============ PAYMENT REQUESTS ============
create table if not exists payment_requests (
  id bigserial primary key,
  user_id bigint references users(id),
  plan_id bigint references plans(id),
  amount_usdt numeric(10,2),
  tx_hash text,
  method text default 'usdt_trc20',
  status text default 'pending',
  reviewed_by bigint references users(id),
  created_at timestamptz default now()
);
alter table payment_requests
  add column if not exists method text default 'usdt_trc20';

-- ============ SIGNALS ============
create table if not exists signals (
  id bigserial primary key,
  symbol text default 'XAUUSD',
  direction text not null,
  entry numeric(10,2) not null,
  stop_loss numeric(10,2) not null,
  take_profit_1 numeric(10,2) not null,
  take_profit_2 numeric(10,2) not null,
  confidence numeric(5,2),
  engines jsonb,
  engine_summary text,
  smc_data jsonb,
  market_regime text,
  session text,
  state text default 'open',
  state_changed_at timestamptz default now(),
  closed_at timestamptz,
  final_pnl_pct numeric(6,2),
  created_at timestamptz default now()
);
create index if not exists idx_signals_state on signals(state);
create index if not exists idx_signals_created on signals(created_at desc);

-- ============ SIGNAL EVENTS ============
create table if not exists signal_events (
  id bigserial primary key,
  signal_id bigint references signals(id) on delete cascade,
  event_type text not null,
  price numeric(10,2),
  note text,
  created_at timestamptz default now()
);
create index if not exists idx_events_signal on signal_events(signal_id);

-- ============ SYSTEM META ============
create table if not exists system_meta (
  key text primary key,
  value text,
  updated_at timestamptz default now()
);

-- ============ BACKTEST RESULTS ============
create table if not exists backtest_runs (
  id bigserial primary key,
  period_start timestamptz,
  period_end timestamptz,
  total_signals integer,
  wins integer,
  losses integer,
  expired integer,
  win_rate numeric(5,2),
  avg_pnl_pct numeric(8,2),
  max_drawdown_pct numeric(8,2),
  profit_factor numeric(8,2),
  details jsonb,
  created_at timestamptz default now()
);

-- ============ ENABLE RLS ON ALL TABLES ============
alter table users             enable row level security;
alter table plans             enable row level security;
alter table subscriptions     enable row level security;
alter table payment_requests  enable row level security;
alter table signals           enable row level security;
alter table signal_events     enable row level security;
alter table system_meta       enable row level security;
alter table backtest_runs     enable row level security;

-- ============ RLS POLICIES (قراءة عامة للجداول العامة فقط) ============

drop policy if exists "signals_read" on signals;
create policy "signals_read" on signals
  for select using (true);

drop policy if exists "events_read" on signal_events;
create policy "events_read" on signal_events
  for select using (true);

drop policy if exists "backtest_read" on backtest_runs;
create policy "backtest_read" on backtest_runs
  for select using (true);

-- ============ جدول plans: قراءة عامة (لدعم صفحة الأسعار لاحقًا) ============
drop policy if exists "plans_read" on plans;
create policy "plans_read" on plans
  for select using (true);
