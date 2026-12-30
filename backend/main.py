from pathlib import Path
from datetime import date, datetime
from secrets import token_urlsafe
import os
import json

import jdatetime
from fastapi import FastAPI, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from werkzeug.security import generate_password_hash, check_password_hash

from .database import Base, engine, get_db, SessionLocal
from .models import Student, Booking, ServiceRequest, LaundryMachine, SupportMessage, HandoverWindow
from .schemas import RegisterIn, LoginIn, BookingIn, StatusIn, AppointmentIn

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="سامانه مدیریت خوابگاه")
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("APP_SECRET", "change-this-secret-before-public-deployment"),
    same_site="lax",
    https_only=False,
)
Base.metadata.create_all(bind=engine)
# سازگاری پایگاه داده نسخه‌های قبلی با ستون مدت شست‌وشو
with engine.begin() as conn:
    columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(bookings)").fetchall()]
    if "duration_minutes" not in columns:
        conn.exec_driver_sql("ALTER TABLE bookings ADD COLUMN duration_minutes INTEGER NOT NULL DEFAULT 120")
    request_columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(service_requests)").fetchall()]
    if "inventory_json" not in request_columns:
        conn.exec_driver_sql("ALTER TABLE service_requests ADD COLUMN inventory_json TEXT")
    booking_columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(bookings)").fetchall()]
    if "notice" not in booking_columns:
        conn.exec_driver_sql("ALTER TABLE bookings ADD COLUMN notice TEXT")
    if "liquid_units" not in booking_columns:
        conn.exec_driver_sql("ALTER TABLE bookings ADD COLUMN liquid_units INTEGER NOT NULL DEFAULT 0")
    if "liquid_payment_status" not in booking_columns:
        conn.exec_driver_sql("ALTER TABLE bookings ADD COLUMN liquid_payment_status VARCHAR(40) NOT NULL DEFAULT 'بدون نیاز'")
    support_columns = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(support_messages)").fetchall()]
    if "admin_reply" not in support_columns:
        conn.exec_driver_sql("ALTER TABLE support_messages ADD COLUMN admin_reply TEXT")
    if "replied_at" not in support_columns:
        conn.exec_driver_sql("ALTER TABLE support_messages ADD COLUMN replied_at DATETIME")

MIN_BOOKING_DATE = date(2026, 12, 21)  # ۱۴۰۵/۰۹/۳۰
SLOTS = [f"{hour:02d}:00" for hour in range(8, 21)]
DURATIONS = {20, 45, 60}
MACHINES = ["ماشین ۱", "ماشین ۲", "ماشین ۳"]
ACTIVE_REQUEST_STATUSES = {"ثبت شده", "در حال بررسی", "ارجاع به مسئول", "در حال انجام", "درخواست لغو"}

def seed_admin():
    username = os.getenv("ADMIN_USERNAME", "admin")
    password = os.getenv("ADMIN_PASSWORD", "ChangeMe123!")
    db = SessionLocal()
    try:
        if not db.query(Student).filter(Student.student_number == username).first():
            db.add(Student(full_name="مدیر خوابگاه", student_number=username,
                phone="0000000000", room="-", floor="-",
                password_hash=generate_password_hash(password), role="admin"))
            db.commit()
    finally:
        db.close()

seed_admin()

def seed_machines():
    db = SessionLocal()
    try:
        for name in MACHINES:
            if not db.query(LaundryMachine).filter(LaundryMachine.name == name).first():
                db.add(LaundryMachine(name=name, is_out_of_service=0))
        db.commit()
    finally:
        db.close()

seed_machines()

def current_user(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="ابتدا وارد سامانه شوید.")
    user = db.query(Student).filter(Student.id == user_id).first()
    if not user:
        request.session.clear()
        raise HTTPException(status_code=401, detail="نشست معتبر نیست.")
    return user

def admin_user(user: Student = Depends(current_user)):
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر لازم است.")
    return user

def student_dict(user):
    return {"id": user.id, "full_name": user.full_name, "student_number": user.student_number,
            "phone": user.phone, "room": user.room, "floor": user.floor, "role": user.role}

