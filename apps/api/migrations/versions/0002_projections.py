"""Common bill and kitchen projections for order detail, occupancy and the dashboard."""

from alembic import op

revision = "0002_projections"
down_revision = "0001_service"


def upgrade():
    op.execute("""create function restaurant.line_tax(basis bigint, rate integer)
        returns bigint language sql immutable strict parallel safe
        as 'select floor((basis::numeric * rate + 5000) / 10000)::bigint'""")
    op.execute("""create view restaurant.priced_lines as
        with changes as (
          select line_id, sum(quantity) filter(where kind='void') as voided,
              sum(case when kind='offset' then -amount when kind in ('discount','comp') then amount else 0 end) as discount
          from restaurant.adjustments where line_id is not null group by line_id
        ), remaining as (
          select l.*, (l.quantity-coalesce(a.voided,0))::int as remaining,
                coalesce(a.discount,0)::bigint as discount
          from restaurant.order_lines l left join changes a on a.line_id=l.id
        )
        select l.*, l.remaining*l.unit_net_minor as basis,
             restaurant.line_tax(l.remaining*l.unit_net_minor-l.discount,l.rate) as tax
        from remaining l""")
    op.execute("""create view restaurant.order_bills as
        with food as (
          select r.order_id,sum(l.basis)::bigint as subtotal,sum(l.discount)::bigint as discounts,
              sum(l.tax)::bigint as taxes,sum((l.quantity-l.remaining)*l.unit_net_minor)::bigint as voided
          from restaurant.order_rounds r join restaurant.priced_lines l on l.round_id=r.id group by r.order_id
        ), charges as (
          select order_id,sum(amount)::bigint as amount,sum(restaurant.line_tax(amount,rate))::bigint as taxes
          from restaurant.adjustments where kind='charge' group by order_id
        ), bill as (
          select o.id, o.policy->>'currency' as currency,(o.policy->>'scale')::int as scale,
              o.billing_state,o.stage,coalesce(f.subtotal,0) as subtotal_minor,coalesce(f.voided,0) as voided_minor,
              coalesce(f.discounts,0) as discount_minor,coalesce(ch.amount,0) as charge_minor,
              coalesce(f.taxes,0)+coalesce(ch.taxes,0) as tax_minor
          from restaurant.orders o left join food f on f.order_id=o.id left join charges ch on ch.order_id=o.id
        ), totals as (
          select *,subtotal_minor-discount_minor+charge_minor+tax_minor as total_minor from bill
        )
        select id as order_id,currency,scale,subtotal_minor,voided_minor,discount_minor,charge_minor,tax_minor,total_minor,
            case when billing_state='paid' or stage='cancelled' then 0 else total_minor end as balance_minor
        from totals""")
    op.execute("""create view restaurant.order_summary as
        with kitchen as (
          select r.order_id, count(*) filter(where t.state in ('queued','preparing','ready')) as outstanding,
              min(t.released_at) filter(where t.state in ('queued','preparing','ready')) as oldest,
              bool_or(t.state='preparing') as preparing,bool_or(t.state='queued') as queued,
              bool_or(t.state='ready') as ready,bool_or(t.state='fulfilled') as fulfilled
          from restaurant.order_rounds r join restaurant.kitchen_tickets t on t.round_id=r.id group by r.order_id
        )
        select o.id,concat(case when o.mode='pickup' then 'P-' else 'D-' end,o.order_no) as order_number,
            o.name,o.mode,o.stage,o.billing_state,o.version,o.created_at,o.visit_id,d.label as "table",
            to_jsonb(b)-'order_id' as bill, coalesce(k.outstanding,0) as outstanding,k.oldest,
            case when o.stage='cancel_pending' then 'Cancellation pending' when o.stage='cancelled' then 'Cancelled'
              when k.preparing then 'Preparing' when k.queued then 'In queue' when k.ready then 'Ready'
              when k.fulfilled then case when o.mode='pickup' then 'Collected' else 'Served' end
              when o.stage='waiting' then 'Waiting for seating' else 'Awaiting first order' end as summary
        from restaurant.orders o join restaurant.order_bills b on b.order_id=o.id
        left join kitchen k on k.order_id=o.id left join restaurant.table_visits v on v.id=o.visit_id
        left join restaurant.dining_tables d on d.id=v.table_id""")


def downgrade():
    for view in ("order_summary", "order_bills", "priced_lines"):
        op.execute("drop view restaurant." + view)
    op.execute("drop function restaurant.line_tax(bigint,integer)")
