from alembic import op
from argon2 import PasswordHasher
from sqlalchemy import text

revision = "001"
down_revision = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("""CREATE TABLE users (
        id bigserial PRIMARY KEY, username text UNIQUE NOT NULL,
        password_hash text NOT NULL, admin boolean NOT NULL
    )""")
    hasher = PasswordHasher()
    for name in ("alice", "bob", "admin"):
        op.get_bind().execute(
            text(
                "INSERT INTO users(username,password_hash,admin) VALUES (:name,:hashed,:admin)"
            ),
            {
                "name": name,
                "hashed": hasher.hash(name + "-secret"),
                "admin": name == "admin",
            },
        )
    op.execute("""CREATE TABLE tokens (
        digest text PRIMARY KEY, user_id bigint NOT NULL REFERENCES users,
        expires_at timestamptz NOT NULL DEFAULT now()+interval '1 day'
    )""")
    op.execute("""CREATE TABLE resources (
        id bigserial PRIMARY KEY, name text NOT NULL, capacity integer NOT NULL,
        is_active boolean NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
    )""")
    op.execute("CREATE INDEX resources_active ON resources(is_active,id)")
    op.execute("""CREATE TABLE bookings (
        id bigserial PRIMARY KEY, resource_id bigint NOT NULL REFERENCES resources,
        user_id bigint NOT NULL REFERENCES users, starts_at timestamptz NOT NULL,
        ends_at timestamptz NOT NULL CHECK(ends_at>starts_at), comment text,
        status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','cancelled')),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(), calendar_data_stale boolean NOT NULL,
        idem uuid NOT NULL, UNIQUE(user_id,idem),
        CONSTRAINT no_overlap EXCLUDE USING gist
        (resource_id WITH =, tstzrange(starts_at,ends_at,'[)') WITH &&)
        WHERE (status <> 'cancelled')
    )""")
    for field in ("starts_at", "created_at", "resource_id", "status"):
        op.execute(f"CREATE INDEX booking_{field} ON bookings(user_id,{field},id)")
    op.execute("CREATE INDEX expiry ON bookings(created_at) WHERE status='pending'")


def downgrade():
    op.execute("DROP TABLE bookings, tokens, resources, users")
