from organizations.models import AuditLog

def record_audit_event(user,event_type,organization=None,metadata=None):
    """
    Creates an audit log entry for an important application event.
    Args:
        user: User who performed the action.
        event_type: Type of event being recorded.
        organization: Organization associated with the event.
        metadata: Additional information about the event.

    Returns:
        The created AuditLog instance
    """
    # separate file because if you later change how audit logs are created, you only need to update the service rather than every view
    #JSONField allows us to store different structured information without creating separate database columns for every event.

    audit_log = AuditLog.objects.create(user=user,event_type=event_type,organization=organization,
        metadata=metadata or {}
    )
    return audit_log