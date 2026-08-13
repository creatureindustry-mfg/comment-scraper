from typing import List, Optional

from pydantic import BaseModel


class JobCreateRequest(BaseModel):
    urls: List[str]


class JobItemOut(BaseModel):
    id: int
    url: str
    platform: str
    status: str
    error: Optional[str] = None
    comment_count: int


class JobOut(BaseModel):
    id: int
    status: str
    total_urls: int
    completed_urls: int
    created_at: str
    items: List[JobItemOut] = []
