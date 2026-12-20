from fastapi import APIRouter, HTTPException, status

from app.auth import create_access_token, verify_password
from app.database import get_connection
from app.schemas import DoctorInfo, LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id, full_name, email, password_hash
                FROM doctors
                WHERE LOWER(email) = LOWER(:email)
                """,
                {"email": body.email.strip()},
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if not row or not verify_password(body.password, row[3]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    doctor_id, full_name, email = row[0], row[1], row[2]
    token = create_access_token(doctor_id, email)

    return LoginResponse(
        access_token=token,
        doctor=DoctorInfo(doctor_id=doctor_id, full_name=full_name, email=email),
    )
