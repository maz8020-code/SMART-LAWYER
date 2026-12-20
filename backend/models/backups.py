from datetime import datetime
from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from backend.core.database import Base
from backend.models.core import new_uuid, utcnow


class BackupRecord(Base):
    """Local Encrypted Backup & Recovery Log (Section 34)."""

    __tablename__ = "backup_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    backup_type: Mapped[str] = mapped_column(String(24), nullable=False, default="MANUAL")
    destination_path: Mapped[str] = mapped_column(Text, nullable=False)
    archive_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    encryption_algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="AES-256-GCM")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_restore_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
