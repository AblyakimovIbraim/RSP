BEGIN;

CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text NOT NULL UNIQUE CHECK (email <> '' AND email = lower(btrim(email))),
    password_hash text NOT NULL,
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    role text NOT NULL CHECK (role IN ('guest', 'host'))
);

CREATE TABLE property_types (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (btrim(name) <> '')
);

CREATE TABLE properties (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    host_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    property_type_id bigint NOT NULL REFERENCES property_types(id) ON DELETE RESTRICT,
    title text NOT NULL CHECK (btrim(title) <> ''),
    city text NOT NULL CHECK (btrim(city) <> ''),
    address text NOT NULL CHECK (btrim(address) <> ''),
    max_guests integer NOT NULL CHECK (max_guests > 0),
    base_nightly_price numeric(12,2) NOT NULL
        CHECK (base_nightly_price > 0 AND base_nightly_price <> 'NaN'::numeric),
    weekend_markup_percent numeric(5,2) NOT NULL
        CHECK (weekend_markup_percent >= 0 AND weekend_markup_percent <> 'NaN'::numeric),
    is_active boolean NOT NULL
);

CREATE TABLE bookings (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    guest_id bigint NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    check_in date NOT NULL,
    check_out date NOT NULL,
    guest_count integer NOT NULL CHECK (guest_count > 0),
    status text NOT NULL CHECK (status IN ('pending', 'confirmed', 'rejected', 'cancelled', 'completed')),
    total_price numeric(12,2) NOT NULL
        CHECK (total_price > 0 AND total_price <> 'NaN'::numeric),
    created_at timestamptz NOT NULL,
    CONSTRAINT bookings_valid_stay CHECK (check_in < check_out)
);

CREATE TABLE price_overrides (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    stay_date date NOT NULL,
    nightly_price numeric(12,2) NOT NULL
        CHECK (nightly_price > 0 AND nightly_price <> 'NaN'::numeric),
    UNIQUE (property_id, stay_date)
);

CREATE TABLE availability_blocks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    property_id bigint NOT NULL REFERENCES properties(id) ON DELETE RESTRICT,
    start_date date NOT NULL,
    end_date date NOT NULL,
    CONSTRAINT availability_blocks_valid_period CHECK (start_date < end_date),
    UNIQUE (property_id, start_date, end_date)
);

CREATE INDEX properties_host_id_idx ON properties (host_id);
CREATE INDEX properties_property_type_id_idx ON properties (property_type_id);
CREATE INDEX properties_city_active_idx ON properties (city, is_active);
CREATE INDEX bookings_guest_created_idx ON bookings (guest_id, created_at);
CREATE INDEX bookings_property_created_idx ON bookings (property_id, created_at);
CREATE INDEX bookings_active_stay_idx ON bookings (property_id, check_in, check_out)
    WHERE status IN ('pending', 'confirmed');

COMMIT;
