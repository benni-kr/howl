from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import case
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Issue
from backend.schemas import IssueCreate, IssueResponse, IssueUpdate
from backend.services.identity import Actor, require
from backend.services.notification_service import send_discord_notification

reporter = require("player", "guest", "admin")
moderator = require("admin")
router = APIRouter()


@router.get("/", response_model=list[IssueResponse])
def get_issues(actor: Actor = Depends(reporter), db: Session = Depends(get_db)):
    status_order = case(
        (Issue.status == "open", 1),
        (Issue.status == "in_progress", 2),
        (Issue.status == "closed", 3),
        else_=4,
    )
    return db.query(Issue).order_by(status_order, Issue.created_at.desc()).all()


@router.post("/", response_model=IssueResponse)
def create_issue(
    issue_in: IssueCreate,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(reporter),
    db: Session = Depends(get_db),
):
    new_issue = Issue(
        type=issue_in.type,
        description=issue_in.description,
        influenced_runs=issue_in.influenced_runs,
        created_by=actor.alias,
    )
    db.add(new_issue)
    db.commit()
    db.refresh(new_issue)

    background_tasks.add_task(send_discord_notification, new_issue)

    return new_issue


@router.patch("/{issue_id}", response_model=IssueResponse)
def update_issue(
    issue_id: int,
    issue_in: IssueUpdate,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(moderator),
    db: Session = Depends(get_db),
):
    issue = db.query(Issue).filter(Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    is_reopened = False

    if issue_in.type is not None:
        issue.type = issue_in.type
    if issue_in.description is not None:
        issue.description = issue_in.description
    if issue_in.influenced_runs is not None:
        issue.influenced_runs = issue_in.influenced_runs
    if issue_in.status is not None:
        if issue.status == "closed" and issue_in.status == "open":
            is_reopened = True
        issue.status = issue_in.status

    issue.last_changed_by = actor.alias

    db.commit()
    db.refresh(issue)

    if is_reopened:
        background_tasks.add_task(send_discord_notification, issue, is_reopen=True)

    return issue


@router.delete("/{issue_id}", response_model=dict)
def delete_issue(issue_id: int, actor: Actor = Depends(moderator), db: Session = Depends(get_db)):
    issue = db.query(Issue).filter(Issue.id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    db.delete(issue)
    db.commit()
    return {"detail": "Issue deleted successfully"}