def send_sms(phone: str, message: str):
    # نسخه نمایشی: برای پیامک واقعی باید API پنل پیامکی متصل شود.
    print(f"[SMS DEMO] to={phone} | {message}")

def jalali_text(gregorian_date):
    j = jdatetime.date.fromgregorian(date=gregorian_date)
    return f"{j.year:04d}/{j.month:02d}/{j.day:02d}"

@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/calendar")
def jalali_calendar(year: int = 1405, month: int = 9):
    if month < 1 or month > 12 or year < 1300 or year > 1500:
        raise HTTPException(status_code=400, detail="ماه یا سال نامعتبر است.")
    first = jdatetime.date(year, month, 1)
    first_g = first.togregorian()
    # شنبه=0 ... جمعه=6
    offset = (first_g.weekday() + 2) % 7
    if month <= 6:
        days = 31
    elif month <= 11:
        days = 30
    else:
        days = 30 if jdatetime.date(year + 1, 1, 1).togregorian().toordinal() - jdatetime.date(year, 1, 1).togregorian().toordinal() == 366 else 29
    result = []
    db = SessionLocal()
    try:
        offline = {m.name for m in db.query(LaundryMachine).filter(LaundryMachine.is_out_of_service == 1).all()}
        for day in range(1, days + 1):
            g = jdatetime.date(year, month, day).togregorian()
            # روز فقط وقتی غیرفعال است که هیچ ساعت آزادی در هیچ ماشین سالمی باقی نمانده باشد.
            free_exists = False
            if g >= MIN_BOOKING_DATE:
                for machine in MACHINES:
                    if machine in offline:
                        continue
                    bookings = db.query(Booking).filter(Booking.wash_date == g,
                        Booking.machine == machine, Booking.status != "لغوشده").all()
                    def to_min(value):
                        hour, minute = map(int, value[:5].split(":"))
                        return hour * 60 + minute
                    free_exists = any(
                        not any(to_min(slot) < to_min(b.time_slot) + (getattr(b, "duration_minutes", 120) or 120)
                                and to_min(b.time_slot) < to_min(slot) + 20 for b in bookings)
                        for slot in SLOTS
                    )
                    if free_exists:
                        break
            result.append({"day": day, "gregorian": g.isoformat(), "enabled": g >= MIN_BOOKING_DATE and free_exists})
    finally:
        db.close()
    return {"year": year, "month": month, "offset": offset, "days": result,
            "min_date": MIN_BOOKING_DATE.isoformat()}

@app.post("/api/register")
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    # ثبت‌نام نباید نشست ورود ایجاد یا نشست قبلی را حفظ کند؛ ورود مرحله‌ای جداست.
    request.session.clear()
    normalized_number = normalize_student_number(data.student_number)
    if db.query(Student).filter(Student.student_number == normalized_number).first():
        raise HTTPException(status_code=409, detail="این شماره دانشجویی قبلاً ثبت شده است.")
    values = data.model_dump(exclude={"password"})
    values["student_number"] = normalized_number
    user = Student(**values, password_hash=generate_password_hash(data.password))
    db.add(user); db.commit()
    return {"message": "ثبت‌نام انجام شد. اکنون وارد شوید."}

def normalize_student_number(value: str) -> str:
    # پذیرش رقم‌های فارسی/عربی و حذف فاصله‌های ناخواسته
    table = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return str(value or "").translate(table).strip()

@app.post("/api/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    student_number = normalize_student_number(data.student_number)
    user = db.query(Student).filter(Student.student_number == student_number).first()
    if not user or not check_password_hash(user.password_hash, data.password):
        raise HTTPException(status_code=401, detail="شماره دانشجویی یا رمز عبور اشتباه است. شماره و رمز ثبت‌نام را دقیق وارد کنید.")
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["login_role"] = user.role
    request.session["login_student_number"] = user.student_number
    send_sms(user.phone, f"{user.full_name} عزیز، ورود شما به سامانه خوابگاه انجام شد.")
    return {"message": "ورود موفق بود.", "user": student_dict(user)}


@app.post("/api/forgot-password")
def forgot_password(data: dict, db: Session = Depends(get_db)):
    student_number = str(data.get("student_number", "")).strip()
    phone = str(data.get("phone", "")).strip()
    new_password = str(data.get("new_password", ""))
    if len(new_password) < 8:
        raise HTTPException(status_code=400, detail="رمز عبور جدید باید حداقل ۸ کاراکتر باشد.")
    user = db.query(Student).filter(Student.student_number == student_number, Student.phone == phone).first()
    if not user:
        raise HTTPException(status_code=400, detail="شماره دانشجویی یا شماره تلفن ثبت‌شده مطابقت ندارد.")
    user.password_hash = generate_password_hash(new_password)
    db.commit()
    return {"message": "رمز عبور با موفقیت تغییر کرد. اکنون وارد شوید."}

@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"message": "از سامانه خارج شدید."}

