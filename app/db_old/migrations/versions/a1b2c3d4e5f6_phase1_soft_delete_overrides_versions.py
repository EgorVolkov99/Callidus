"""phase1_soft_delete_overrides_versions

Revision ID: a1b2c3d4e5f6
Revises: 7fe575c9fcc7
Create Date: 2026-12-21 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "7fe575c9fcc7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Расширение схемы БД для Фазы 1: мягкое удаление, overrides задач/документов, context_hash, bulk_patch_logs."""
    op.create_table(
        "bulk_patch_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("query_meta_json", sa.JSON(), nullable=False),
        sa.Column("affected_versions_json", sa.JSON(), nullable=False),
        sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.alter_column("master_title", existing_type=sa.String(length=64), nullable=True)
        batch_op.alter_column("language", existing_type=sa.String(length=32), nullable=True)
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_projects_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_projects_delete_batch_id"), ["delete_batch_id"], unique=False)

    with op.batch_alter_table("project_systems", schema=None) as batch_op:
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_project_systems_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_project_systems_delete_batch_id"), ["delete_batch_id"], unique=False)

    with op.batch_alter_table("equipment", schema=None) as batch_op:
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_equipment_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_equipment_delete_batch_id"), ["delete_batch_id"], unique=False)

    with op.batch_alter_table("project_equipment", schema=None) as batch_op:
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_project_equipment_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_project_equipment_delete_batch_id"), ["delete_batch_id"], unique=False)

    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("master_title_override", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("language_override", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("issuing_org_override_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_tasks_issuing_org_override_id"), ["issuing_org_override_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_tasks_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_tasks_delete_batch_id"), ["delete_batch_id"], unique=False)
        batch_op.create_foreign_key(
            "fk_tasks_issuing_org_override_id",
            "organizations",
            ["issuing_org_override_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("system_display_override_rus", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("system_display_override_eng", sa.String(length=500), nullable=True))
        batch_op.create_index(batch_op.f("ix_documents_delete_batch_id"), ["delete_batch_id"], unique=False)

    with op.batch_alter_table("document_versions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("rendered_context_hash", sa.String(length=64), server_default="", nullable=False)
        )
        batch_op.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delete_batch_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_document_versions_deleted_at"), ["deleted_at"], unique=False)
        batch_op.create_index(batch_op.f("ix_document_versions_delete_batch_id"), ["delete_batch_id"], unique=False)


def downgrade() -> None:
    """Откат миграции Фазы 1."""
    with op.batch_alter_table("document_versions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_document_versions_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_document_versions_deleted_at"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("rendered_context_hash")

    with op.batch_alter_table("documents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_documents_delete_batch_id"))
        batch_op.drop_column("system_display_override_eng")
        batch_op.drop_column("system_display_override_rus")
        batch_op.drop_column("delete_batch_id")

    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_constraint("fk_tasks_issuing_org_override_id", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_tasks_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_tasks_deleted_at"))
        batch_op.drop_index(batch_op.f("ix_tasks_issuing_org_override_id"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("issuing_org_override_id")
        batch_op.drop_column("language_override")
        batch_op.drop_column("master_title_override")

    with op.batch_alter_table("project_equipment", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_project_equipment_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_project_equipment_deleted_at"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")

    with op.batch_alter_table("equipment", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_equipment_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_equipment_deleted_at"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")

    with op.batch_alter_table("project_systems", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_project_systems_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_project_systems_deleted_at"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_projects_delete_batch_id"))
        batch_op.drop_index(batch_op.f("ix_projects_deleted_at"))
        batch_op.drop_column("delete_batch_id")
        batch_op.drop_column("deleted_at")
        batch_op.alter_column("language", existing_type=sa.String(length=32), nullable=False)
        batch_op.alter_column("master_title", existing_type=sa.String(length=64), nullable=False)

    op.drop_table("bulk_patch_logs")
