"""sources pipeline: sources are made step by step (prepare -> detect -> rank) like video jobs

Revision ID: 841f385a421e
Revises: a102b24e360d
Create Date: 2026-11-26 01:23:35.328521

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '841f385a421e'
down_revision: Union[str, Sequence[str], None] = 'a102b24e360d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('sources', schema=None) as batch_op:  # defaults fill the existing rows
        batch_op.add_column(sa.Column('stage', sa.String(length=32), nullable=False, server_default='prepare'))
        batch_op.add_column(sa.Column('flags', sa.JSON(), nullable=False, server_default='{}'))
        batch_op.add_column(sa.Column('progress', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('auto', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('action', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=False,
                                      server_default=sa.func.current_timestamp()))
    # old statuses -> pipeline: a ready source continues at detect (it reuses candidates.json if there);
    # one cut off while preparing failed and can be retried
    op.execute("UPDATE sources SET stage = 'detect', status = 'queued' WHERE status = 'ready'")
    op.execute("UPDATE sources SET status = 'failed', error = 'Interrupted. Retry to continue.' "
               "WHERE status = 'preparing'")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE sources SET status = 'ready' WHERE stage != 'prepare' AND status != 'failed'")
    with op.batch_alter_table('sources', schema=None) as batch_op:
        batch_op.drop_column('updated_at')
        batch_op.drop_column('action')
        batch_op.drop_column('auto')
        batch_op.drop_column('progress')
        batch_op.drop_column('flags')
        batch_op.drop_column('stage')
