-- 001_audit_log.sql — سجل تدقيق آمن لكل تغيير إشارة (idempotent)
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

-- لا تملك سياسات للـ anon/authenticated: الافتراض رفض، وservice_role يلتزم بالعمليات.
alter table audit_log enable row level security;