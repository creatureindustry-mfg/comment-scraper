import traceback
from concurrent.futures import ThreadPoolExecutor

from sqlmodel import Session, select

from .db import engine
from .models import Job, JobItem, Comment
from .scrapers.youtube import scrape_youtube
from .scrapers.instagram import scrape_instagram

MAX_CONCURRENCY = 2
_executor = ThreadPoolExecutor(max_workers=MAX_CONCURRENCY)


def detect_platform(url: str) -> str:
    u = url.lower()
    if "youtube.com" in u or "youtu.be" in u:
        return "youtube"
    if "instagram.com" in u:
        return "instagram"
    return "unknown"


def _update_job_progress(job_id: int):
    with Session(engine) as session:
        job = session.get(Job, job_id)
        if job is None:
            return
        items = session.exec(select(JobItem).where(JobItem.job_id == job_id)).all()
        completed = sum(1 for i in items if i.status in ("done", "error"))
        job.completed_urls = completed
        job.status = "done" if completed == len(items) else "running"
        session.add(job)
        session.commit()


def _process_item(item_id: int):
    with Session(engine) as session:
        item = session.get(JobItem, item_id)
        if item is None:
            return
        url = item.url
        platform = item.platform
        job_id = item.job_id
        item.status = "running"
        session.add(item)
        session.commit()

    try:
        if platform == "youtube":
            results = scrape_youtube(url, max_comments=300)
        elif platform == "instagram":
            results = scrape_instagram(url, max_comments=300)
        else:
            raise ValueError(f"Unsupported/unrecognized platform for URL: {url}")

        with Session(engine) as session:
            item = session.get(JobItem, item_id)
            for r in results:
                session.add(Comment(job_item_id=item_id, **r))
            item.status = "done"
            item.comment_count = len(results)
            session.add(item)
            session.commit()

    except Exception as exc:
        traceback.print_exc()
        with Session(engine) as session:
            item = session.get(JobItem, item_id)
            item.status = "error"
            item.error = str(exc)[:500]
            session.add(item)
            session.commit()

    _update_job_progress(job_id)


def submit_item(item_id: int):
    _executor.submit(_process_item, item_id)
