CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    country TEXT NOT NULL,
    order_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('paid', 'cancelled', 'pending'))
);

CREATE TABLE order_items (
    item_id INTEGER PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    product TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_cents INTEGER NOT NULL CHECK (unit_price_cents >= 0),
    refund_cents INTEGER NOT NULL CHECK (refund_cents >= 0)
);
