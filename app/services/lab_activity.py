from app import db
from app.models import LabActivityLog


def record_lab_activity(
    event_type,
    summary,
    actor_id=None,
    sample_id=None,
    test_result_id=None,
):
    """Add an immutable lab workflow event to the caller's transaction."""
    entry = LabActivityLog(
        event_type=event_type,
        summary=summary,
        actor_id=actor_id,
        sample_id=sample_id,
        test_result_id=test_result_id,
    )
    db.session.add(entry)
    return entry
