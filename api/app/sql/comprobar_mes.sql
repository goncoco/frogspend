-- Criterio 7 de la spec (§12): las cifras del Inicio de un periodo, calculadas a mano y
-- sin el código de la API, para comprobar que coinciden con lo que enseña la app.
-- Solo agregados: nunca filas ni movimientos.
--
--   psql -v desde=2026-11-01 -v hasta=2026-11-30 < comprobar_mes.sql   (o bin/comprobar-mes 2026-11)
--
-- Gasto = mi parte + invitado + pagó por mí + perdonado − me invita − devoluciones.
-- Ajustar cuentas, pagos de o a personas y Movimientos no cuentan. Solo lo clasificado.
with mov as (
    select t.id, t.type, t.status, t.is_exceptional, t.is_refund
    from transactions t
    where t.booked_at between :'desde'::date and :'hasta'::date
),
asig as (
    select m.type, m.status, m.is_exceptional, m.is_refund, a.kind, a.amount
    from mov m join allocations a on a.transaction_id = m.id
    where m.status = 'classified'
),
gastos as (
    select
        coalesce(-sum(amount) filter (where type = 'expense' and kind in ('mine', 'invited') and not is_exceptional), 0) as normal,
        coalesce(-sum(amount) filter (where type = 'expense' and kind in ('mine', 'invited') and is_exceptional), 0) as excepcional,
        coalesce(-sum(amount) filter (where type = 'income' and is_refund and kind = 'mine'), 0) as devoluciones,
        coalesce(sum(amount) filter (where type = 'income' and not is_refund and kind = 'mine'), 0) as ingresos
    from asig
),
entradas as (
    select coalesce(-sum(amount), 0) as importe
    from person_entries
    where date between :'desde'::date and :'hasta'::date
      and kind in ('paid_for_me', 'forgiven', 'treated')
),
cifras as (
    select
        g.normal + g.devoluciones + e.importe as gasto_normal,
        g.excepcional,
        g.ingresos,
        (select count(*) from mov where status = 'pending') as pendientes
    from gastos g, entradas e
)
select 'gasto_normal' as cifra, gasto_normal::text as valor from cifras
union all select 'excepcional', excepcional::text from cifras
union all select 'ingresos', ingresos::text from cifras
union all select 'ahorro', (ingresos - gasto_normal - excepcional)::text from cifras
union all select 'pendientes', pendientes::text from cifras;
