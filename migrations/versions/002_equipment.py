from alembic import op

revision = "002"
down_revision = "001"


def upgrade():
    op.execute("""CREATE TABLE equipment (
        id bigserial PRIMARY KEY, resource_id bigint NOT NULL REFERENCES resources,
        name text NOT NULL, UNIQUE(resource_id,name)
    )""")
    op.execute("CREATE INDEX equipment_name ON equipment(name,resource_id)")


def downgrade():
    op.execute("DROP TABLE equipment")
