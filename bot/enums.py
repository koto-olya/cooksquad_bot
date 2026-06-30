import enum


class DishScope(str, enum.Enum):
    PERSONAL = "personal"
    COMMUNITY = "community"


class DishSourceType(str, enum.Enum):
    YOUTUBE = "youtube"
    WEBSITE = "website"
    TEXT = "text"


class DishStatus(str, enum.Enum):
    QUEUED = "queued"
    SCHEDULED = "scheduled"
    COOKED = "cooked"
    CANCELLED = "cancelled"


class EventStatus(str, enum.Enum):
    PLANNED = "planned"
    ACTIVE = "active"
    DONE = "done"
    CANCELLED = "cancelled"
