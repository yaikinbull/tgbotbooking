"""Per-master shifts, time off and interval protection."""
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.execute("""
        CREATE TABLE masters (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            name text NOT NULL CHECK (btrim(name) <> ''),
            active boolean NOT NULL DEFAULT true,
            legacy_slots boolean NOT NULL DEFAULT false
        );
        INSERT INTO masters(name, legacy_slots) VALUES ('Основной мастер', true);
        CREATE TABLE master_services (
            master_id bigint REFERENCES masters,
            service_id text REFERENCES services,
            duration_minutes integer CHECK (duration_minutes BETWEEN 1 AND 1440),
            price_minor bigint CHECK (price_minor >= 0),
            PRIMARY KEY (master_id, service_id)
        );
        INSERT INTO master_services(master_id,service_id) SELECT 1,id FROM services;

        CREATE TABLE shifts (
            master_id bigint NOT NULL REFERENCES masters,
            starts_at timestamp NOT NULL,
            ends_at timestamp NOT NULL,
            step_minutes integer NOT NULL DEFAULT 30 CHECK (step_minutes BETWEEN 1 AND 1440),
            PRIMARY KEY (master_id, starts_at),
            CHECK (starts_at = date_trunc('minute', starts_at)),
            CHECK (ends_at > starts_at AND ends_at <= starts_at + interval '24 hours'),
            EXCLUDE USING gist (int8range(master_id,master_id,'[]') WITH &&,
                                tsrange(starts_at,ends_at,'[)') WITH &&)
        );
        CREATE TABLE time_off (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            master_id bigint NOT NULL REFERENCES masters,
            starts_at timestamp NOT NULL,
            ends_at timestamp NOT NULL CHECK (ends_at > starts_at),
            kind text NOT NULL CHECK (kind IN ('break','day_off','vacation'))
        );
        CREATE INDEX time_off_master ON time_off(master_id, ends_at);
        ALTER TABLE bookings ADD COLUMN master_id bigint NOT NULL DEFAULT 1 REFERENCES masters;
        ALTER TABLE bookings ALTER COLUMN master_id DROP DEFAULT;
        ALTER TABLE bookings DROP CONSTRAINT no_overlap;
        -- A singleton range supplies equality for bigint without a btree_gist extension.
        ALTER TABLE bookings ADD CONSTRAINT no_overlap EXCLUDE USING gist
            (int8range(master_id,master_id,'[]') WITH &&, tsrange(starts_at,ends_at,'[)') WITH &&)
            WHERE (status <> 'cancelled');

        CREATE VIEW master_offers AS
            SELECT m.id AS master_id, m.legacy_slots, s.id AS service_id, s.name,
                   coalesce(ms.duration_minutes,s.duration_minutes) AS minutes,
                   coalesce(ms.price_minor,s.price_minor) AS price_minor
            FROM masters m JOIN master_services ms ON ms.master_id=m.id
            JOIN services s ON s.id=ms.service_id WHERE m.active AND s.active;
    """)


def downgrade():
    raise RuntimeError("Restore a pre-0002 backup to avoid losing master assignments")
