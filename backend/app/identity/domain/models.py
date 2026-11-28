from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: UUID
    session_id: UUID
    email: str
    expires_at: datetime


@dataclass(frozen=True)
class User:
    id: UUID
    display_name: str
    email: str
    active: bool
