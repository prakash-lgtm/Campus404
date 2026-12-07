from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Optional
import time

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import httpx
from pydantic import BaseModel, Field
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from logic import check_admin_credentials, evaluate_local_contract

BASE_DIR = Path(__file__).resolve().parent

# ==========================================
# 1. DATABASE CONFIGURATION
# ==========================================
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./campus404.db")


def create_engine_with_retry(url: str, retries: int = 10, delay: int = 3):
    """Create SQLAlchemy engine with startup retry for containerized MySQL."""
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})

    for attempt in range(1, retries + 1):
        try:
            eng = create_engine(url, pool_pre_ping=True)
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            print(f"[Campus404] Database connected on attempt {attempt}")
            return eng
        except Exception as e:
            print(f"[Campus404] DB not ready (attempt {attempt}/{retries}): {e}")
            if attempt < retries:
                time.sleep(delay)
    raise RuntimeError("[Campus404] Could not connect to database after retries.")


engine = create_engine_with_retry(DATABASE_URL)
Base = declarative_base()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# ==========================================
# 2. MODELS
# ==========================================
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True)
    total_xp = Column(Integer, default=0)
    is_admin = Column(Boolean, default=False)
    is_banned = Column(Boolean, default=False)
    progress = relationship("UserProgress", back_populates="user")
    submissions = relationship("Submission", back_populates="user")


class Lab(Base):
    __tablename__ = "labs"
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    description = Column(Text)
    levels = relationship("Level", back_populates="lab", cascade="all, delete-orphan")


class Level(Base):
    __tablename__ = "levels"
    id = Column(Integer, primary_key=True)
    lab_id = Column(Integer, ForeignKey("labs.id"))
    order_number = Column(Integer)
    title = Column(String(100))
    broken_code = Column(Text)
    expected_output = Column(String(200))
    hint_text = Column(Text)
    official_solution = Column(Text)
    is_published = Column(Boolean, default=False)
    lab = relationship("Lab", back_populates="levels")
    user_progress = relationship("UserProgress", back_populates="level")
    submissions = relationship("Submission", back_populates="level")


class Submission(Base):
    __tablename__ = "submissions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    level_id = Column(Integer, ForeignKey("levels.id"))
    submitted_code = Column(Text)
    status = Column(String(50))
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    user = relationship("User", back_populates="submissions")
    level = relationship("Level", back_populates="submissions")


class Badge(Base):
    __tablename__ = "badges"
    id = Column(Integer, primary_key=True)
    name = Column(String(100))
    image_url = Column(String(255))
    required_xp = Column(Integer)


class UserProgress(Base):
    __tablename__ = "user_progress"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    level_id = Column(Integer, ForeignKey("levels.id"))
    is_completed = Column(Boolean, default=False)
    failed_attempts = Column(Integer, default=0)
    user = relationship("User", back_populates="progress")
    level = relationship("Level", back_populates="user_progress")


def seed_default_data(db: Session) -> None:
    if db.query(Lab).count() > 0:
        return
    python_lab = Lab(
        name="Python Debugging Lab",
        description="Fix syntax, scoping, and logic bugs across core Python fundamentals.",
    )
    db.add(python_lab)
    db.flush()
    db.add_all(
        [
            Level(
                lab_id=python_lab.id,
                order_number=1,
                title="Fix Print Syntax",
                broken_code="print Hello World",
                expected_output="Hello World",
                hint_text="In Python 3, print is a function and strings must be enclosed in quotes.",
                official_solution='print("Hello World")',
                is_published=True,
            ),
            Level(
                lab_id=python_lab.id,
                order_number=2,
                title="Fix Loop Colon & Indentation",
                broken_code="arr = [4, 7, 2, 9, 5]\nlargest = arr[0]\nfor i in arr\nif i > largest:\nlargest = i\nprint(largest)",
                expected_output="9",
                hint_text="Add a colon after the for header and indent the loop body consistently.",
                official_solution="arr = [4, 7, 2, 9, 5]\nlargest = arr[0]\nfor i in arr:\n    if i > largest:\n        largest = i\nprint(largest)",
                is_published=True,
            ),
        ]
    )
    db.commit()


