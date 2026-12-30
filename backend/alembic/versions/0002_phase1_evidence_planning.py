"""Phase 1 evidence lineage, factor metadata, planning constraints & anomaly reviews.

Revision ID: 0002_phase1_evidence_planning
Revises: 0001_initial_schema
Create Date: 2026-12-29
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase1_evidence_planning"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_SCENARIO_OBJECTIVE_CHECK = (
    "objective IN ('shortest_payback', 'max_net_savings', 'max_avoided_emissions', 'max_npv')"
)
_NEW_SCENARIO_OBJECTIVE_CHECK = (
    "objective IN ('shortest_payback', 'max_net_savings', 'max_avoided_emissions', "
    "'max_npv', 'min_investment_for_target', 'balanced_cost_carbon')"
)


@contextmanager
def _sqlite_disable_foreign_keys() -> Iterator[None]:
    """Disable SQLite FK enforcement around batch table recreation.

    Without this, dropping a recreated parent table (e.g. ``upgrade_options`` or
    ``scenarios``) while ``PRAGMA foreign_keys=ON`` silently fires
    ``ON DELETE SET NULL`` / ``ON DELETE CASCADE`` on child rows.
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


def _enum(values: list[str], name: str, length: int = 24) -> sa.Enum:
    return sa.Enum(
        *values,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
    )


