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

-- ============ سجل التدقيق ============
create table if not exists audit_log (
  id bigserial primary key,
  actor text default 'system',
  action text not null,
  entity text,
  entity_id bigint,
  details jsonb,
  created_at timestamptz default now()
);
create index if not exists idx_audit_created on audit_log(created_at desc);
create index if not exists idx_audit_entity on audit_log(entity, entity_id);

create or replace function log_signal_change()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into audit_log(actor, action, entity, entity_id, details)
  values (
    coalesce(current_setting('request.jwt.claim.sub', true), 'system'),
    case when tg_op = 'INSERT' then 'signal.created' else 'signal.' || lower(new.state) end,
    'signals',
    coalesce(new.id, old.id),
    jsonb_build_object(
      'old_state', case when tg_op = 'UPDATE' then old.state end,
      'new_state', new.state,
      'symbol', new.symbol,
      'direction', new.direction,
      'entry', new.entry
    )
  );
  return coalesce(new, old);
end;
$$;

drop trigger if exists trg_log_signal_changes on signals;
create trigger trg_log_signal_changes
after insert or update on signals
for each row execute function log_signal_change();

-- ============ سلامة الإشارات: إلغاء التكرار الحالي ثم منعه مستقبلاً ============
with ranked as (
  select id,
         row_number() over (
           partition by symbol, direction, entry
           order by created_at, id
         ) as rn
  from signals
  where state in ('open', 'tp1_hit')
)
update signals s
set state = 'cancelled', closed_at = now(), final_pnl_pct = 0
from ranked r
where s.id = r.id and r.rn > 1;

delete from signal_events a
using signal_events b
where a.signal_id = b.signal_id
  and a.event_type = b.event_type
  and a.id > b.id;

create unique index if not exists uq_signal_events_state
  on signal_events(signal_id, event_type);
create unique index if not exists uq_signals_open_slot
  on signals(symbol, direction, entry)
  where state in ('open', 'tp1_hit');
create index if not exists idx_signals_symbol_state on signals(symbol, state);
create index if not exists idx_signals_closed_at
  on signals(closed_at desc) where closed_at is not null;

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
alter table audit_log         enable row level security;

-- ============ الصلاحيات ============
-- لا توجد سياسات للـ anon/authenticated على جداول العمليات: الافتراض رفض.
-- التطبيق يستخدم SUPABASE_SERVICE_KEY (service_role) من Secrets/ENV فقط.
-- اقرأ/اكتب عبر db.py أو بوابة Supabase-Service، لا عبر مفتاح anon.
drop policy if exists "signals_read" on signals;
drop policy if exists "events_read" on signal_events;
drop policy if exists "backtest_read" on backtest_runs;
drop policy if exists "plans_read" on plans;

-- ============ أقفال المهام ============
create table if not exists job_locks (
  job_key text primary key,
  owner text,
  expires_at timestamptz not null
);
create index if not exists idx_job_locks_expiry on job_locks(expires_at);

create or replace function try_job_lock(
  p_key text,
  p_owner text,
  p_ttl_seconds integer default 3600
)
returns boolean
language plpgsql
security definer
set search_path = public
as $$
begin
  if pg_try_advisory_lock(hashtext(p_key)::bigint) then
    insert into job_locks(job_key, owner, expires_at)
    values (p_key, p_owner, now() + make_interval(secs => greatest(p_ttl_seconds, 1)))
    on conflict (job_key) do update
      set owner = excluded.owner, expires_at = excluded.expires_at;
    return true;
  end if;
  return false;
end;
$$;

revoke all on function try_job_lock(text, text, integer) from public;
grant execute on function try_job_lock(text, text, integer) to service_role;
