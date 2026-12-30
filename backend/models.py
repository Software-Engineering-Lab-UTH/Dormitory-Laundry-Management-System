from datetime import datetime
from sqlalchemy import Column, Integer, String, Date, DateTime, Float, ForeignKey, Text
from sqlalchemy.orm import relationship
from .database import Base

class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    student_number = Column(String(30), unique=True, nullable=False, index=True)
    phone = Column(String(20), nullable=False)
    room = Column(String(20), nullable=False)
    floor = Column(String(20), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="student", nullable=False)

class Booking(Base):
    __tablename__ = "bookings"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    machine = Column(String(30), default="ماشین ۱", nullable=False)
    wash_date = Column(Date, nullable=False)
    time_slot = Column(String(30), nullable=False)
    duration_minutes = Column(Integer, default=120, nullable=False)
    program = Column(String(40), nullable=False)
    load_kg = Column(Float, nullable=False)
    status = Column(String(30), default="رزرو شده", nullable=False)
    notice = Column(Text, nullable=True)
    liquid_units = Column(Integer, default=0, nullable=False)
    liquid_payment_status = Column(String(40), default="بدون نیاز", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    student = relationship("Student")

class ServiceRequest(Base):
    __tablename__ = "service_requests"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    request_type = Column(String(40), nullable=False)
    location = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    image_path = Column(String(255), nullable=True)
    inventory_json = Column(Text, nullable=True)
    status = Column(String(40), default="ثبت شده", nullable=False)
    appointment_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    student = relationship("Student")


class LaundryMachine(Base):
    __tablename__ = "laundry_machines"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(30), unique=True, nullable=False)
    is_out_of_service = Column(Integer, default=0, nullable=False)
    note = Column(String(255), nullable=True)


class SupportMessage(Base):
    __tablename__ = "support_messages"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    message = Column(Text, nullable=False)
    admin_reply = Column(Text, nullable=True)
    replied_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    student = relationship("Student")


class HandoverWindow(Base):
    __tablename__ = "handover_window"
    id = Column(Integer, primary_key=True, default=1)
    enabled_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
