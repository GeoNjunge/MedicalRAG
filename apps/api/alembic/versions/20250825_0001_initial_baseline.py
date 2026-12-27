"""Initial baseline schema for jobs and job_event_outbox.

Revision ID: 20250825_0001
Revises:
Create Date: 2026-08-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20250825_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("patient_id", sa.Text(), nullable=False),
        sa.Column("input_type", sa.String(), nullable=False),
        sa.Column("file_url", sa.String(), nullable=True),
        sa.Column("original_filename", sa.Text(), nullable=True),
        sa.Column("file_hash", sa.String(), nullable=True),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("model_version", sa.String(), nullable=True),
        sa.Column("worker_id", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("diseases_json", sa.Text(), nullable=True),
        sa.Column("labs_json", sa.Text(), nullable=True),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("token_metrics_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("last_retry_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_path"),
    )
    op.create_index("ix_jobs_status", "jobs", ["status"], unique=False)

    op.create_table(
        "job_event_outbox",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("publish_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_job_event_outbox_job_id", "job_event_outbox", ["job_id"], unique=False)
    op.create_index("ix_job_event_outbox_event_type", "job_event_outbox", ["event_type"], unique=False)
    op.create_index("ix_job_event_outbox_published", "job_event_outbox", ["published"], unique=False)
    op.create_index("ix_job_event_outbox_created_at", "job_event_outbox", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_job_event_outbox_created_at", table_name="job_event_outbox")
    op.drop_index("ix_job_event_outbox_published", table_name="job_event_outbox")
    op.drop_index("ix_job_event_outbox_event_type", table_name="job_event_outbox")
    op.drop_index("ix_job_event_outbox_job_id", table_name="job_event_outbox")
    op.drop_table("job_event_outbox")
    op.drop_index("ix_jobs_status", table_name="jobs")
    op.drop_table("jobs")
