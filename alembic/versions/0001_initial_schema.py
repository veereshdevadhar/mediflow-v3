"""Create the MediFlow schema idempotently for new and existing V3 databases."""
from alembic import op
from db.store import Base
import db.clinical

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)

def downgrade():
    # Deliberately non-destructive: clinical records must never be dropped by a routine downgrade.
    pass
