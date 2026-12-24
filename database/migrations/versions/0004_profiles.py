"""Client contact data can be removed independently of booking history."""
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute("""
        CREATE TABLE profiles (
            user_id bigint PRIMARY KEY REFERENCES clients,
            name text NOT NULL,
            phone text NOT NULL,
            note text NOT NULL DEFAULT '',
            saved_at timestamptz NOT NULL DEFAULT now()
        )
    """)


def downgrade():
    op.drop_table("profiles")
