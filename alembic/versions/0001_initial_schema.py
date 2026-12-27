"""Initial database schema matching all SQLAlchemy models.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("sector", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("ticker"),
    )
    op.create_index("ix_companies_ticker", "companies", ["ticker"], unique=True)

    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False, server_default="viewer"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "filings",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("company_id", sa.BigInteger(), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("accession_number", sa.String(length=64), nullable=True),
        sa.Column("form_type", sa.String(length=16), nullable=False),
        sa.Column("filing_date", sa.Date(), nullable=True),
        sa.Column("revenue", sa.Numeric(), nullable=True),
        sa.Column("net_income", sa.Numeric(), nullable=True),
        sa.Column("risk_factors", sa.Text(), nullable=True),
        sa.Column("mda", sa.Text(), nullable=True),
        sa.Column("raw_source_url", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("accession_number"),
    )
    op.create_index("ix_filings_company_id", "filings", ["company_id"])

    op.create_table(
        "transcript_chunks",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("company_id", sa.BigInteger(), sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("transcript_date", sa.Date(), nullable=True),
        sa.Column("speaker", sa.String(length=255), nullable=True),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding_id", sa.String(length=255), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_transcript_chunks_company_id", "transcript_chunks", ["company_id"])

    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("task_id", sa.String(length=128), nullable=False),
        sa.Column(
            "user_id",
            sa.BigInteger(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("cik", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("recommendation", sa.String(length=16), nullable=True),
        sa.Column("confidence", sa.Numeric(), nullable=True),
        sa.Column("rounds", sa.Integer(), nullable=True),
        sa.Column("committee_feedback", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("result_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("task_id"),
    )
    op.create_index("ix_reports_task_id", "reports", ["task_id"], unique=True)
    op.create_index("ix_reports_user_id", "reports", ["user_id"])
    op.create_index("ix_reports_ticker", "reports", ["ticker"])

    op.create_table(
        "citations",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "report_id",
            sa.BigInteger(),
            sa.ForeignKey("reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("claim_text", sa.Text(), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        sa.Column("source_document", sa.String(length=128), nullable=True),
        sa.Column("section_name", sa.String(length=128), nullable=True),
        sa.Column("chunk_id", sa.String(length=255), nullable=True),
        sa.Column("confidence", sa.Numeric(), nullable=True),
    )
    op.create_index("ix_citations_report_id", "citations", ["report_id"])
    op.create_index("ix_citations_chunk_id", "citations", ["chunk_id"])

    op.create_table(
        "financial_metrics",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "company_id",
            sa.BigInteger(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("metric_name", sa.String(length=128), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=False),
        sa.Column("period_end_date", sa.Date(), nullable=False),
        sa.Column("filing_type", sa.String(length=10), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
    )
    op.create_index("ix_financial_metrics_metric_name", "financial_metrics", ["metric_name"])

    op.create_table(
        "portfolios",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
    )

    op.create_table(
        "portfolio_assets",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "portfolio_id",
            sa.BigInteger(),
            sa.ForeignKey("portfolios.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("ticker", sa.String(length=16), nullable=False),
        sa.Column("weight", sa.Numeric(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("portfolio_assets")
    op.drop_table("portfolios")
    op.drop_index("ix_financial_metrics_metric_name", table_name="financial_metrics")
    op.drop_table("financial_metrics")
    op.drop_index("ix_citations_chunk_id", table_name="citations")
    op.drop_index("ix_citations_report_id", table_name="citations")
    op.drop_table("citations")
    op.drop_index("ix_reports_ticker", table_name="reports")
    op.drop_index("ix_reports_user_id", table_name="reports")
    op.drop_index("ix_reports_task_id", table_name="reports")
    op.drop_table("reports")
    op.drop_index("ix_transcript_chunks_company_id", table_name="transcript_chunks")
    op.drop_table("transcript_chunks")
    op.drop_index("ix_filings_company_id", table_name="filings")
    op.drop_table("filings")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    op.drop_index("ix_companies_ticker", table_name="companies")
    op.drop_table("companies")
