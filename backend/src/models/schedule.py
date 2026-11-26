from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base, new_id, utcnow


class Schedule(Base):
    """One supplementary-tasting schedule per successful calculation run."""

    __tablename__ = "schedules"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), unique=True, index=True)
    actor: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ScheduleReport(Base):
    """A sample room's reported candidates and empty seats."""

    __tablename__ = "schedule_reports"
    __table_args__ = (UniqueConstraint("schedule_id", "room", name="one_report_per_room"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    schedule_id: Mapped[str] = mapped_column(ForeignKey("schedules.id"), index=True)
    room: Mapped[str] = mapped_column(String(20))
    seats: Mapped[int] = mapped_column()
    candidates: Mapped[list] = mapped_column(JSON)
    reporter: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ScheduleClaim(Base):
    """A cup a sample room has drawn. One cup and one process sit at most once per schedule."""

    __tablename__ = "schedule_claims"
    __table_args__ = (
        UniqueConstraint("schedule_id", "sample_id", name="one_cup_per_schedule"),
        UniqueConstraint("schedule_id", "process", name="one_process_per_schedule"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    schedule_id: Mapped[str] = mapped_column(ForeignKey("schedules.id"), index=True)
    room: Mapped[str] = mapped_column(String(20))
    sample_id: Mapped[str] = mapped_column(String(120))
    process: Mapped[str] = mapped_column(String(120))
    conditions: Mapped[list] = mapped_column(JSON)
    cell: Mapped[list] = mapped_column(JSON)
    support_delta_log: Mapped[float] = mapped_column(Float)
    adds_blank: Mapped[bool] = mapped_column(default=False)
    claimed_by: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    def cell_tuple(self) -> tuple[int, int, int]:
        return tuple(int(value) for value in self.cell)

    def taken(self):
        from src.business.scheduling import Taken

        return Taken(self.sample_id, self.process, self.cell_tuple(), bool(self.adds_blank))
