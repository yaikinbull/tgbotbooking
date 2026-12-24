"""Staff permissions, audit trail and persistent reminder delivery."""
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade():
    op.execute("""
        CREATE TABLE staff (
            user_id bigint PRIMARY KEY CHECK (user_id > 0),
            role text NOT NULL CHECK (role IN ('admin','master')),
            master_id bigint REFERENCES masters,
            CHECK ((role='master') = (master_id IS NOT NULL))
        );
        CREATE TABLE audit_log (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            actor_id bigint,
            role text NOT NULL,
            action text NOT NULL,
            target text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE FUNCTION audit_staff() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO audit_log(role, action, target)
            VALUES (current_user, 'staff.' || TG_OP,
                    coalesce(NEW.user_id, OLD.user_id)::text || ':' || coalesce(NEW.role, OLD.role));
            RETURN NULL;
        END $$;
        CREATE TRIGGER staff_event AFTER INSERT OR UPDATE OR DELETE ON staff
            FOR EACH ROW EXECUTE FUNCTION audit_staff();
        CREATE TABLE reminders (
            booking_id text REFERENCES bookings,
            starts_at timestamp NOT NULL,
            hours integer CHECK (hours IN (24,2)),
            attempts integer NOT NULL DEFAULT 0,
            retry_at timestamptz NOT NULL,
            sent_at timestamptz,
            PRIMARY KEY (booking_id, starts_at, hours)
        );
        CREATE INDEX confirmed_start ON bookings(starts_at) WHERE status='confirmed';
    """)


def downgrade():
    op.execute("DROP TABLE reminders,staff,audit_log; DROP FUNCTION audit_staff(); DROP INDEX confirmed_start")
