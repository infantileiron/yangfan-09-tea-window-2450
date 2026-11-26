from enum import Enum


class Role(str, Enum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    VIEWER = "viewer"


class Stage(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Decision(str, Enum):
    APPROVE = "approve"
    HOLD = "hold"


class Room(str, Enum):
    FIRST = "first"
    SECOND = "second"


ROOM_LABELS = {Room.FIRST.value: "第一试样室", Room.SECOND.value: "第二试样室"}
