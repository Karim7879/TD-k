-- 003_job_locks.sql — قفل جلسة لمنع تداخل المهام (idempotent)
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