"""Phase 2 buyer targets, financing scenarios, implementation tracking & Carbon Passports.

Revision ID: 0003_phase2_targets_financing_passport
Revises: 0002_phase1_evidence_planning
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase2_targets_financing_passport"
down_revision: str | None = "0002_phase1_evidence_planning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_IMPLEMENTATION_STATUS_CHECK = (
    "status IN ('planned', 'in_progress', 'completed', 'paused')"
)
_NEW_IMPLEMENTATION_STATUS_CHECK = (
    "status IN ('planned', 'in_progress', 'completed', 'paused', 'recommended', "
    "'shortlisted', 'approved', 'scheduled', 'implemented', 'monitoring', 'evaluated', 'closed')"
)


@contextmanager
def _sqlite_disable_foreign_keys() -> Iterator[None]:
    """Disable SQLite FK enforcement around batch table recreation.

    Without this, dropping a recreated parent table while ``PRAGMA foreign_keys=ON``
    silently fires ``ON DELETE SET NULL`` / ``ON DELETE CASCADE`` on child rows.
    """
    ctx = op.get_context()
    if ctx.as_sql or ctx.dialect.name != "sqlite":
        yield
        return

    bind = op.get_bind()
    prev = bind.exec_driver_sql("PRAGMA foreign_keys").scalar()
    with ctx.autocommit_block():
        bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            yield
            violations = bind.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(f"SQLite foreign_key_check failed after migration: {violations}")
        finally:
            if prev:
                bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def _enum(values: list[str], name: str, length: int = 32) -> sa.Enum:
    return sa.Enum(
        *values,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
    )


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        # Alembic's default VARCHAR(32) cannot store this existing revision ID.
        # Keep the wider column on downgrade so re-upgrades use the same ID.
        op.alter_column(
            "alembic_version",
            "version_num",
            type_=sa.String(length=64),
            existing_type=sa.String(length=32),
            existing_nullable=False,
        )

    with _sqlite_disable_foreign_keys():
        op.create_table(
            "buyer_targets",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("supplier_org_id", sa.String(length=36), nullable=False),
            sa.Column("buyer_org_id", sa.String(length=36), nullable=True),
            sa.Column("buyer_relationship_id", sa.String(length=36), nullable=True),
            sa.Column("facility_id", sa.String(length=36), nullable=False),
            sa.Column("baseline_period_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("target_period_label", sa.String(length=100), nullable=False),
            sa.Column("target_start_date", sa.Date(), nullable=True),
            sa.Column("target_end_date", sa.Date(), nullable=True),
            sa.Column("scopes_json", sa.JSON(), nullable=False),
            sa.Column(
                "metric",
                _enum(["absolute_tco2e", "intensity_kg_per_unit"], "target_metric", 32),
                nullable=False,
            ),
            sa.Column("reduction_pct", sa.Numeric(precision=8, scale=4), nullable=False),
            sa.Column("deadline_date", sa.Date(), nullable=True),
            sa.Column("measurement_method", sa.String(length=255), nullable=True),
            sa.Column("production_requirement_note", sa.Text(), nullable=True),
            sa.Column("expected_output_qty", sa.Numeric(precision=18, scale=6), nullable=True),
            sa.Column("expected_output_unit", sa.String(length=64), nullable=True),
            sa.Column(
                "status",
                _enum(
                    [
                        "draft",
                        "proposed",
                        "accepted",
                        "counter_proposed",
                        "rejected",
                        "in_progress",
                        "achieved",
                        "expired",
                        "withdrawn",
                    ],
                    "target_status",
                    32,
                ),
                nullable=False,
            ),
            sa.Column("current_revision", sa.Integer(), nullable=False),
            sa.Column("proposed_by_role", sa.String(length=24), nullable=False),
            sa.Column("proposed_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("achieved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("shared_counter_projection_json", sa.JSON(), nullable=True),
            sa.Column("supplier_private_plan_json", sa.JSON(), nullable=True),
            sa.Column("linked_scenario_id", sa.String(length=36), nullable=True),
            sa.Column("linked_passport_id", sa.String(length=36), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "current_revision >= 1",
                name=op.f("ck_buyer_targets_current_revision_positive"),
            ),
            sa.CheckConstraint("version >= 1", name=op.f("ck_buyer_targets_version_positive")),
            sa.ForeignKeyConstraint(
                ["baseline_period_id"],
                ["reporting_periods.id"],
                name=op.f("fk_buyer_targets_baseline_period_id_reporting_periods"),
                ondelete="RESTRICT",
            ),
            sa.ForeignKeyConstraint(
                ["buyer_org_id"],
                ["organisations.id"],
                name=op.f("fk_buyer_targets_buyer_org_id_organisations"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["buyer_relationship_id"],
                ["buyer_relationships.id"],
                name=op.f("fk_buyer_targets_buyer_relationship_id_buyer_relationships"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["facilities.id"],
                name=op.f("fk_buyer_targets_facility_id_facilities"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["linked_scenario_id"],
                ["scenarios.id"],
                name=op.f("fk_buyer_targets_linked_scenario_id_scenarios"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["proposed_by_user_id"],
                ["users.id"],
                name=op.f("fk_buyer_targets_proposed_by_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["supplier_org_id"],
                ["organisations.id"],
                name=op.f("fk_buyer_targets_supplier_org_id_organisations"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_buyer_targets")),
        )
        op.create_index(
            op.f("ix_buyer_targets_baseline_period_id"),
            "buyer_targets",
            ["baseline_period_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_buyer_targets_buyer_org_id"),
            "buyer_targets",
            ["buyer_org_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_buyer_targets_buyer_relationship_id"),
            "buyer_targets",
            ["buyer_relationship_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_buyer_targets_facility_id"),
            "buyer_targets",
            ["facility_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_buyer_targets_status"),
            "buyer_targets",
            ["status"],
            unique=False,
        )
        op.create_index(
            op.f("ix_buyer_targets_supplier_org_id"),
            "buyer_targets",
            ["supplier_org_id"],
            unique=False,
        )

        op.create_table(
            "buyer_target_revisions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("target_id", sa.String(length=36), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("status_at_revision", sa.String(length=32), nullable=False),
            sa.Column("actor_role", sa.String(length=24), nullable=False),
            sa.Column("actor_user_id", sa.String(length=36), nullable=True),
            sa.Column("buyer_visible_payload_json", sa.JSON(), nullable=False),
            sa.Column("supplier_private_note", sa.Text(), nullable=True),
            sa.Column("change_reason", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "revision >= 1",
                name=op.f("ck_buyer_target_revisions_revision_positive"),
            ),
            sa.ForeignKeyConstraint(
                ["actor_user_id"],
                ["users.id"],
                name=op.f("fk_buyer_target_revisions_actor_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["target_id"],
                ["buyer_targets.id"],
                name=op.f("fk_buyer_target_revisions_target_id_buyer_targets"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_buyer_target_revisions")),
            sa.UniqueConstraint(
                "target_id",
                "revision",
                name="uq_buyer_target_revisions_target_rev",
            ),
        )
        op.create_index(
            op.f("ix_buyer_target_revisions_target_id"),
            "buyer_target_revisions",
            ["target_id"],
            unique=False,
        )

        op.create_table(
            "financing_scenarios",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("org_id", sa.String(length=36), nullable=False),
            sa.Column("facility_id", sa.String(length=36), nullable=True),
            sa.Column("upgrade_option_id", sa.String(length=36), nullable=True),
            sa.Column("scheme_code", sa.String(length=120), nullable=True),
            sa.Column("scheme_version", sa.String(length=64), nullable=True),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("inputs_json", sa.JSON(), nullable=False),
            sa.Column("result_json", sa.JSON(), nullable=False),
            sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "version >= 1",
                name=op.f("ck_financing_scenarios_version_positive"),
            ),
            sa.ForeignKeyConstraint(
                ["created_by_user_id"],
                ["users.id"],
                name=op.f("fk_financing_scenarios_created_by_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["facilities.id"],
                name=op.f("fk_financing_scenarios_facility_id_facilities"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["org_id"],
                ["organisations.id"],
                name=op.f("fk_financing_scenarios_org_id_organisations"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["upgrade_option_id"],
                ["upgrade_options.id"],
                name=op.f("fk_financing_scenarios_upgrade_option_id_upgrade_options"),
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_financing_scenarios")),
        )
        op.create_index(
            op.f("ix_financing_scenarios_org_id"),
            "financing_scenarios",
            ["org_id"],
            unique=False,
        )

        with op.batch_alter_table("implementation_items") as batch_op:
            batch_op.add_column(sa.Column("target_id", sa.String(length=36), nullable=True))
            batch_op.add_column(sa.Column("overlap_group", sa.String(length=120), nullable=True))
            batch_op.add_column(sa.Column("implemented_date", sa.Date(), nullable=True))
            batch_op.add_column(
                sa.Column(
                    "planned_upfront_cost_inr",
                    sa.Numeric(precision=18, scale=2),
                    nullable=True,
                )
            )
            batch_op.add_column(
                sa.Column(
                    "actual_upfront_cost_inr",
                    sa.Numeric(precision=18, scale=2),
                    nullable=True,
                )
            )
            batch_op.add_column(
                sa.Column(
                    "planned_annual_extra_cost_inr",
                    sa.Numeric(precision=18, scale=2),
                    nullable=True,
                )
            )
            batch_op.add_column(
                sa.Column(
                    "actual_annual_extra_cost_inr",
                    sa.Numeric(precision=18, scale=2),
                    nullable=True,
                )
            )
            batch_op.add_column(sa.Column("frozen_forecast_json", sa.JSON(), nullable=True))
            batch_op.add_column(sa.Column("evidence_document_ids_json", sa.JSON(), nullable=True))
            batch_op.add_column(
                sa.Column(
                    "verification_tier",
                    _enum(
                        ["self_reported", "estimated", "independently_verified"],
                        "verification_tier",
                        32,
                    ),
                    nullable=True,
                )
            )
            batch_op.create_foreign_key(
                op.f("fk_implementation_items_target_id_buyer_targets"),
                "buyer_targets",
                ["target_id"],
                ["id"],
                ondelete="SET NULL",
            )
            batch_op.drop_constraint(
                op.f("ck_implementation_items_implementation_status"),
                type_="check",
            )
            batch_op.create_check_constraint(
                op.f("ck_implementation_items_implementation_status"),
                _NEW_IMPLEMENTATION_STATUS_CHECK,
            )

        op.create_table(
            "implementation_revisions",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("implementation_id", sa.String(length=36), nullable=False),
            sa.Column("revision", sa.Integer(), nullable=False),
            sa.Column("status_at_revision", sa.String(length=32), nullable=False),
            sa.Column("snapshot_json", sa.JSON(), nullable=False),
            sa.Column("change_reason", sa.Text(), nullable=True),
            sa.Column("changed_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "revision >= 1",
                name=op.f("ck_implementation_revisions_revision_positive"),
            ),
            sa.ForeignKeyConstraint(
                ["changed_by_user_id"],
                ["users.id"],
                name=op.f("fk_implementation_revisions_changed_by_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["implementation_id"],
                ["implementation_items.id"],
                name=op.f("fk_implementation_revisions_implementation_id_implementation_items"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_implementation_revisions")),
            sa.UniqueConstraint(
                "implementation_id",
                "revision",
                name="uq_implementation_revisions_impl_rev",
            ),
        )
        op.create_index(
            op.f("ix_implementation_revisions_implementation_id"),
            "implementation_revisions",
            ["implementation_id"],
            unique=False,
        )

        op.create_table(
            "carbon_passports",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("reference_code", sa.String(length=64), nullable=False),
            sa.Column("report_id", sa.String(length=36), nullable=False),
            sa.Column("report_revision", sa.Integer(), nullable=False),
            sa.Column("supplier_org_id", sa.String(length=36), nullable=False),
            sa.Column("facility_id", sa.String(length=36), nullable=False),
            sa.Column("period_id", sa.String(length=36), nullable=False),
            sa.Column(
                "status",
                _enum(
                    ["active", "revoked", "superseded", "expired", "withdrawn", "invalidated"],
                    "passport_status",
                    24,
                ),
                nullable=False,
            ),
            sa.Column("passport_payload_json", sa.JSON(), nullable=False),
            sa.Column("consented_extra_fields_json", sa.JSON(), nullable=True),
            sa.Column("issued_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("superseded_by_passport_id", sa.String(length=36), nullable=True),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "version >= 1",
                name=op.f("ck_carbon_passports_version_positive"),
            ),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["facilities.id"],
                name=op.f("fk_carbon_passports_facility_id_facilities"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["issued_by_user_id"],
                ["users.id"],
                name=op.f("fk_carbon_passports_issued_by_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["period_id"],
                ["reporting_periods.id"],
                name=op.f("fk_carbon_passports_period_id_reporting_periods"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["report_id"],
                ["reports.id"],
                name=op.f("fk_carbon_passports_report_id_reports"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["supplier_org_id"],
                ["organisations.id"],
                name=op.f("fk_carbon_passports_supplier_org_id_organisations"),
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_carbon_passports")),
        )
        op.create_index(
            op.f("ix_carbon_passports_reference_code"),
            "carbon_passports",
            ["reference_code"],
            unique=True,
        )
        op.create_index(
            op.f("ix_carbon_passports_report_id"),
            "carbon_passports",
            ["report_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_carbon_passports_status"),
            "carbon_passports",
            ["status"],
            unique=False,
        )
        op.create_index(
            op.f("ix_carbon_passports_supplier_org_id"),
            "carbon_passports",
            ["supplier_org_id"],
            unique=False,
        )

        op.create_table(
            "passport_access_logs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("passport_id", sa.String(length=36), nullable=True),
            sa.Column("reference_code_hash", sa.String(length=64), nullable=False),
            sa.Column("accessor_user_id", sa.String(length=36), nullable=True),
            sa.Column("accessor_org_id", sa.String(length=36), nullable=True),
            sa.Column("outcome", sa.String(length=40), nullable=False),
            sa.Column("route", sa.String(length=80), nullable=False),
            sa.Column("accessed_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["accessor_org_id"],
                ["organisations.id"],
                name=op.f("fk_passport_access_logs_accessor_org_id_organisations"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["accessor_user_id"],
                ["users.id"],
                name=op.f("fk_passport_access_logs_accessor_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["passport_id"],
                ["carbon_passports.id"],
                name=op.f("fk_passport_access_logs_passport_id_carbon_passports"),
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_passport_access_logs")),
        )
        op.create_index(
            op.f("ix_passport_access_logs_accessed_at"),
            "passport_access_logs",
            ["accessed_at"],
            unique=False,
        )
        op.create_index(
            op.f("ix_passport_access_logs_passport_id"),
            "passport_access_logs",
            ["passport_id"],
            unique=False,
        )


def downgrade() -> None:
    with _sqlite_disable_foreign_keys():
        op.drop_table("passport_access_logs")
        op.drop_table("carbon_passports")
        op.drop_table("implementation_revisions")

        with op.batch_alter_table("implementation_items") as batch_op:
            batch_op.drop_constraint(
                op.f("ck_implementation_items_implementation_status"),
                type_="check",
            )
            batch_op.create_check_constraint(
                op.f("ck_implementation_items_implementation_status"),
                _OLD_IMPLEMENTATION_STATUS_CHECK,
            )
            batch_op.drop_constraint(
                op.f("fk_implementation_items_target_id_buyer_targets"),
                type_="foreignkey",
            )
            batch_op.drop_constraint(
                op.f("ck_implementation_items_verification_tier"),
                type_="check",
            )
            batch_op.drop_column("verification_tier")
            batch_op.drop_column("evidence_document_ids_json")
            batch_op.drop_column("frozen_forecast_json")
            batch_op.drop_column("actual_annual_extra_cost_inr")
            batch_op.drop_column("planned_annual_extra_cost_inr")
            batch_op.drop_column("actual_upfront_cost_inr")
            batch_op.drop_column("planned_upfront_cost_inr")
            batch_op.drop_column("implemented_date")
            batch_op.drop_column("overlap_group")
            batch_op.drop_column("target_id")

        op.drop_table("financing_scenarios")
        op.drop_table("buyer_target_revisions")
        op.drop_table("buyer_targets")
