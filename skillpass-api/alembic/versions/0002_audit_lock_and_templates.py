"""lock audit_logs and seed system templates

Revision ID: 0002
Revises: 001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "001"
branch_labels = None
depends_on = None


def _f(key, label, type_="string", required=True, shareable=True):
    return {"key": key, "label": label, "type": type_, "required": required, "shareable": shareable}


SYSTEM_TEMPLATES = [
    {
        "name": "Academic course completion",
        "vc_type": "CourseCompletionCredential",
        "description": "A student completed a course at an academic institution.",
        "schema_json": {
            "evidence_required": False,
            "fields": [
                _f("student_name", "Student name"),
                _f("course_title", "Course title"),
                _f("course_code", "Course code", required=False),
                _f("grade", "Grade", required=False),
                _f("completion_date", "Completion date", "date"),
                _f("student_number", "Student number", required=False, shareable=False),
            ],
        },
    },
    {
        "name": "Professional skill certificate",
        "vc_type": "SkillCertificateCredential",
        "description": "A professional attests that a person holds a skill at a stated level.",
        "schema_json": {
            "evidence_required": True,
            "fields": [
                _f("student_name", "Name"),
                _f("skill", "Skill"),
                _f("level", "Level"),
                _f("assessment_score", "Assessment score (0-100)", "integer", required=False),
                _f("certified_date", "Certified on", "date"),
            ],
        },
    },
    {
        "name": "Workshop attendance",
        "vc_type": "WorkshopAttendanceCredential",
        "description": "A person attended a workshop or training event.",
        "schema_json": {
            "evidence_required": False,
            "fields": [
                _f("student_name", "Attendee name"),
                _f("workshop_title", "Workshop title"),
                _f("hours", "Hours attended", "integer", required=False),
                _f("date_attended", "Date attended", "date"),
            ],
        },
    },
    {
        "name": "Bootcamp completion",
        "vc_type": "BootcampCompletionCredential",
        "description": "A student completed a bootcamp programme.",
        "schema_json": {
            "evidence_required": True,
            "fields": [
                _f("student_name", "Student name"),
                _f("program_name", "Programme"),
                _f("cohort", "Cohort", required=False),
                _f("final_grade", "Final grade", required=False),
                _f("completion_date", "Completion date", "date"),
            ],
        },
    },
]


def upgrade() -> None:
    # audit_logs is append-only, including TRUNCATE.
    op.execute(
        """
        CREATE FUNCTION audit_logs_reject_change() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs is append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_no_update_delete
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_reject_change();
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_no_truncate
        BEFORE TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_reject_change();
        """
    )

    templates = sa.table(
        "templates",
        sa.column("name", sa.String),
        sa.column("vc_type", sa.String),
        sa.column("description", sa.Text),
        sa.column("schema_json", postgresql.JSONB),
        sa.column("is_system", sa.Boolean),
    )
    op.bulk_insert(templates, [{**t, "is_system": True} for t in SYSTEM_TEMPLATES])


def downgrade() -> None:
    op.execute("DELETE FROM templates WHERE is_system AND issuer_id IS NULL")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update_delete ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_reject_change()")
