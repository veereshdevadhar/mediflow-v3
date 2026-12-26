"""v3.3: appointments, bed transfers, pharmacist verification / dispensing columns.

Additive and idempotent: safe on fresh databases (0001 already ran create_all with the new models)
and on databases created by v3.2 (adds the missing tables and columns; never drops data).
"""
from alembic import op
from db.store import Base
import db.clinical

revision = "0002_v33_operations"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)   # new tables only
    db.clinical.sync_missing_columns(bind)                  # new columns on existing tables

def downgrade():
    # Deliberately non-destructive: clinical records must never be dropped by a routine downgrade.
    pass
