
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.utils.cloudinary import upload_file_from_bytes
from app.schemas.schemas import StudentRegister, TeacherRegister, Login, Token, SendOTPRequest, VerifyOTPRequest
from app.services.auth_service import (
    register_student,
    register_teacher as register_teacher_service,
    login
)
from app.utils.auth import decode_token
from app.services.otp_service import send_otp, verify_otp
from fastapi import Request
from fastapi import UploadFile, File, Form


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register/student")
def student_registration(student_data: StudentRegister, db: Session = Depends(get_db)):
    """Register a new student"""
    user = register_student(db, student_data)
    return {"message": "Student registered successfully", "user_id": user.id}


@router.post("/register/teacher")
async def register_teacher(
    name: str = Form(...),
    email: str = Form(...),
    phone: str = Form(...),
    password: str = Form(...),

    experience: int = Form(...),
    subjects: str = Form(...),
    hourly_fee: int = Form(...),
    address: str = Form(...),
    
    latitude: float = Form(...),
    longitude: float = Form(...),

    aadhaar_file: UploadFile = File(...),
    voter_file: UploadFile = File(...),
    qualification_file: UploadFile = File(...),

    db: Session = Depends(get_db)
):
    aadhaar_url = upload_file_from_bytes(
        aadhaar_file.file.read(),
        aadhaar_file.filename,
        "teacher-documents"
    )

    voter_url = upload_file_from_bytes(
        voter_file.file.read(),
        voter_file.filename,
        "teacher-documents"
    )

    qualification_url = upload_file_from_bytes(
        qualification_file.file.read(),
        qualification_file.filename,
        "teacher-documents"
    )

    teacher_data = TeacherRegister(
        name=name,
        email=email,
        phone=phone,
        password=password,

        aadhaar_url=aadhaar_url,
        voter_id_url=voter_url,
        qualification_url=qualification_url,

        latitude=latitude,
       longitude=longitude,

        experience=experience,
        subjects=subjects,
        hourly_fee=hourly_fee,
        address=address

       
       
    )

    user = register_teacher_service(
        db,
        teacher_data
    )

    return {
        "message":
        "Teacher registered successfully. Please wait for admin verification.",
        "user_id": user.id
    }

@router.post("/login")
def user_login(login_data: Login, db: Session = Depends(get_db)):
    """Keep password login for admins; student and teacher sign-in is OTP-only."""
    if login_data.role != "admin":
        raise HTTPException(status_code=410, detail="Student and teacher sign-in now requires email OTP.")
    result = login(db, login_data)
    return Token(**result)




@router.post("/send-otp", status_code=202)
def request_login_otp(
    payload: SendOTPRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Send a role-bound, short-lived email verification code."""
    identifier = payload.identifier.strip().lower()
    if "@" not in identifier or "." not in identifier.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    return send_otp(db, identifier, payload.role, request.client.host if request.client else None)


@router.post("/verify-otp")
def verify_login_otp(payload: VerifyOTPRequest, db: Session = Depends(get_db)):
    """Verify and consume a one-time code, then issue a role-bound JWT."""
    identifier = payload.identifier.strip().lower()
    if "@" not in identifier or "." not in identifier.rsplit("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="A valid email address is required.")
    return verify_otp(db, identifier, payload.role, payload.otp)


@router.post("/logout")
def user_logout():
    """Logout user (client-side token removal)"""
    return {"message": "Logged out successfully"}


@router.get("/verify-token")
def verify_token(token: str):
    """Verify JWT token"""
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid token")
    return {"valid": True, "payload": payload}  

