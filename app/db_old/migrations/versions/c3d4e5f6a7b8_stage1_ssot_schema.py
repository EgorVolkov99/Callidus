"""stage1 ssot schema: drift tracking, builder metadata, version overrides

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-12-27 16:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("equipment", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("ssot_data", sa.JSON(), nullable=False, server_default="{}")
        )

    with op.batch_alter_table("project_equipment", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("serial_number", sa.String(length=128), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("ssot_overrides", sa.JSON(), nullable=False, server_default="{}")
        )

    with op.batch_alter_table("document_equipment", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("role", sa.String(length=32), nullable=False, server_default="primary")
        )

    with op.batch_alter_table("document_links", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("sync_policy", sa.String(length=32), nullable=False, server_default="soft")
        )
        batch_op.create_check_constraint(
            "ck_doc_link_no_self_loop", "source_doc_id != target_doc_id"
        )

    with op.batch_alter_table("document_versions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("drift_status", sa.String(length=32), nullable=False, server_default="synced")
        )
        batch_op.add_column(
            sa.Column("drift_reasons_json", sa.JSON(), nullable=False, server_default="[]")
        )
        batch_op.add_column(
            sa.Column("rendered_builder_backend", sa.String(length=32), nullable=False, server_default="docxtpl")
        )
        batch_op.add_column(
            sa.Column("rendered_builder_version", sa.String(length=32), nullable=False, server_default="1.0.0")
        )
        batch_op.add_column(
            sa.Column("ssot_sources_json", sa.JSON(), nullable=False, server_default="{}")
        )
        batch_op.create_index("ix_document_versions_drift_status", ["drift_status"], unique=False)

    op.create_table(
        "document_version_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version_id", sa.Integer(), sa.ForeignKey("document_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_path", sa.String(length=255), nullable=False),
        sa.Column("value_json", sa.JSON(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("author", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("approved_by", sa.String(length=128), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("version_id", "field_path", name="uq_doc_ver_override_path"),
    )
    op.create_index(
        "ix_document_version_overrides_version_id",
        "document_version_overrides",
        ["version_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_document_version_overrides_version_id", table_name="document_version_overrides")
    op.drop_table("document_version_overrides")

    with op.batch_alter_table("document_versions", schema=None) as batch_op:
        batch_op.drop_index("ix_document_versions_drift_status")
        batch_op.drop_column("ssot_sources_json")
        batch_op.drop_column("rendered_builder_version")
        batch_op.drop_column("rendered_builder_backend")
        batch_op.drop_column("drift_reasons_json")
        batch_op.drop_column("drift_status")

    with op.batch_alter_table("document_links", schema=None) as batch_op:
        batch_op.drop_constraint("ck_doc_link_no_self_loop", type_="check")
        batch_op.drop_column("sync_policy")

    with op.batch_alter_table("document_equipment", schema=None) as batch_op:
        batch_op.drop_column("role")

    with op.batch_alter_table("project_equipment", schema=None) as batch_op:
        batch_op.drop_column("ssot_overrides")
        batch_op.drop_column("serial_number")

    with op.batch_alter_table("equipment", schema=None) as batch_op:
        batch_op.drop_column("ssot_data")
