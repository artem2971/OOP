CREATE TABLE carriers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    area TEXT NOT NULL UNIQUE
);

CREATE TABLE clients (
    id INTEGER PRIMARY KEY,
    fio TEXT NOT NULL CHECK (length(trim(fio)) > 0),
    address TEXT NOT NULL,
    carrier_id INTEGER NOT NULL REFERENCES carriers(id),
    UNIQUE (fio, address)
);

CREATE TABLE publications (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('Газета', 'Журнал')),
    received INTEGER NOT NULL CHECK (received >= 0)
);

CREATE TABLE subscriptions (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    publication_id INTEGER NOT NULL REFERENCES publications(id),
    copies INTEGER NOT NULL CHECK (copies > 0),
    UNIQUE (client_id, publication_id)
);