def upgrade() -> None:
    with _sqlite_disable_foreign_keys():
        with op.batch_alter_table("facilities") as batch_op:
            batch_op.add_column(sa.Column("expected_evidence_json", sa.JSON(), nullable=True))

        with op.batch_alter_table("reporting_periods") as batch_op:
            batch_op.add_column(
                sa.Column("revenue_inr", sa.Numeric(precision=18, scale=2), nullable=True)
            )
            batch_op.add_column(sa.Column("boundary_note", sa.Text(), nullable=True))
            batch_op.add_column(
                sa.Column("product_mix_note", sa.String(length=255), nullable=True)
            )
            batch_op.add_column(sa.Column("expected_evidence_json", sa.JSON(), nullable=True))

        with op.batch_alter_table("activity_records") as batch_op:
            batch_op.add_column(sa.Column("entry_method", sa.String(length=32), nullable=True))
            batch_op.add_column(
                sa.Column("unit_conversion_note", sa.String(length=255), nullable=True)
            )
            batch_op.add_column(
                sa.Column("estimation_status", sa.String(length=32), nullable=True)
            )

        with op.batch_alter_table("factor_versions") as batch_op:
            batch_op.add_column(
                sa.Column("page_or_table", sa.String(length=160), nullable=True)
            )
            batch_op.add_column(
                sa.Column("original_unit", sa.String(length=64), nullable=True)
            )
            batch_op.add_column(
                sa.Column("conversion_factor", sa.Numeric(precision=18, scale=8), nullable=True)
            )
            batch_op.add_column(
                sa.Column("conversion_note", sa.String(length=255), nullable=True)
            )
            batch_op.add_column(
                sa.Column("methodology", sa.String(length=160), nullable=True)
            )
            batch_op.add_column(
                sa.Column("verification_state", sa.String(length=40), nullable=True)
            )
            batch_op.add_column(
                sa.Column(
                    "biogenic_co2_memo_per_unit",
                    sa.Numeric(precision=18, scale=6),
                    nullable=True,
                )
            )

        with op.batch_alter_table("upgrade_options") as batch_op:
            batch_op.alter_column(
                "upfront_cost_inr",
                existing_type=sa.Numeric(precision=18, scale=2),
                nullable=True,
            )
            batch_op.add_column(sa.Column("action_type", sa.String(length=40), nullable=True))
            batch_op.add_column(
                sa.Column(
                    "is_zero_investment_candidate",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
            batch_op.add_column(
                sa.Column(
                    "is_mandatory",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
            batch_op.add_column(sa.Column("lead_time_days", sa.Integer(), nullable=True))
            batch_op.add_column(sa.Column("deadline_date", sa.Date(), nullable=True))
            batch_op.add_column(
                sa.Column("downtime_hours", sa.Numeric(precision=10, scale=2), nullable=True)
            )
            batch_op.add_column(sa.Column("production_impact_note", sa.Text(), nullable=True))
            batch_op.add_column(sa.Column("risks_note", sa.Text(), nullable=True))
            batch_op.add_column(
                sa.Column("implementation_steps_json", sa.JSON(), nullable=True)
            )
            batch_op.add_column(sa.Column("required_inputs_json", sa.JSON(), nullable=True))
            batch_op.add_column(sa.Column("verification_method", sa.Text(), nullable=True))
            batch_op.add_column(sa.Column("resource_caps_json", sa.JSON(), nullable=True))
            batch_op.add_column(
                sa.Column("compatibility_group", sa.String(length=120), nullable=True)
            )
            batch_op.add_column(sa.Column("avoided_fuel_json", sa.JSON(), nullable=True))
            batch_op.add_column(sa.Column("avoided_material_json", sa.JSON(), nullable=True))
            batch_op.add_column(
                sa.Column(
                    "payback_ceiling_months",
                    sa.Numeric(precision=10, scale=2),
                    nullable=True,
                )
            )
            batch_op.add_column(
                sa.Column(
                    "is_tariff_shift_only",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )

        with op.batch_alter_table("scenarios") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "target_tco2e_reduction",
                    sa.Numeric(precision=18, scale=6),
                    nullable=True,
                )
            )
            batch_op.add_column(
                sa.Column("baseline_snapshot_id", sa.String(length=36), nullable=True)
            )
            batch_op.add_column(sa.Column("solver_status", sa.String(length=40), nullable=True))
            batch_op.add_column(sa.Column("is_globally_optimal", sa.Boolean(), nullable=True))
            batch_op.add_column(sa.Column("constraints_json", sa.JSON(), nullable=True))
            batch_op.add_column(sa.Column("evidence_versions_json", sa.JSON(), nullable=True))
            batch_op.create_foreign_key(
                op.f("fk_scenarios_baseline_snapshot_id_calculation_snapshots"),
                "calculation_snapshots",
                ["baseline_snapshot_id"],
                ["id"],
                ondelete="SET NULL",
            )
            batch_op.drop_constraint(
                op.f("ck_scenarios_scenario_objective"),
                type_="check",
            )
            batch_op.create_check_constraint(
                op.f("ck_scenarios_scenario_objective"),
                _NEW_SCENARIO_OBJECTIVE_CHECK,
            )

        op.create_table(
            "anomaly_reviews",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("org_id", sa.String(length=36), nullable=False),
            sa.Column("facility_id", sa.String(length=36), nullable=False),
            sa.Column("period_id", sa.String(length=36), nullable=True),
            sa.Column("alert_key", sa.String(length=200), nullable=False),
            sa.Column("metric_type", sa.String(length=80), nullable=False),
            sa.Column(
                "severity",
                _enum(["info", "warning", "critical"], "anomaly_severity", 24),
                nullable=False,
            ),
            sa.Column(
                "status",
                _enum(
                    ["open", "acknowledged", "resolved", "dismissed"],
                    "anomaly_review_status",
                    24,
                ),
                nullable=False,
            ),
            sa.Column("observed_value", sa.String(length=120), nullable=True),
            sa.Column("expected_value", sa.String(length=120), nullable=True),
            sa.Column("method", sa.String(length=120), nullable=False),
            sa.Column("evidence_ids_json", sa.JSON(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(
                ["facility_id"],
                ["facilities.id"],
                name=op.f("fk_anomaly_reviews_facility_id_facilities"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["org_id"],
                ["organisations.id"],
                name=op.f("fk_anomaly_reviews_org_id_organisations"),
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["period_id"],
                ["reporting_periods.id"],
                name=op.f("fk_anomaly_reviews_period_id_reporting_periods"),
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["reviewed_by_user_id"],
                ["users.id"],
                name=op.f("fk_anomaly_reviews_reviewed_by_user_id_users"),
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id", name=op.f("pk_anomaly_reviews")),
            sa.UniqueConstraint("org_id", "alert_key", name="uq_anomaly_reviews_org_alert_key"),
        )
        op.create_index(
            op.f("ix_anomaly_reviews_facility_id"),
            "anomaly_reviews",
            ["facility_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_anomaly_reviews_org_id"),
            "anomaly_reviews",
            ["org_id"],
            unique=False,
        )
        op.create_index(
            op.f("ix_anomaly_reviews_period_id"),
            "anomaly_reviews",
            ["period_id"],
            unique=False,
        )
        op.create_index(
            "ix_anomaly_reviews_scope",
            "anomaly_reviews",
            ["org_id", "facility_id", "period_id"],
            unique=False,
        )


def downgrade() -> None:
    with _sqlite_disable_foreign_keys():
        op.drop_table("anomaly_reviews")

        with op.batch_alter_table("scenarios") as batch_op:
            batch_op.drop_constraint(
                op.f("ck_scenarios_scenario_objective"),
                type_="check",
            )
            batch_op.create_check_constraint(
                op.f("ck_scenarios_scenario_objective"),
                _OLD_SCENARIO_OBJECTIVE_CHECK,
            )
            batch_op.drop_constraint(
                op.f("fk_scenarios_baseline_snapshot_id_calculation_snapshots"),
                type_="foreignkey",
            )
            batch_op.drop_column("evidence_versions_json")
            batch_op.drop_column("constraints_json")
            batch_op.drop_column("is_globally_optimal")
            batch_op.drop_column("solver_status")
            batch_op.drop_column("baseline_snapshot_id")
            batch_op.drop_column("target_tco2e_reduction")

        with op.batch_alter_table("upgrade_options") as batch_op:
            batch_op.drop_column("is_tariff_shift_only")
            batch_op.drop_column("payback_ceiling_months")
            batch_op.drop_column("avoided_material_json")
            batch_op.drop_column("avoided_fuel_json")
            batch_op.drop_column("compatibility_group")
            batch_op.drop_column("resource_caps_json")
            batch_op.drop_column("verification_method")
            batch_op.drop_column("required_inputs_json")
            batch_op.drop_column("implementation_steps_json")
            batch_op.drop_column("risks_note")
            batch_op.drop_column("production_impact_note")
            batch_op.drop_column("downtime_hours")
            batch_op.drop_column("deadline_date")
            batch_op.drop_column("lead_time_days")
            batch_op.drop_column("is_mandatory")
            batch_op.drop_column("is_zero_investment_candidate")
            batch_op.drop_column("action_type")
            batch_op.alter_column(
                "upfront_cost_inr",
                existing_type=sa.Numeric(precision=18, scale=2),
                nullable=False,
            )

        with op.batch_alter_table("factor_versions") as batch_op:
            batch_op.drop_column("biogenic_co2_memo_per_unit")
            batch_op.drop_column("verification_state")
            batch_op.drop_column("methodology")
            batch_op.drop_column("conversion_note")
            batch_op.drop_column("conversion_factor")
            batch_op.drop_column("original_unit")
            batch_op.drop_column("page_or_table")

        with op.batch_alter_table("activity_records") as batch_op:
            batch_op.drop_column("estimation_status")
            batch_op.drop_column("unit_conversion_note")
            batch_op.drop_column("entry_method")

        with op.batch_alter_table("reporting_periods") as batch_op:
            batch_op.drop_column("expected_evidence_json")
            batch_op.drop_column("product_mix_note")
            batch_op.drop_column("boundary_note")
            batch_op.drop_column("revenue_inr")

        with op.batch_alter_table("facilities") as batch_op:
            batch_op.drop_column("expected_evidence_json")
