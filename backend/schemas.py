from datetime import date, datetime
from pydantic import BaseModel, Field

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    student_number: str = Field(min_length=2, max_length=30)
    phone: str = Field(min_length=8, max_length=20)
    room: str = Field(min_length=1, max_length=20)
    floor: str = Field(min_length=1, max_length=20)
    password: str = Field(min_length=8, max_length=100)

class LoginIn(BaseModel):
    student_number: str
    password: str

class BookingIn(BaseModel):
    wash_date: date
    time_slot: str
    duration_minutes: int = Field(default=60, ge=20, le=60)
    program: str
    load_kg: float = Field(gt=0, le=8)
    machine: str = "ماشین ۱"
    liquid_units: int = Field(default=0, ge=0, le=5)

class StatusIn(BaseModel):
    status: str

class AppointmentIn(BaseModel):
    appointment_at: datetime
