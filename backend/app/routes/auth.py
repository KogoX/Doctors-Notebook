import oracledb
from fastapi import APIRouter, HTTPException, status

from app.auth import create_access_token, hash_password, verify_password
from app.database import get_connection
from app.schemas import DoctorCreate, DoctorInfo, LoginRequest, LoginResponse

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def register(body: DoctorCreate):
    full_name = body.full_name.strip()
    email = body.email.strip()
    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full name is required.",
        )

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM doctors WHERE LOWER(email) = LOWER(:email)",
                {"email": email},
            )
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email already exists.",
                )

            doctor_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO doctors (full_name, email, password_hash)
                VALUES (:full_name, :email, :password_hash)
                RETURNING doctor_id INTO :doctor_id
                """,
                {
                    "full_name": full_name,
                    "email": email,
                    "password_hash": hash_password(body.password),
                    "doctor_id": doctor_id_var,
                },
            )
            doctor_id = int(doctor_id_var.getvalue()[0])
            conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    token = create_access_token(doctor_id, email)
    return LoginResponse(
        access_token=token,
        doctor=DoctorInfo(doctor_id=doctor_id, full_name=full_name, email=email),
    )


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
