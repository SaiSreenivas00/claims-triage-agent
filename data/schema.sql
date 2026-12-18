-- Synthetic policy data. All names and numbers are fictional.

CREATE TABLE policies (
    policy_id    TEXT PRIMARY KEY,
    holder_name  TEXT NOT NULL,
    cover_type   TEXT NOT NULL CHECK (cover_type IN ('home', 'motor', 'travel')),
    start_date   TEXT NOT NULL,
    end_date     TEXT NOT NULL,
    cover_limit  REAL NOT NULL,
    excess       REAL NOT NULL
);

CREATE TABLE claims_history (
    claim_id      TEXT PRIMARY KEY,
    policy_id     TEXT NOT NULL REFERENCES policies (policy_id),
    incident_date TEXT NOT NULL,
    amount        REAL NOT NULL,
    outcome       TEXT NOT NULL
);

INSERT INTO policies VALUES
    ('POL-2001', 'Amelia Hart',    'home',   '2025-06-01', '2026-05-31', 25000, 250),
    ('POL-2002', 'Daniel Okafor',  'motor',  '2025-09-15', '2026-09-14', 15000, 500),
    ('POL-2003', 'Priya Nair',     'travel', '2026-01-10', '2026-12-31',  5000, 100),
    ('POL-2004', 'Tom Griffiths',  'home',   '2026-02-20', '2027-02-19', 20000, 250),
    ('POL-2005', 'Sofia Rossi',    'motor',  '2024-04-01', '2025-03-31', 12000, 400),
    ('POL-2006', 'Liam Byrne',     'home',   '2025-11-01', '2026-10-31', 10000, 250),
    ('POL-2007', 'Grace Wong',     'travel', '2026-03-01', '2027-02-28',  3000,  75),
    ('POL-2008', 'Ethan Hughes',   'motor',  '2025-07-01', '2026-06-30', 12000, 400);

INSERT INTO claims_history VALUES
    ('CLM-0901', 'POL-2006', '2025-12-10',  800, 'paid'),
    ('CLM-0902', 'POL-2006', '2026-03-22', 1500, 'paid'),
    ('CLM-0903', 'POL-2002', '2024-11-02', 2200, 'paid');
