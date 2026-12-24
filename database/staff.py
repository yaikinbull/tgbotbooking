from dataclasses import dataclass

from sqlalchemy import text


@dataclass(frozen=True)
class Access:
    role: str
    master_id: int | None = None


def access(conn, actor: int, owner: int | None) -> Access:
    if actor == owner:
        return Access("owner")
    staff = conn.execute(text("""
        SELECT role, master_id FROM staff WHERE user_id=:actor FOR SHARE
    """), dict(actor=actor)).first()
    return Access(*staff) if staff else Access("client")


def audit(conn, actor, role, action, target):
    conn.execute(text("""
        INSERT INTO audit_log(actor_id,role,action,target) VALUES (:actor,:role,:action,:target)
    """), dict(actor=actor, role=role, action=action, target=target))
