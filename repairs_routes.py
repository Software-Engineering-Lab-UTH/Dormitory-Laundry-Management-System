from pathlib import Path
from datetime import datetime
from secrets import token_urlsafe
import json

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session

from .database import get_db
from .models import ServiceRequest, HandoverWindow, Student
from .schemas import StatusIn, AppointmentIn
from .main_shared import current_user, admin_user, send_sms, UPLOAD_DIR

router = APIRouter()

@router.get("/api/handover/status")
def handover_status(db: Session = Depends(get_db)):
    window = db.query(HandoverWindow).filter(HandoverWindow.id == 1).first()
    now = datetime.utcnow()
    active = bool(window and window.expires_at and window.expires_at > now)
    return {"active": active, "enabled_at": window.enabled_at.isoformat() if window and window.enabled_at else None,
            "expires_at": window.expires_at.isoformat() if window and window.expires_at else None}

@router.post("/api/admin/handover/activate")
def activate_handover(user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    window = db.query(HandoverWindow).filter(HandoverWindow.id == 1).first()
    if not window:
        window = HandoverWindow(id=1)
        db.add(window)
    window.enabled_at = datetime.utcnow()
    window.expires_at = window.enabled_at + __import__('datetime').timedelta(days=5)
    db.commit()
    return {"message": "صورت‌جلسه تحویل اتاق برای ۵ روز فعال شد.", "expires_at": window.expires_at.isoformat()}


@router.post("/api/requests")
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

@router.get("/api/requests")
def my_requests(user: Student = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(ServiceRequest).filter(ServiceRequest.student_id == user.id).order_by(ServiceRequest.created_at.desc()).all()
    return [{"id": x.id, "type": x.request_type, "location": x.location, "description": x.description,
        "status": x.status, "appointment_at": x.appointment_at.isoformat() if x.appointment_at else None,
        "image_url": f"/uploads/{x.image_path}" if x.image_path else None,
        "inventory": [{**row, "image_url": f"/uploads/{row['image_path']}" if row.get("image_path") else None} for row in (json.loads(x.inventory_json) if x.inventory_json else [])]} for x in rows]

@router.post("/api/requests/{request_id}/cancel")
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

@router.get("/api/admin/overview")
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

@router.patch("/api/admin/bookings/{booking_id}/status")
def admin_booking_status(booking_id: int, data: StatusIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    if data.status not in {"رزرو شده", "در حال استفاده", "تکمیل شده", "لغوشده", "در انتظار انتقال"}:
        raise HTTPException(status_code=400, detail="وضعیت نامعتبر است.")
    item = db.query(Booking).filter(Booking.id == booking_id).first()
    if not item: raise HTTPException(status_code=404, detail="رزرو پیدا نشد.")
    item.status = data.status; db.commit()
    return {"message": "وضعیت رزرو به‌روزرسانی شد."}

@router.patch("/api/admin/requests/{request_id}/status")
def update_request_status(request_id: int, data: StatusIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    allowed = {"ثبت شده", "در حال بررسی", "ارجاع به مسئول", "در حال انجام", "انجام شده", "لغوشده"}
    if data.status not in allowed:
        raise HTTPException(status_code=400, detail="وضعیت انتخاب‌شده معتبر نیست.")
    item = db.query(ServiceRequest).filter(ServiceRequest.id == request_id).first()
    if not item: raise HTTPException(status_code=404, detail="درخواست پیدا نشد.")
    item.status = data.status; db.commit()
    send_sms(item.student.phone, f"وضعیت درخواست شماره {item.id}: {item.status}")
    return {"message": "وضعیت درخواست به‌روزرسانی شد."}

@router.patch("/api/admin/requests/{request_id}/appointment")
def set_appointment(request_id: int, data: AppointmentIn, user: Student = Depends(admin_user), db: Session = Depends(get_db)):
    item = db.query(ServiceRequest).filter(ServiceRequest.id == request_id).first()
    if not item: raise HTTPException(status_code=404, detail="درخواست پیدا نشد.")
    appointment = data.appointment_at
    if appointment.replace(tzinfo=None) < datetime.now():
        raise HTTPException(status_code=400, detail="زمان مراجعه باید در آینده باشد.")
    item.appointment_at = appointment.replace(tzinfo=None); db.commit()
    send_sms(item.student.phone, f"زمان مراجعه برای درخواست {item.id} ثبت شد.")
    return {"message": "زمان مراجعه ثبت شد."}

