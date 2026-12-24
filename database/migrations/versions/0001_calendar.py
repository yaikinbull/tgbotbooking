"""One independent business calendar per database."""
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.execute("""
        CREATE TABLE services (
            id text PRIMARY KEY,
            name text NOT NULL,
            duration_minutes integer NOT NULL DEFAULT 60 CHECK (duration_minutes BETWEEN 1 AND 1440),
            price_minor bigint CHECK (price_minor >= 0),
            active boolean NOT NULL DEFAULT true
        );
        CREATE TABLE schedule (
            starts_at timestamp PRIMARY KEY,
            CHECK (date_trunc('minute', starts_at) = starts_at)
        );
        CREATE TABLE clients (
            user_id bigint PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE bookings (
            id text PRIMARY KEY,
            service_id text NOT NULL REFERENCES services,
            user_id bigint NOT NULL REFERENCES clients,
            starts_at timestamp NOT NULL,
            ends_at timestamp NOT NULL,
            service_name text NOT NULL,
            price_minor bigint CHECK (price_minor >= 0),
            status text NOT NULL CHECK (status IN ('pending','confirmed','cancelled')),
            created_at timestamptz NOT NULL DEFAULT now(),
            CHECK (ends_at > starts_at),
            CONSTRAINT no_overlap EXCLUDE USING gist
                (tsrange(starts_at, ends_at, '[)') WITH &&)
                WHERE (status <> 'cancelled')
        );
        CREATE INDEX bookings_client ON bookings(user_id, starts_at);
        CREATE TABLE booking_history (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            booking_id text NOT NULL REFERENCES bookings,
            old_status text,
            new_status text NOT NULL,
            changed_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE FUNCTION log_booking() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO booking_history(booking_id, old_status, new_status)
            VALUES (NEW.id, OLD.status, NEW.status);
            RETURN NEW;
        END $$;
        CREATE TRIGGER booking_event AFTER INSERT OR UPDATE OF status ON bookings
            FOR EACH ROW EXECUTE FUNCTION log_booking();
    """)


def downgrade():
    op.execute("DROP TABLE booking_history, bookings, clients, schedule, services; DROP FUNCTION log_booking()")
