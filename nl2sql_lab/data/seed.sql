INSERT INTO orders VALUES
('O1', 'Nigeria', '2026-11-02', 'paid'),
('O2', 'Kenya', '2026-11-03', 'paid'),
('O3', 'Nigeria', '2026-11-10', 'cancelled'),
('O4', 'Nigeria', '2026-11-20', 'paid'),
('O5', 'Kenya', '2026-12-01', 'paid'),
('O6', 'Ghana', '2026-11-21', 'pending'),
('O7', 'Ghana', '2026-11-25', 'paid'),
('O8', 'Kenya', '2026-11-18', 'paid');

INSERT INTO order_items VALUES
(1, 'O1', 'Phone A', 2, 100000, 10000),
(2, 'O2', 'Phone B', 1, 80000, 0),
(3, 'O3', 'Phone A', 5, 100000, 0),
(4, 'O4', 'Phone B', 1, 80000, 80000),
(5, 'O5', 'Phone A', 1, 100000, 0),
(6, 'O6', 'Phone B', 2, 80000, 0),
(7, 'O7', 'Phone B', 3, 80000, 0),
(8, 'O8', 'Phone A', 1, 100000, 0),
(9, 'O8', 'Phone B', 1, 80000, 0);
