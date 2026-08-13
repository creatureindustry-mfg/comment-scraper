import datetime as dt
from typing import Optional

from sqlmodel import SQLModel, Field


class Job(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    status: str = Field(default="pending")  # pending, running, done
    total_urls: int = 0
    completed_urls: int = 0
    created_at: dt.datetime = Field(default_factory=dt.datetime.utcnow)


class JobItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    url: str
    platform: str  # youtube, instagram, unknown
    status: str = Field(default="pending")  # pending, running, done, error
    error: Optional[str] = None
    comment_count: int = 0


class Comment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    job_item_id: int = Field(foreign_key="jobitem.id", index=True)
    comment_id: str = ""
    author: str = ""
    text: str = ""
    published: str = ""
    likes: str = ""
    reply_count: str = ""
    is_reply: bool = False
