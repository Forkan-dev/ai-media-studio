"""clip commentary lines

Revision ID: 8f1c2d3e4a5b
Revises: c3ebde1cfdf1
Create Date: 2026-12-11 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8f1c2d3e4a5b'
down_revision: Union[str, Sequence[str], None] = 'c3ebde1cfdf1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Each clip chooses how many spoken lines its commentary has (5 to 15; the intro counts)."""
    with op.batch_alter_table('clips', schema=None) as batch_op:
        batch_op.add_column(sa.Column('commentary_lines', sa.Integer(), nullable=False, server_default='8'))
        batch_op.create_check_constraint('clips_commentary_lines', 'commentary_lines BETWEEN 5 AND 15')


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('clips', schema=None) as batch_op:
        batch_op.drop_constraint('clips_commentary_lines', type_='check')
        batch_op.drop_column('commentary_lines')