def init_db() -> None:
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        seed_default_data(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


# ==========================================
# 3. FASTAPI & SECURITY SETUP
# ==========================================
app = FastAPI(title="Campus404 API", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
security = HTTPBasic(auto_error=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def require_admin(
    credentials: Optional[HTTPBasicCredentials] = Depends(security),
) -> str:
    ok, reason = check_admin_credentials(
        credentials.username if credentials else None,
        credentials.password if credentials else None,
    )
    if not ok and reason == "unconfigured":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin authentication is not configured (set ADMIN_PASSWORD).",
        )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def evaluate_submission(level: Level, source_code: str) -> tuple[bool, str, str]:
    """Evaluate student submission via Judge0 when JUDGE0_URL is set, else deterministic contract check."""
    judge0_url = os.getenv("JUDGE0_URL", "").strip()
    if judge0_url:
        try:
            resp = httpx.post(
                f"{judge0_url.rstrip('/')}/submissions?base64_encoded=false&wait=true",
                json={
                    "source_code": source_code,
                    "language_id": 71,
                    "expected_output": f"{level.expected_output}\n",
                },
                timeout=10.0,
            )
            resp.raise_for_status()
            payload = resp.json()
            status_obj = payload.get("status", {})
            passed = status_obj.get("id") == 3
            return (
                passed,
                status_obj.get("description", "Wrong Answer"),
                payload.get("stdout") or payload.get("stderr") or payload.get("compile_output") or "",
            )
        except Exception:
            pass

    return evaluate_local_contract(
        source_code=source_code,
        official_solution=level.official_solution,
        expected_output=level.expected_output,
    )


class SubmissionRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    level_id: int
    source_code: str = Field(..., min_length=1)


# ==========================================
# 4. STUDENT / PUBLIC API ENDPOINTS
# ==========================================
@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.get("/labs")
def list_labs(db: Session = Depends(get_db)):
    labs = db.query(Lab).all()
    return [
        {
            "id": lab.id,
            "name": lab.name,
            "description": lab.description,
            "level_count": sum(1 for lvl in lab.levels if lvl.is_published),
        }
        for lab in labs
    ]


@app.get("/labs/{lab_id}/levels")
def list_lab_levels(lab_id: int, db: Session = Depends(get_db)):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise HTTPException(status_code=404, detail="Lab not found")
    levels = (
        db.query(Level)
        .filter(Level.lab_id == lab_id, Level.is_published.is_(True))
        .order_by(Level.order_number)
        .all()
    )
    return [
        {
            "id": lvl.id,
            "lab_id": lvl.lab_id,
            "order_number": lvl.order_number,
            "title": lvl.title,
            "broken_code": lvl.broken_code,
            "expected_output": lvl.expected_output,
        }
        for lvl in levels
    ]


@app.post("/submissions")
def submit_solution(payload: SubmissionRequest, db: Session = Depends(get_db)):
    username = payload.username.strip()
    user = db.query(User).filter(User.username == username).first()
    if not user:
        user = User(username=username, total_xp=0)
        db.add(user)
        db.flush()
    if user.is_banned:
        raise HTTPException(status_code=403, detail="User account is banned")

    level = db.query(Level).filter(Level.id == payload.level_id, Level.is_published.is_(True)).first()
    if not level:
        raise HTTPException(status_code=404, detail="Level not found")

    progress = (
        db.query(UserProgress)
        .filter(UserProgress.user_id == user.id, UserProgress.level_id == level.id)
        .first()
    )
    if not progress:
        progress = UserProgress(user_id=user.id, level_id=level.id, is_completed=False, failed_attempts=0)
        db.add(progress)
        db.flush()

    passed, status_label, output = evaluate_submission(level, payload.source_code)
    db.add(
        Submission(
            user_id=user.id,
            level_id=level.id,
            submitted_code=payload.source_code,
            status=status_label,
        )
    )

    xp_awarded = 0
    if passed:
        if not progress.is_completed:
            progress.is_completed = True
            xp_awarded = 20
            user.total_xp += xp_awarded
        db.commit()
        return {
            "accepted": True,
            "status": status_label,
            "stdout": output,
            "xp_awarded": xp_awarded,
            "total_xp": user.total_xp,
            "official_solution": level.official_solution,
        }

    progress.failed_attempts += 1
    db.commit()
    return {
        "accepted": False,
        "status": status_label,
        "stdout": output,
        "failed_attempts": progress.failed_attempts,
        "hint": level.hint_text if progress.failed_attempts >= 3 else None,
        "total_xp": user.total_xp,
    }


# ==========================================
# 5. ADMIN ROUTES — PROTECTED BY HTTP BASIC AUTH
# ==========================================
@app.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        {
            "active": "dashboard",
            "user_count": db.query(User).count(),
            "lab_count": db.query(Lab).count(),
            "level_count": db.query(Level).count(),
            "submission_count": db.query(Submission).count(),
            "badge_count": db.query(Badge).count(),
            "recent_submissions": db.query(Submission)
            .order_by(Submission.timestamp.desc())
            .limit(8)
            .all(),
        },
    )


@app.get("/admin/users", response_class=HTMLResponse)
async def admin_users(
    request: Request,
    db: Session = Depends(get_db),
    msg: str = None,
    msg_type: str = "success",
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/users.html",
        {
            "active": "users",
            "users": db.query(User).all(),
            "msg": msg,
            "msg_type": msg_type,
        },
    )


@app.post("/admin/users/{user_id}/toggle-admin")
async def toggle_admin(
    user_id: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.is_admin = not user.is_admin
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@app.post("/admin/users/{user_id}/toggle-ban")
async def toggle_ban(
    user_id: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.is_banned = not user.is_banned
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@app.get("/admin/labs", response_class=HTMLResponse)
async def admin_labs(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/labs.html",
        {"active": "labs", "labs": db.query(Lab).all()},
    )


@app.get("/admin/labs/new", response_class=HTMLResponse)
async def admin_labs_new(
    request: Request,
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/lab_form.html",
        {"active": "labs", "lab": None, "action": "/admin/labs/create"},
    )


@app.post("/admin/labs/create")
async def admin_labs_create(
    name: str = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    db.add(Lab(name=name, description=description))
    db.commit()
    return RedirectResponse("/admin/labs", status_code=303)


@app.get("/admin/labs/{lab_id}/edit", response_class=HTMLResponse)
async def admin_labs_edit(
    lab_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/lab_form.html",
        {
            "active": "labs",
            "lab": db.query(Lab).filter(Lab.id == lab_id).first(),
            "action": f"/admin/labs/{lab_id}/update",
        },
    )


@app.post("/admin/labs/{lab_id}/update")
async def admin_labs_update(
    lab_id: int,
    name: str = Form(...),
    description: str = Form(""),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if lab:
        lab.name = name
        lab.description = description
        db.commit()
    return RedirectResponse("/admin/labs", status_code=303)


@app.post("/admin/labs/{lab_id}/delete")
async def admin_labs_delete(
    lab_id: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if lab:
        db.delete(lab)
        db.commit()
    return RedirectResponse("/admin/labs", status_code=303)


@app.get("/admin/levels", response_class=HTMLResponse)
async def admin_levels(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/levels.html",
        {
            "active": "levels",
            "levels": db.query(Level).order_by(Level.lab_id, Level.order_number).all(),
        },
    )


@app.get("/admin/levels/new", response_class=HTMLResponse)
async def admin_levels_new(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/level_form.html",
        {
            "active": "levels",
            "level": None,
            "labs": db.query(Lab).all(),
            "action": "/admin/levels/create",
        },
    )


@app.post("/admin/levels/create")
async def admin_levels_create(
    lab_id: int = Form(...),
    order_number: int = Form(...),
    title: str = Form(...),
    broken_code: str = Form(""),
    expected_output: str = Form(""),
    hint_text: str = Form(""),
    official_solution: str = Form(""),
    is_published: str = Form(None),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    db.add(
        Level(
            lab_id=lab_id,
            order_number=order_number,
            title=title,
            broken_code=broken_code,
            expected_output=expected_output,
            hint_text=hint_text,
            official_solution=official_solution,
            is_published=(is_published == "on"),
        )
    )
    db.commit()
    return RedirectResponse("/admin/levels", status_code=303)


@app.get("/admin/levels/{level_id}/edit", response_class=HTMLResponse)
async def admin_levels_edit(
    level_id: int,
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/level_form.html",
        {
            "active": "levels",
            "level": db.query(Level).filter(Level.id == level_id).first(),
            "labs": db.query(Lab).all(),
            "action": f"/admin/levels/{level_id}/update",
        },
    )


@app.post("/admin/levels/{level_id}/update")
async def admin_levels_update(
    level_id: int,
    lab_id: int = Form(...),
    order_number: int = Form(...),
    title: str = Form(...),
    broken_code: str = Form(""),
    expected_output: str = Form(""),
    hint_text: str = Form(""),
    official_solution: str = Form(""),
    is_published: str = Form(None),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    level = db.query(Level).filter(Level.id == level_id).first()
    if level:
        level.lab_id = lab_id
        level.order_number = order_number
        level.title = title
        level.broken_code = broken_code
        level.expected_output = expected_output
        level.hint_text = hint_text
        level.official_solution = official_solution
        level.is_published = is_published == "on"
        db.commit()
    return RedirectResponse("/admin/levels", status_code=303)


@app.post("/admin/levels/{level_id}/delete")
async def admin_levels_delete(
    level_id: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    level = db.query(Level).filter(Level.id == level_id).first()
    if level:
        db.delete(level)
        db.commit()
    return RedirectResponse("/admin/levels", status_code=303)


@app.get("/admin/submissions", response_class=HTMLResponse)
async def admin_submissions(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/submissions.html",
        {
            "active": "submissions",
            "submissions": db.query(Submission)
            .order_by(Submission.timestamp.desc())
            .all(),
        },
    )


@app.get("/admin/badges", response_class=HTMLResponse)
async def admin_badges(
    request: Request,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/badges.html",
        {"active": "badges", "badges": db.query(Badge).all()},
    )


@app.get("/admin/badges/new", response_class=HTMLResponse)
async def admin_badges_new(
    request: Request,
    _admin: str = Depends(require_admin),
):
    return templates.TemplateResponse(
        request,
        "admin/badge_form.html",
        {"active": "badges", "badge": None, "action": "/admin/badges/create"},
    )


@app.post("/admin/badges/create")
async def admin_badges_create(
    name: str = Form(...),
    image_url: str = Form(""),
    required_xp: int = Form(0),
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    db.add(Badge(name=name, image_url=image_url, required_xp=required_xp))
    db.commit()
    return RedirectResponse("/admin/badges", status_code=303)


@app.post("/admin/badges/{badge_id}/delete")
async def admin_badges_delete(
    badge_id: int,
    db: Session = Depends(get_db),
    _admin: str = Depends(require_admin),
):
    badge = db.query(Badge).filter(Badge.id == badge_id).first()
    if badge:
        db.delete(badge)
        db.commit()
    return RedirectResponse("/admin/badges", status_code=303)


@app.get("/")
def read_root():
    return {"message": "Campus404 Backend is Running!"}
