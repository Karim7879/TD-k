-- 002_signal_integrity.sql — إلغاء التكرار الحالي ثم فهارس تمنعه مستقبلاً (idempotent)
-- 1) الإشارات المفتوحة المكررة بنفس الرمز/الاتجاه/الدخول تُلغى (الأحدث يبقى؟ نقوم بإبقاء الأقدم).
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

-- 2) أحداث مكررة لكل إشارة/نوع: نبقى بالأقدم.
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