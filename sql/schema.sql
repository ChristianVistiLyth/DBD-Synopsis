-- Nulstiller databasen. Køres før hvert forsøg.
DROP TABLE IF EXISTS order_lines, orders, products;

CREATE TABLE products (
    id      integer PRIMARY KEY,
    name    text    NOT NULL,
    stock   integer NOT NULL CHECK (stock >= 0),
    version integer NOT NULL DEFAULT 1
);

CREATE TABLE orders (
    id       integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer text NOT NULL
);

CREATE TABLE order_lines (
    order_id   integer NOT NULL REFERENCES orders (id),
    product_id integer NOT NULL REFERENCES products (id),
    quantity   integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (order_id, product_id)
);