@app.get("/api/me")
def me(user: Student = Depends(current_user)):
    return student_dict(user)

@app.post("/api/support/messages")
def create_support_message(data: dict, user: Student = Depends(current_user), db: Session = Depends(get_db)):
    message = str(data.get("message", "")).strip()
    if not message:
        raise HTTPException(status_code=400, detail="متن پیام را وارد کنید.")
    if len(message.split()) > 200:
        raise HTTPException(status_code=400, detail="پیام پشتیبانی نباید بیشتر از ۲۰۰ کلمه باشد.")
    item = SupportMessage(student_id=user.id, message=message)
    db.add(item); db.commit(); db.refresh(item)
    return {"message": "پیام شما برای پشتیبانی ارسال شد.", "id": item.id, "created_at": item.created_at.isoformat()}

@app.get("/api/support/messages")
def my_support_messages(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(SupportMessage).filter(SupportMessage.student_id == user.id).order_by(SupportMessage.created_at.asc()).all()
    return [{"id": x.id, "message": x.message, "admin_reply": x.admin_reply,
             "replied_at": x.replied_at.isoformat() if x.replied_at else None,
             "created_at": x.created_at.isoformat()} for x in rows]

@app.get("/api/admin/support/messages")
def admin_support_messages(user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    rows = db.query(SupportMessage).order_by(SupportMessage.created_at.desc()).all()
    return [{"id": x.id, "student": x.student.full_name, "student_number": x.student.student_number,
             "room": x.student.room, "message": x.message, "admin_reply": x.admin_reply,
             "replied_at": x.replied_at.isoformat() if x.replied_at else None,
             "created_at": x.created_at.isoformat()} for x in rows]

@app.patch("/api/admin/support/messages/{message_id}/reply")
def reply_support_message(message_id: int, data: dict, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    reply_text = str(data.get("reply", "")).strip()
    if not reply_text:
        raise HTTPException(status_code=400, detail="متن پاسخ مدیر را وارد کنید.")
    if len(reply_text.split()) > 200:
        raise HTTPException(status_code=400, detail="پاسخ مدیر نباید بیشتر از ۲۰۰ کلمه باشد.")
    item = db.query(SupportMessage).filter(SupportMessage.id == message_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="پیام پشتیبانی پیدا نشد.")
    item.admin_reply = reply_text
    item.replied_at = datetime.utcnow()
    db.commit()
    send_sms(item.student.phone, "پشتیبانی خوابگاه به پیام شما پاسخ داده است. برای مشاهده وارد صفحه پشتیبانی شوید.")
    return {"message": "پاسخ مدیر ثبت شد و برای دانشجو اطلاع‌رسانی شد."}

@app.get("/api/handover/status")
def handover_status(db: Session = Depends(get_db)):
    window = db.query(HandoverWindow).filter(HandoverWindow.id == 1).first()
    now = datetime.utcnow()
    active = bool(window and window.expires_at and window.expires_at > now)
    return {"active": active, "enabled_at": window.enabled_at.isoformat() if window and window.enabled_at else None,
            "expires_at": window.expires_at.isoformat() if window and window.expires_at else None}

@app.post("/api/admin/handover/activate")
def activate_handover(user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    window = db.query(HandoverWindow).filter(HandoverWindow.id == 1).first()
    if not window:
        window = HandoverWindow(id=1)
        db.add(window)
    window.enabled_at = datetime.utcnow()
    window.expires_at = window.enabled_at + __import__('datetime').timedelta(days=5)
    db.commit()
    return {"message": "صورت‌جلسه تحویل اتاق برای ۵ روز فعال شد.", "expires_at": window.expires_at.isoformat()}

@app.post("/api/bookings")
def create_booking(data: BookingIn, user: Student = Depends(current_user), db: Session = Depends(get_db)):
    if data.wash_date < MIN_BOOKING_DATE:
        raise HTTPException(status_code=400, detail="رزرو فقط از ۳۰ آذر ۱۴۰۵ به بعد امکان‌پذیر است.")
    if data.time_slot not in SLOTS:
        raise HTTPException(status_code=400, detail="ساعت شروع انتخاب‌شده معتبر نیست.")
    if data.duration_minutes not in DURATIONS:
        raise HTTPException(status_code=400, detail="مدت شست‌وشو باید ۲۰، ۴۵ یا ۶۰ دقیقه باشد.")
    if data.machine not in MACHINES:
        raise HTTPException(status_code=400, detail="ماشین انتخاب‌شده معتبر نیست.")
    machine_row = db.query(LaundryMachine).filter(LaundryMachine.name == data.machine).first()
    if machine_row and machine_row.is_out_of_service:
        raise HTTPException(status_code=409, detail="این ماشین توسط مسئول خوابگاه از دسترس خارج شده است.")
    if data.program not in {"لباس سفید", "لباس رنگی", "شست‌وشوی روزانه"}:
        raise HTTPException(status_code=400, detail="برنامه شست‌وشو معتبر نیست.")
    def minute_of(value):
        hour, minute = map(int, value[:5].split(":"))
        return hour * 60 + minute
    new_start = minute_of(data.time_slot)
    new_end = new_start + data.duration_minutes
    existing = db.query(Booking).filter(Booking.machine == data.machine,
        Booking.wash_date == data.wash_date, Booking.status != "لغوشده").all()
    for booking in existing:
        old_start = minute_of(booking.time_slot)
        old_end = old_start + (getattr(booking, "duration_minutes", 120) or 120)
        if new_start < old_end and old_start < new_end:
            raise HTTPException(status_code=409, detail="این بازه با رزرو قبلی تداخل دارد. ساعت دیگری انتخاب کنید.")
    if data.liquid_units not in range(0, 6):
        raise HTTPException(status_code=400, detail="تعداد واحد مایع باید بین صفر تا پنج باشد.")
    booking_data = data.model_dump()
    booking_data.pop("liquid_units", None)
    item = Booking(student_id=user.id, **booking_data, liquid_units=data.liquid_units,
                   liquid_payment_status=("نیازمند اتصال درگاه" if data.liquid_units else "بدون نیاز"))
    db.add(item); db.commit(); db.refresh(item)
    send_sms(user.phone, f"رزرو ماشین شما برای {jalali_text(item.wash_date)} ثبت شد.")
    return {"message": "رزرو با موفقیت ثبت شد.", "id": item.id}

@app.get("/api/bookings")
def my_bookings(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Booking).filter(Booking.student_id == user.id).order_by(Booking.wash_date.desc()).all()
    return [{"id": x.id, "date": x.wash_date.isoformat(), "jalali_date": jalali_text(x.wash_date),
        "time_slot": x.time_slot, "duration_minutes": getattr(x, "duration_minutes", 120), "program": x.program, "load_kg": x.load_kg,
        "machine": x.machine, "status": x.status, "notice": x.notice, "liquid_units": getattr(x, "liquid_units", 0), "liquid_payment_status": getattr(x, "liquid_payment_status", "بدون نیاز")} for x in rows]

@app.get("/api/machines")
def machine_statuses(db: Session = Depends(get_db)):
    rows = db.query(LaundryMachine).order_by(LaundryMachine.id).all()
    return [{"name": m.name, "out_of_service": bool(m.is_out_of_service), "note": m.note}
            for m in rows]

@app.patch("/api/admin/machines/{machine_name}/status")
def set_machine_status(machine_name: str, data: StatusIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    if machine_name not in MACHINES or data.status not in {"فعال", "خارج از دسترس"}:
        raise HTTPException(status_code=400, detail="وضعیت یا شماره ماشین معتبر نیست.")
    machine = db.query(LaundryMachine).filter(LaundryMachine.name == machine_name).first()
    if not machine:
        raise HTTPException(status_code=404, detail="ماشین پیدا نشد.")
    was_offline = bool(machine.is_out_of_service)
    machine.is_out_of_service = 1 if data.status == "خارج از دسترس" else 0
    machine.note = data.status
    moved = []
    if data.status == "خارج از دسترس" and not was_offline:
        now = datetime.now()
        pending = db.query(Booking).filter(
            Booking.machine == machine_name,
            Booking.status.notin_(["لغوشده", "تکمیل شده", "در حال استفاده"])
        ).order_by(Booking.wash_date.asc(), Booking.time_slot.asc()).all()
        def to_minutes(value):
            hh, mm = map(int, value[:5].split(":"))
            return hh * 60 + mm
        for booking in pending:
            original_start = datetime.combine(booking.wash_date, datetime.strptime(booking.time_slot[:5], "%H:%M").time())
            if original_start < now:
                earliest = now.replace(second=0, microsecond=0)
            else:
                earliest = original_start
            duration = getattr(booking, "duration_minutes", 60) or 60
            chosen = None
            for day_offset in range(0, 91):
                candidate_date = earliest.date() + __import__('datetime').timedelta(days=day_offset)
                for slot in SLOTS:
                    candidate_start = datetime.combine(candidate_date, datetime.strptime(slot, "%H:%M").time())
                    if candidate_start < earliest:
                        continue
                    candidate_end = candidate_start.timestamp() + duration * 60
                    for candidate_machine in MACHINES:
                        if candidate_machine == machine_name:
                            continue
                        occupied = db.query(Booking).filter(
                            Booking.machine == candidate_machine,
                            Booking.wash_date == candidate_date,
                            Booking.status.notin_(["لغوشده", "تکمیل شده"])
                        ).all()
                        conflict = False
                        for other in occupied:
                            other_start = to_minutes(other.time_slot)
                            other_end = other_start + (getattr(other, "duration_minutes", 60) or 60)
                            begin = to_minutes(slot)
                            if begin < other_end and other_start < begin + duration:
                                conflict = True
                                break
                        if not conflict:
                            chosen = (candidate_machine, candidate_date, slot)
                            break
                    if chosen:
                        break
                if chosen:
                    break
            if chosen:
                old_date = jalali_text(booking.wash_date)
                old_time = booking.time_slot
                booking.machine, booking.wash_date, booking.time_slot = chosen
                new_date_text = jalali_text(chosen[1])
                booking.notice = (f"به دلیل مشکلات فنی ماشین قبلی، رزرو شما از {old_date} ساعت {old_time} "
                                  f"به {new_date_text} ساعت {chosen[2]} با {chosen[0]} منتقل شد. "
                                  "در صورتی که امکان مراجعه در این تاریخ را ندارید، خدمات را لغو کنید.")
                send_sms(booking.student.phone, booking.notice)
                moved.append({"booking_id": booking.id, "student": booking.student.full_name,
                              "machine": chosen[0], "date": new_date_text, "time": chosen[2]})
            else:
                booking.status = "در انتظار انتقال"
                booking.notice = "به دلیل مشکلات فنی، هنوز زمان جایگزین خالی پیدا نشده است. لطفاً با پشتیبانی خوابگاه تماس بگیرید."
                send_sms(booking.student.phone, booking.notice)
    db.commit()
    msg = f"وضعیت {machine_name} به‌روزرسانی شد."
    if moved:
        msg += f" {len(moved)} رزرو به ماشین‌های دیگر منتقل شد."
    return {"message": msg, "moved_bookings": moved}

@app.get("/api/availability")
def availability(wash_date: date, machine: str = "ماشین ۱", duration_minutes: int = 60, db: Session = Depends(get_db)):
    if wash_date < MIN_BOOKING_DATE:
        raise HTTPException(status_code=400, detail="تاریخ باید از ۳۰ آذر ۱۴۰۵ به بعد باشد.")
    if machine not in MACHINES:
        raise HTTPException(status_code=400, detail="ماشین انتخاب‌شده معتبر نیست.")
    machine_row = db.query(LaundryMachine).filter(LaundryMachine.name == machine).first()
    if machine_row and machine_row.is_out_of_service:
        return {"machine": machine, "out_of_service": True, "slots": [{"time": s, "available": False} for s in SLOTS]}
    if duration_minutes not in DURATIONS:
        raise HTTPException(status_code=400, detail="مدت استفاده معتبر نیست.")
    bookings = db.query(Booking).filter(Booking.wash_date == wash_date,
        Booking.machine == machine, Booking.status != "لغوشده").all()
    def mins(value):
        hour, minute = map(int, value[:5].split(":"))
        return hour * 60 + minute
    slots = []
    for start in SLOTS:
        begin = mins(start); finish = begin + duration_minutes
        available = finish <= 24 * 60
        if available:
            for booking in bookings:
                old_begin = mins(booking.time_slot)
                old_finish = old_begin + (getattr(booking, "duration_minutes", 120) or 120)
                if begin < old_finish and old_begin < finish:
                    available = False
                    break
        slots.append({"time": start, "available": available})
    return {"machine": machine, "out_of_service": False, "slots": slots}

@app.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, user: Student = Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(Booking).filter(Booking.id == booking_id, Booking.student_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="رزرو پیدا نشد.")
    if item.status == "لغوشده":
        raise HTTPException(status_code=400, detail="این رزرو قبلاً لغو شده است.")
    if item.wash_date < date.today():
        raise HTTPException(status_code=400, detail="رزرو گذشته قابل لغو نیست.")
    item.status = "لغوشده"
    db.commit()
    send_sms(user.phone, f"رزرو شماره {item.id} لغو شد.")
    return {"message": "رزرو لغو شد و زمان آن دوباره آزاد است."}

@app.post("/api/requests")
def create_request(
    request_type: str = Form(...), location: str = Form(default=""), description: str = Form(...),
    image: UploadFile | None = File(default=None),
    inventory_json: str | None = Form(default=None),
    inventory_photos: list[UploadFile] | None = File(default=None),
    user: Student = Depends(current_user), db: Session = Depends(get_db)):
    allowed_types = {"کمبود وسیله", "تعمیرات داخل اتاق", "تعمیرات بخش عمومی", "صورت‌جلسه تحویل اتاق"}
    if request_type not in allowed_types:
        raise HTTPException(status_code=400, detail="نوع درخواست معتبر نیست.")
    if request_type == "صورت‌جلسه تحویل اتاق":
        window = db.query(HandoverWindow).filter(HandoverWindow.id == 1).first()
        if not window or not window.expires_at or window.expires_at <= datetime.utcnow():
            raise HTTPException(status_code=403, detail="مهلت ثبت صورت‌جلسه تحویل اتاق فعال نیست.")
    image_path = None
    if image and image.filename:
        suffix = Path(image.filename).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            raise HTTPException(status_code=400, detail="فقط تصویر JPG، PNG یا WEBP مجاز است.")
        content = image.file.read(5 * 1024 * 1024 + 1)
        if len(content) > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="حجم تصویر باید کمتر از ۵ مگابایت باشد.")
        filename = f"{token_urlsafe(16)}{suffix}"
        (UPLOAD_DIR / filename).write_bytes(content)
        image_path = filename
    inventory_data = None
    inventory_types = {"صورت‌جلسه تحویل اتاق", "کمبود وسیله"}
    if request_type in inventory_types and not inventory_json:
        raise HTTPException(status_code=400, detail="لطفاً جدول وضعیت وسایل را تکمیل کنید.")
    if request_type in {"تعمیرات داخل اتاق", "تعمیرات بخش عمومی"} and len(description.split()) > 200:
        raise HTTPException(status_code=400, detail="شرح درخواست تعمیرات نباید بیشتر از ۲۰۰ کلمه باشد.")
    if inventory_json:
        if request_type not in inventory_types:
            raise HTTPException(status_code=400, detail="جدول وسایل فقط برای صورت‌جلسه یا کمبود وسایل است.")
        import json
        try:
            inventory_data = json.loads(inventory_json)
        except Exception:
            raise HTTPException(status_code=400, detail="اطلاعات جدول وسایل معتبر نیست.")
        expected_by_type = {
            "صورت‌جلسه تحویل اتاق": {"کمد (۱ عدد)", "تخت دو نفره (۳ تخت)", "یخچال (۱ عدد)",
                "جاکفشی (۱ عدد)", "سطل زباله (۱ عدد)", "فرش (۱ عدد)", "روفرشی (۱ عدد)",
                "میله جالباسی (۱ عدد)", "جا ظرفی (۱ عدد)", "خاک‌انداز (۱ عدد)"},
            "کمبود وسیله": {"تخت دو نفره (۳ عدد)", "فرش", "روفرشی", "جارو دستی", "خاک‌انداز",
                "جا ظرفی", "میز مطالعه", "صندلی (۴ عدد)", "لامپ (۲ عدد)",
                "جاکفشی", "کمد (۶ عدد)", "میله جالباسی"}
        }
        expected = expected_by_type[request_type]
        if not isinstance(inventory_data, list) or {x.get("name") for x in inventory_data} != expected:
            raise HTTPException(status_code=400, detail="فهرست وسایل کامل نیست.")
        if any(x.get("status") not in {"سالم", "خراب", "موجود نیست"} for x in inventory_data):
            raise HTTPException(status_code=400, detail="وضعیت همه وسایل باید مشخص شود.")
        photos = inventory_photos or []
        for row in inventory_data:
            row["image_path"] = None
            photo_index = row.get("photo_index")
            if row.get("status") == "خراب" and isinstance(photo_index, int) and 0 <= photo_index < len(photos):
                photo = photos[photo_index]
                if photo.filename:
                    suffix = Path(photo.filename).suffix.lower()
                    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
                        raise HTTPException(status_code=400, detail="تصویر وسیله باید JPG، PNG یا WEBP باشد.")
                    content = photo.file.read(5 * 1024 * 1024 + 1)
                    if len(content) > 5 * 1024 * 1024:
                        raise HTTPException(status_code=400, detail="حجم هر تصویر باید کمتر از ۵ مگابایت باشد.")
                    filename = f"{token_urlsafe(16)}{suffix}"
                    (UPLOAD_DIR / filename).write_bytes(content)
                    row["image_path"] = filename
    if request_type in {"صورت‌جلسه تحویل اتاق", "تعمیرات داخل اتاق", "کمبود وسیله"}:
        location = ""
    item = ServiceRequest(student_id=user.id, request_type=request_type,
        location=location.strip(), description=description, image_path=image_path,
        inventory_json=json.dumps(inventory_data, ensure_ascii=False) if inventory_data is not None else None)
    db.add(item); db.commit(); db.refresh(item)
    send_sms(user.phone, f"درخواست خدمات شما با کد {item.id} ثبت شد.")
    return {"message": "درخواست ثبت شد.", "id": item.id}

@app.get("/api/requests")
def my_requests(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(ServiceRequest).filter(ServiceRequest.student_id == user.id).order_by(ServiceRequest.created_at.desc()).all()
    return [{"id": x.id, "type": x.request_type, "location": x.location, "description": x.description,
        "status": x.status, "appointment_at": x.appointment_at.isoformat() if x.appointment_at else None,
        "image_url": f"/uploads/{x.image_path}" if x.image_path else None,
        "inventory": [{**row, "image_url": f"/uploads/{row['image_path']}" if row.get("image_path") else None} for row in (json.loads(x.inventory_json) if x.inventory_json else [])]} for x in rows]

@app.post("/api/requests/{request_id}/cancel")
def cancel_request(request_id: int, user: Student = Depends(current_user), db: Session = Depends(get_db)):
    item = db.query(ServiceRequest).filter(ServiceRequest.id == request_id, ServiceRequest.student_id == user.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="درخواست پیدا نشد.")
    if item.status in {"لغوشده", "انجام شده"}:
        raise HTTPException(status_code=400, detail="این درخواست قابل لغو نیست.")
    if item.status == "در حال انجام":
        item.status = "درخواست لغو"
        message = "درخواست لغو برای تأیید مسئول خوابگاه ارسال شد."
    else:
        item.status = "لغوشده"
        message = "درخواست با موفقیت لغو شد."
    db.commit()
    send_sms(user.phone, f"وضعیت درخواست {item.id}: {item.status}")
    return {"message": message}

@app.get("/api/admin/overview")
def admin_overview(user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    bookings = db.query(Booking).order_by(Booking.wash_date.asc(), Booking.time_slot.asc()).all()
    requests = db.query(ServiceRequest).order_by(ServiceRequest.created_at.asc()).all()
    return {
        "machines": [{"name": m.name, "out_of_service": bool(m.is_out_of_service), "note": m.note}
                     for m in db.query(LaundryMachine).order_by(LaundryMachine.id).all()],
        "bookings": [{"id": x.id, "student": x.student.full_name, "student_number": x.student.student_number,
            "room": x.student.room, "date": x.wash_date.isoformat(), "jalali_date": jalali_text(x.wash_date),
            "machine": x.machine, "time": x.time_slot, "duration_minutes": getattr(x, "duration_minutes", 60),
            "program": x.program, "status": x.status, "notice": x.notice, "liquid_units": getattr(x, "liquid_units", 0), "liquid_payment_status": getattr(x, "liquid_payment_status", "بدون نیاز")} for x in bookings],
        "requests": [{"id": x.id, "student": x.student.full_name, "phone": x.student.phone,
            "type": x.request_type, "location": x.location, "description": x.description, "status": x.status,
            "created_at": x.created_at.isoformat() if x.created_at else None,
            "appointment_at": x.appointment_at.isoformat() if x.appointment_at else None,
            "image_url": f"/uploads/{x.image_path}" if x.image_path else None,
            "inventory": [{**row, "image_url": f"/uploads/{row['image_path']}" if row.get("image_path") else None} for row in (json.loads(x.inventory_json) if x.inventory_json else [])]} for x in requests]
    }

@app.patch("/api/admin/bookings/{booking_id}/status")
def admin_booking_status(booking_id: int, data: StatusIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    if data.status not in {"رزرو شده", "در حال استفاده", "تکمیل شده", "لغوشده", "در انتظار انتقال"}:
        raise HTTPException(status_code=400, detail="وضعیت نامعتبر است.")
    item = db.query(Booking).filter(Booking.id == booking_id).first()
    if not item: raise HTTPException(status_code=404, detail="رزرو پیدا نشد.")
    item.status = data.status; db.commit()
    return {"message": "وضعیت رزرو به‌روزرسانی شد."}

@app.patch("/api/admin/requests/{request_id}/status")
def update_request_status(request_id: int, data: StatusIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    allowed = {"ثبت شده", "در حال بررسی", "ارجاع به مسئول", "در حال انجام", "انجام شده", "لغوشده"}
    if data.status not in allowed:
        raise HTTPException(status_code=400, detail="وضعیت انتخاب‌شده معتبر نیست.")
    item = db.query(ServiceRequest).filter(ServiceRequest.id == request_id).first()
    if not item: raise HTTPException(status_code=404, detail="درخواست پیدا نشد.")
    item.status = data.status; db.commit()
    send_sms(item.student.phone, f"وضعیت درخواست شماره {item.id}: {item.status}")
    return {"message": "وضعیت درخواست به‌روزرسانی شد."}

@app.patch("/api/admin/requests/{request_id}/appointment")
def set_appointment(request_id: int, data: AppointmentIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    item = db.query(ServiceRequest).filter(ServiceRequest.id == request_id).first()
    if not item: raise HTTPException(status_code=404, detail="درخواست پیدا نشد.")
    appointment = data.appointment_at
    if appointment.replace(tzinfo=None) < datetime.now():
        raise HTTPException(status_code=400, detail="زمان مراجعه باید در آینده باشد.")
    item.appointment_at = appointment.replace(tzinfo=None); db.commit()
    send_sms(item.student.phone, f"زمان مراجعه برای درخواست {item.id} ثبت شد.")
    return {"message": "زمان مراجعه ثبت شد."}

@app.get("/uploads/{filename}")
def uploaded_image(filename: str, user: Student = Depends(current_user)):
    path = (UPLOAD_DIR / filename).resolve()
    if path.parent != UPLOAD_DIR.resolve() or not path.exists():
        raise HTTPException(status_code=404, detail="تصویر پیدا نشد.")
    return FileResponse(path)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
