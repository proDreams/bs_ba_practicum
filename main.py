import os
from datetime import datetime
from dotenv import load_dotenv
from typing import Optional, List

from fastapi import FastAPI, Depends, Request, Form, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy import create_engine, Column, Integer, String, DateTime
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from sqlalchemy import func

# Загрузка переменных окружения
load_dotenv()
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://hotel_admin:secretpassword@localhost:5432/hotel_tasks"
)

# Настройка БД
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Модель задачи
class HotelTask(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True, nullable=False)
    assignee = Column(String, nullable=False)  # ФИО исполнителя
    priority = Column(String, nullable=False)  # Высокий, Средний, Низкий
    status = Column(String, default="Ожидает")  # Ожидает, Выполнена, В архиве
    description = Column(String, nullable=True)
    deadline = Column(DateTime, nullable=True)  # Дедлайн
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)  # Фактическая дата решения


# Создаем таблицы
Base.metadata.create_all(bind=engine)

# Инициализация FastAPI
app = FastAPI(title="Hotel Tasks App")

# Настройка статики и шаблонов
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# Dependency для получения сессии БД
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Добавим кастомный фильтр для Jinja2 (формат даты)
def format_datetime(value, format="%Y-%m-%d %H:%M"):
    if value is None:
        return ""
    return value.strftime(format)


templates.env.filters["datetime"] = format_datetime


@app.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    search: Optional[str] = None,
    status_filter: Optional[str] = None,
    priority_filter: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(HotelTask).filter(HotelTask.status != "В архиве")

    if search:
        query = query.filter(
            HotelTask.title.ilike(f"%{search}%")
            | HotelTask.assignee.ilike(f"%{search}%")
            | HotelTask.description.ilike(f"%{search}%")
        )
    if status_filter:
        query = query.filter(HotelTask.status == status_filter)
    if priority_filter:
        query = query.filter(HotelTask.priority == priority_filter)

    tasks = query.order_by(HotelTask.id.desc()).all()

    # Забираем возможные статусы и приоритеты для фильтров
    statuses = ["Ожидает", "Выполнена"]
    priorities = ["Высокий", "Средний", "Низкий"]

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "tasks": tasks,
            "search": search or "",
            "status_filter": status_filter or "",
            "priority_filter": priority_filter or "",
            "statuses": statuses,
            "priorities": priorities,
        },
    )


@app.get("/task/new", response_class=HTMLResponse)
def new_task_form(request: Request):
    return templates.TemplateResponse(
        "task_form.html", {"request": request, "task": None}
    )


@app.post("/task/new")
def create_task(
    title: str = Form(...),
    assignee: str = Form(...),
    priority: str = Form(...),
    description: Optional[str] = Form(None),
    deadline: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    deadline_dt = datetime.fromisoformat(deadline) if deadline else None
    new_task = HotelTask(
        title=title,
        assignee=assignee,
        priority=priority,
        description=description,
        deadline=deadline_dt,
        status="Ожидает",
    )
    db.add(new_task)
    db.commit()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/task/{task_id}/edit", response_class=HTMLResponse)
def edit_task_form(request: Request, task_id: int, db: Session = Depends(get_db)):
    task = db.query(HotelTask).filter(HotelTask.id == task_id).first()
    return templates.TemplateResponse(
        "task_form.html", {"request": request, "task": task}
    )


@app.post("/task/{task_id}/edit")
def update_task(
    task_id: int,
    assignee: str = Form(...),
    description: Optional[str] = Form(None),
    deadline: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    # ФТ2: система должна позволить редактировать задачу в части описания, дедлайна, исполнителя.
    task = db.query(HotelTask).filter(HotelTask.id == task_id).first()
    if task:
        task.assignee = assignee
        task.description = description
        task.deadline = datetime.fromisoformat(deadline) if deadline else None
        db.commit()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/task/{task_id}/complete")
def complete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(HotelTask).filter(HotelTask.id == task_id).first()
    if task and task.status != "Выполнена":
        task.status = "Выполнена"
        task.resolved_at = datetime.utcnow()
        db.commit()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/task/{task_id}/archive")
def archive_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(HotelTask).filter(HotelTask.id == task_id).first()
    if task:
        task.status = "В архиве"
        db.commit()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.post("/task/{task_id}/delete")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(HotelTask).filter(HotelTask.id == task_id).first()
    if task:
        db.delete(task)
        db.commit()
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/stats", response_class=HTMLResponse)
def get_stats(request: Request, db: Session = Depends(get_db)):
    # Статистика по статусам
    status_counts = (
        db.query(HotelTask.status, func.count(HotelTask.id))
        .group_by(HotelTask.status)
        .all()
    )

    # Статистика по дедлайнам (просроченные vs в срок для ожидающих)
    now = datetime.utcnow()
    overdue_count = (
        db.query(func.count(HotelTask.id))
        .filter(HotelTask.status == "Ожидает", HotelTask.deadline < now)
        .scalar()
        or 0
    )
    on_time_count = (
        db.query(func.count(HotelTask.id))
        .filter(HotelTask.status == "Ожидает", HotelTask.deadline >= now)
        .scalar()
        or 0
    )
    no_deadline = (
        db.query(func.count(HotelTask.id))
        .filter(HotelTask.status == "Ожидает", HotelTask.deadline.is_(None))
        .scalar()
        or 0
    )

    # Статистика по фактической дате решения (только для выполненных/архивных, решенных сегодня/на этой неделе)
    # Для простоты: берем последние 5 решенных задач
    recently_resolved = (
        db.query(HotelTask)
        .filter(HotelTask.resolved_at.isnot(None))
        .order_by(HotelTask.resolved_at.desc())
        .limit(10)
        .all()
    )

    return templates.TemplateResponse(
        "stats.html",
        {
            "request": request,
            "status_counts": status_counts,
            "deadline_stats": {
                "overdue": overdue_count,
                "on_time": on_time_count,
                "no_deadline": no_deadline,
            },
            "recently_resolved": recently_resolved,
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
