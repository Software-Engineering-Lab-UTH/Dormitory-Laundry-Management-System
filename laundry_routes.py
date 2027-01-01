from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .database import get_db
from .models import Booking, LaundryMachine, Student
from .schemas import BookingIn, StatusIn
from .main_shared import current_user, admin_user, jalali_text, send_sms, MIN_BOOKING_DATE, SLOTS, DURATIONS, MACHINES

router = APIRouter()

@router.get("/api/calendar")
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


@router.post("/api/bookings")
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

@router.get("/api/bookings")
def my_bookings(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Booking).filter(Booking.student_id == user.id).order_by(Booking.wash_date.desc()).all()
    return [{"id": x.id, "date": x.wash_date.isoformat(), "jalali_date": jalali_text(x.wash_date),
        "time_slot": x.time_slot, "duration_minutes": getattr(x, "duration_minutes", 120), "program": x.program, "load_kg": x.load_kg,
        "machine": x.machine, "status": x.status, "notice": x.notice, "liquid_units": getattr(x, "liquid_units", 0), "liquid_payment_status": getattr(x, "liquid_payment_status", "بدون نیاز")} for x in rows]

@router.get("/api/bookings/shared")
def shared_bookings(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    """Show reservation schedule to signed-in students without exposing personal data."""
    rows = (db.query(Booking)
            .filter(Booking.status != "لغوشده")
            .order_by(Booking.wash_date.asc(), Booking.time_slot.asc(), Booking.machine.asc())
            .all())
    return [{
        "machine": x.machine,
        "date": x.wash_date.isoformat(),
        "jalali_date": jalali_text(x.wash_date),
        "time_slot": x.time_slot,
        "duration_minutes": getattr(x, "duration_minutes", 60),
        "status": x.status
    } for x in rows]

@router.get("/api/machines")
def machine_statuses(db: Session = Depends(get_db)):
    rows = db.query(LaundryMachine).order_by(LaundryMachine.id).all()
    return [{"name": m.name, "out_of_service": bool(m.is_out_of_service), "note": m.note}
            for m in rows]

@router.patch("/api/admin/machines/{machine_name}/status")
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

@router.get("/api/availability")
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

@router.post("/api/bookings/{booking_id}/cancel")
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

