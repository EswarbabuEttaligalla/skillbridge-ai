"""phase1 refinement profile and join codes

Revision ID: 42838e7d042a
Revises: ca849506bf22
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '42838e7d042a'
down_revision: Union[str, None] = 'ca849506bf22'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('departments') as batch:
        batch.create_unique_constraint('uq_department_institution_name',
                                       ['institution_id', 'name'])
    # Join code: add nullable, backfill from the public code (which students
    # previously used to join), then enforce NOT NULL + uniqueness.
    op.add_column('institutions', sa.Column('join_code', sa.String(length=40), nullable=True))
    op.execute("UPDATE institutions SET join_code = code WHERE join_code IS NULL")
    with op.batch_alter_table('institutions') as batch:
        batch.alter_column('join_code', nullable=False)
    op.create_index(op.f('ix_institutions_join_code'), 'institutions', ['join_code'], unique=True)

    op.add_column('student_profiles', sa.Column('profile_photo_url', sa.String(length=500), nullable=True))
    op.add_column('student_profiles', sa.Column('specialisation', sa.String(length=160), nullable=True))
    op.add_column('student_profiles', sa.Column('current_academic_year', sa.Integer(), nullable=True))
    op.add_column('student_profiles', sa.Column('current_semester', sa.Integer(), nullable=True))
    op.add_column('student_profiles', sa.Column('primary_target_role', sa.String(length=80), nullable=True))
    op.add_column('student_profiles', sa.Column(
        'secondary_target_roles', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('student_profiles', sa.Column(
        'preferred_domains', sa.JSON(), nullable=False, server_default='[]'))
    op.add_column('student_profiles', sa.Column('career_interests', sa.Text(), nullable=True))
    op.add_column('student_profiles', sa.Column('preferred_learning_format', sa.String(length=40), nullable=True))
    op.add_column('student_profiles', sa.Column('preparation_goals', sa.Text(), nullable=True))
    op.add_column('student_profiles', sa.Column('target_preparation_months', sa.Integer(), nullable=True))

    with op.batch_alter_table('student_profiles') as batch:
        batch.create_check_constraint(
            'ck_profile_graduation_year',
            'graduation_year IS NULL OR graduation_year BETWEEN 2000 AND 2100')
        batch.create_check_constraint(
            'ck_profile_weekly_hours',
            'weekly_study_hours IS NULL OR weekly_study_hours BETWEEN 1 AND 80')
        batch.create_check_constraint(
            'ck_profile_academic_year',
            'current_academic_year IS NULL OR current_academic_year BETWEEN 1 AND 6')
        batch.create_check_constraint(
            'ck_profile_semester',
            'current_semester IS NULL OR current_semester BETWEEN 1 AND 12')
        batch.create_check_constraint(
            'ck_profile_prep_months',
            'target_preparation_months IS NULL OR target_preparation_months BETWEEN 1 AND 36')


def downgrade() -> None:
    with op.batch_alter_table('student_profiles') as batch:
        batch.drop_constraint('ck_profile_prep_months', type_='check')
        batch.drop_constraint('ck_profile_semester', type_='check')
        batch.drop_constraint('ck_profile_academic_year', type_='check')
        batch.drop_constraint('ck_profile_weekly_hours', type_='check')
        batch.drop_constraint('ck_profile_graduation_year', type_='check')
    op.drop_column('student_profiles', 'target_preparation_months')
    op.drop_column('student_profiles', 'preparation_goals')
    op.drop_column('student_profiles', 'preferred_learning_format')
    op.drop_column('student_profiles', 'career_interests')
    op.drop_column('student_profiles', 'preferred_domains')
    op.drop_column('student_profiles', 'secondary_target_roles')
    op.drop_column('student_profiles', 'primary_target_role')
    op.drop_column('student_profiles', 'current_semester')
    op.drop_column('student_profiles', 'current_academic_year')
    op.drop_column('student_profiles', 'specialisation')
    op.drop_column('student_profiles', 'profile_photo_url')
    op.drop_index(op.f('ix_institutions_join_code'), table_name='institutions')
    op.drop_column('institutions', 'join_code')
    with op.batch_alter_table('departments') as batch:
        batch.drop_constraint('uq_department_institution_name', type_='unique')
