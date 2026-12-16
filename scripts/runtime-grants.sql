grant usage on schema restaurant to restaurant_api;
grant select on all tables in schema restaurant to restaurant_api;
grant usage,select on all sequences in schema restaurant to restaurant_api;
grant insert on restaurant.order_lines,restaurant.order_rounds,restaurant.order_events,restaurant.adjustments,restaurant.payments,restaurant.receipts,restaurant.guest_orders to restaurant_api;
grant insert,update on restaurant.staff_sessions,restaurant.guest_sessions,restaurant.command_results,restaurant.kitchen_tickets,restaurant.kitchen_notices,restaurant.table_visits,restaurant.orders,restaurant.menu_categories,restaurant.menu_items,restaurant.menu_options,restaurant.dining_tables to restaurant_api;
grant update on restaurant.service_counters,restaurant.restaurant_settings to restaurant_api;
grant insert,update,delete on restaurant.attempts to restaurant_api;
