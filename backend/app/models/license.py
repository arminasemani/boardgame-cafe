import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from app.core.database import Base


class LicenseState(Base):
    """
    وضعیت لایسنس فعال نصب و زمان آخرین بررسی معتبر (ضد بازگردانی ساعت سیستم).
    تنها یک ردیف فعال (id=1) برای هر نصب نگهداری می‌شود.
    """
    __tablename__ = "license_state"

    id = Column(Integer, primary_key=True, index=True)
    installation_id = Column(String(64), nullable=False, unique=True, index=True)
    license_token = Column(Text, nullable=True)
    license_id = Column(String(64), nullable=True, index=True)
    product_id = Column(String(100), nullable=True)
    customer_id = Column(String(100), nullable=True)
    customer_name = Column(String(200), nullable=True)
    issued_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)

    # Anti-rollback persisted watermark
    last_seen_utc = Column(DateTime, nullable=True)
    watermark_mac = Column(String(128), nullable=True)
    clock_tampered = Column(Boolean, default=False, nullable=False)
    tamper_detected_at = Column(DateTime, nullable=True)
    tamper_reason = Column(String(500), nullable=True)

    activated_at = Column(DateTime, nullable=True)
    activated_by = Column(String(100), nullable=True)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)


class LicenseAuditLog(Base):
    """
    لاگ ممیزی رویدادهای لایسنس (فعال‌سازی، تمدید، خطای امضا، تشخیص دستکاری ساعت و بازیابی).
    """
    __tablename__ = "license_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(60), nullable=False, index=True)
    status = Column(String(40), nullable=False)
    license_id = Column(String(64), nullable=True)
    actor_username = Column(String(100), nullable=True)
    client_ip = Column(String(64), nullable=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False, index=True)
