import csv
import io
import os
from typing import List

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from .db import get_session, init_db
from .models import Comment, Job, JobItem
from .schemas import JobCreateRequest, JobItemOut, JobOut
from .worker import detect_platform, submit_item

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

MAX_URLS_PER_JOB = 50

app = FastAPI(title="Comment Scraper")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


def _job_to_out(job: Job, items: List[JobItem]) -> JobOut:
    return JobOut(
        id=job.id,
        status=job.status,
        total_urls=job.total_urls,
        completed_urls=job.completed_urls,
        created_at=job.created_at.isoformat(),
        items=[
            JobItemOut(
                id=i.id,
                url=i.url,
                platform=i.platform,
                status=i.status,
                error=i.error,
                comment_count=i.comment_count,
            )
            for i in items
        ],
    )


@app.post("/api/jobs", response_model=JobOut)
def create_job(req: JobCreateRequest, session: Session = Depends(get_session)):
    urls = [u.strip() for u in req.urls if u.strip()]
    if not urls:
        raise HTTPException(400, "No URLs provided")
    if len(urls) > MAX_URLS_PER_JOB:
        raise HTTPException(400, f"Max {MAX_URLS_PER_JOB} URLs per job")

    job = Job(total_urls=len(urls))
    session.add(job)
    session.commit()
    session.refresh(job)

    items = []
    for url in urls:
        item = JobItem(job_id=job.id, url=url, platform=detect_platform(url))
        session.add(item)
        items.append(item)
    session.commit()
    for item in items:
        session.refresh(item)

    for item in items:
        submit_item(item.id)

    return _job_to_out(job, items)


@app.get("/api/jobs", response_model=List[JobOut])
def list_jobs(session: Session = Depends(get_session)):
    jobs = session.exec(select(Job).order_by(Job.created_at.desc())).all()
    out = []
    for job in jobs:
        items = session.exec(select(JobItem).where(JobItem.job_id == job.id)).all()
        out.append(_job_to_out(job, items))
    return out


@app.get("/api/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, session: Session = Depends(get_session)):
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    items = session.exec(select(JobItem).where(JobItem.job_id == job.id)).all()
    return _job_to_out(job, items)


@app.get("/api/jobs/{job_id}/download")
def download_job(job_id: int, session: Session = Depends(get_session)):
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    items = session.exec(select(JobItem).where(JobItem.job_id == job.id)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["url", "platform", "comment_id", "author", "text", "published", "likes", "reply_count", "is_reply"]
    )
    for item in items:
        item_comments = session.exec(select(Comment).where(Comment.job_item_id == item.id)).all()
        for c in item_comments:
            writer.writerow(
                [item.url, item.platform, c.comment_id, c.author, c.text, c.published, c.likes, c.reply_count, c.is_reply]
            )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=job_{job_id}_comments.csv"},
    )


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
