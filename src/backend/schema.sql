CREATE TABLE IF NOT EXISTS price_index (
    segment TEXT NOT NULL,
    month TEXT NOT NULL,
    nominal_index REAL NOT NULL,
    real_index REAL NOT NULL,
    n_listings INTEGER NOT NULL,
    low_sample INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (segment, month)
);