-- rebuilt on every seed, so column changes always apply
DROP TABLE IF EXISTS price_index;

CREATE TABLE price_index (
    segment TEXT NOT NULL,
    month TEXT NOT NULL,
    nominal_index REAL NOT NULL,
    real_index REAL,              -- empty if there is no inflation figure yet
    n_listings INTEGER,           -- empty if the count is not known
    low_sample INTEGER NOT NULL DEFAULT 0,
    is_sample INTEGER NOT NULL DEFAULT 0,  -- 1 = made up row, not real data
    PRIMARY KEY (segment, month)
);
