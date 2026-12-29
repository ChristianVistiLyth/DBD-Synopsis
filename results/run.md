# Resultater

Skrevet af `experiments.py`. PostgreSQL 17.11.

| Forsøg | Startlager | Ordrer | Slutlager | Oversalg | Ventede på lås | Fejl og retry |
|---|---|---|---|---|---|---|
| Problemet: læs, og skriv en fast værdi | 1 | 2 | 0 | Ja | Nej | ingen |
| Løsning 1: betinget opdatering | 1 | 1 | 0 | Nej | Ja | ingen, udsolgt |
| Løsning 2: SELECT ... FOR UPDATE | 1 | 1 | 0 | Nej | Ja | ingen, udsolgt |
| Løsning 3: optimistisk versionstjek | 1 | 1 | 0 | Nej | Ja | læs igen, udsolgt |
| Kontrol A. Optimistisk, to på lager | 2 | 2 | 0 | Nej | Nej | 1 retry, lykkes |
| Kontrol B. To varer, modsat rækkefølge | 5 / 5 | 2 | 3 / 3 | Nej | Ja | 40P01, 1 retry, lykkes |
| Kontrol C. To varer, fast rækkefølge | 5 / 5 | 2 | 3 / 3 | Nej | Ja | ingen |

## Problemet: læs, og skriv en fast værdi

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  SELECT stock FROM products WHERE id = 1
A  -> [(1,)]
B  SELECT stock FROM products WHERE id = 1
B  -> [(1,)]
A  UPDATE products SET stock = 0 WHERE id = 1
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
A  COMMIT
B  UPDATE products SET stock = 0 WHERE id = 1
B  INSERT INTO orders (customer) VALUES ('B') RETURNING id
B  -> [(2,)]
B  INSERT INTO order_lines VALUES (2, 1, 1)
B  COMMIT
```

## Løsning 1: betinget opdatering

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
A  -> [(0,)]
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
B  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
B  ... venter på lås
A  COMMIT
B  -> 0 rækker
B  ROLLBACK
```

## Løsning 2: SELECT ... FOR UPDATE

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  SELECT stock FROM products WHERE id = 1 FOR UPDATE
A  -> [(1,)]
B  SELECT stock FROM products WHERE id = 1 FOR UPDATE
B  ... venter på lås
A  UPDATE products SET stock = stock - 1 WHERE id = 1
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
A  COMMIT
B  -> [(0,)]
B  ROLLBACK
```

## Løsning 3: optimistisk versionstjek

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  SELECT stock, version FROM products WHERE id = 1
A  -> [(1, 1)]
B  SELECT stock, version FROM products WHERE id = 1
B  -> [(1, 1)]
A  UPDATE products SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = 1 AND stock > 0 RETURNING stock, version
A  -> [(0, 2)]
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
B  UPDATE products SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = 1 AND stock > 0 RETURNING stock, version
B  ... venter på lås
A  COMMIT
B  -> 0 rækker
B  ROLLBACK
B  SELECT stock, version FROM products WHERE id = 1
B  -> [(0, 2)]
```

## Kontrol A. Optimistisk, to på lager

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  SELECT stock, version FROM products WHERE id = 1
A  -> [(2, 1)]
B  SELECT stock, version FROM products WHERE id = 1
B  -> [(2, 1)]
A  UPDATE products SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = 1 AND stock > 0 RETURNING stock, version
A  -> [(1, 2)]
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
A  COMMIT
B  UPDATE products SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = 1 AND stock > 0 RETURNING stock, version
B  -> 0 rækker
B  ROLLBACK
B  BEGIN ISOLATION LEVEL READ COMMITTED
B  SELECT stock, version FROM products WHERE id = 1
B  -> [(1, 2)]
B  UPDATE products SET stock = stock - 1, version = version + 1 WHERE id = 1 AND version = 2 AND stock > 0 RETURNING stock, version
B  -> [(0, 3)]
B  INSERT INTO orders (customer) VALUES ('B') RETURNING id
B  -> [(2,)]
B  INSERT INTO order_lines VALUES (2, 1, 1)
B  COMMIT
```

## Kontrol B. To varer, modsat rækkefølge

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
A  -> [(4,)]
B  UPDATE products SET stock = stock - 1 WHERE id = 2 AND stock > 0 RETURNING stock
B  -> [(4,)]
A  UPDATE products SET stock = stock - 1 WHERE id = 2 AND stock > 0 RETURNING stock
A  ... venter på lås
B  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
A  -> FEJL 40P01: deadlock detected
A  ROLLBACK
B  -> [(4,)]
B  INSERT INTO orders (customer) VALUES ('B') RETURNING id
B  -> [(1,)]
B  INSERT INTO order_lines VALUES (1, 1, 1)
B  INSERT INTO order_lines VALUES (1, 2, 1)
B  COMMIT
A  BEGIN ISOLATION LEVEL READ COMMITTED
A  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
A  -> [(3,)]
A  UPDATE products SET stock = stock - 1 WHERE id = 2 AND stock > 0 RETURNING stock
A  -> [(3,)]
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(2,)]
A  INSERT INTO order_lines VALUES (2, 1, 1)
A  INSERT INTO order_lines VALUES (2, 2, 1)
A  COMMIT
```

## Kontrol C. To varer, fast rækkefølge

```text
A  BEGIN ISOLATION LEVEL READ COMMITTED
B  BEGIN ISOLATION LEVEL READ COMMITTED
A  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
A  -> [(4,)]
B  UPDATE products SET stock = stock - 1 WHERE id = 1 AND stock > 0 RETURNING stock
B  ... venter på lås
A  UPDATE products SET stock = stock - 1 WHERE id = 2 AND stock > 0 RETURNING stock
A  -> [(4,)]
A  INSERT INTO orders (customer) VALUES ('A') RETURNING id
A  -> [(1,)]
A  INSERT INTO order_lines VALUES (1, 1, 1)
A  INSERT INTO order_lines VALUES (1, 2, 1)
A  COMMIT
B  -> [(3,)]
B  UPDATE products SET stock = stock - 1 WHERE id = 2 AND stock > 0 RETURNING stock
B  -> [(3,)]
B  INSERT INTO orders (customer) VALUES ('B') RETURNING id
B  -> [(2,)]
B  INSERT INTO order_lines VALUES (2, 1, 1)
B  INSERT INTO order_lines VALUES (2, 2, 1)
B  COMMIT
```
