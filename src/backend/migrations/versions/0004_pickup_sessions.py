"""Explicit guest pickup sessions: at most one ACTIVE session per parcel (UC4, NFR_02).

Revision ID: 0004_pickup_sessions
Revises: 0003_terminal_lockouts
"""
from alembic import op
import sqlalchemy as sa

revision = '0004_pickup_sessions'
down_revision = '0003_terminal_lockouts'
branch_labels = None
depends_on = None

ACTIVE = "status = 'ACTIVE'"


def upgrade():
    op.create_table('pickup_sessions',
        sa.Column('session_id', sa.Uuid(), primary_key=True),
        sa.Column('parcel_id', sa.Uuid(), sa.ForeignKey('parcels.parcel_id'), nullable=False),
        sa.Column('compartment_id', sa.Uuid(), sa.ForeignKey('compartments.compartment_id'), nullable=False),
        sa.Column('locker_id', sa.Uuid(), sa.ForeignKey('lockers.locker_id'), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('unlock_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('ACTIVE','COMPLETED','CANCELLED','EXPIRED')",
                           name='ck_pickup_sessions_status'),
        sa.CheckConstraint('unlock_count >= 0', name='ck_pickup_sessions_unlock_count'))
    op.create_index('uq_pickup_sessions_active_parcel', 'pickup_sessions', ['parcel_id'], unique=True,
                    postgresql_where=sa.text(ACTIVE), sqlite_where=sa.text(ACTIVE))


def downgrade():
    op.drop_index('uq_pickup_sessions_active_parcel', table_name='pickup_sessions')
    op.drop_table('pickup_sessions')
