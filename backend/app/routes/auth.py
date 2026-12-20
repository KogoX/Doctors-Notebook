import secrets

import oracledb
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import (
    create_access_token,
    get_current_doctor_id,
    hash_password,
    verify_password,
)
from app.database import get_connection
from app.schemas import (
    AccountDeactivation,
    DoctorCreate,
    DoctorInfo,
    DoctorProfile,
    DoctorProfileUpdate,
    LoginRequest,
    LoginResponse,
    PasswordChange,
)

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
                SELECT doctor_id, full_name, email, password_hash, specialty, is_active
                FROM doctors
                WHERE LOWER(email) = LOWER(:email)
                """,
                {"email": body.email.strip()},
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if not row or not row[5] or not verify_password(body.password, row[3]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )

    doctor_id, full_name, email = row[0], row[1], row[2]
    token = create_access_token(doctor_id, email)

    return LoginResponse(
        access_token=token,
        doctor=DoctorInfo(
            doctor_id=doctor_id,
            full_name=full_name,
            email=email,
            specialty=row[4],
        ),
    )


@router.get("/profile", response_model=DoctorProfile)
def get_profile(doctor_id: int = Depends(get_current_doctor_id)):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id, full_name, email, specialty, profile_photo
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
    finally:
        conn.close()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found.",
        )
    return DoctorProfile(
        doctor_id=row[0],
        full_name=row[1],
        email=row[2],
        specialty=row[3],
        profile_photo=row[4],
    )


@router.put("/profile", response_model=DoctorProfile)
def update_profile(
    body: DoctorProfileUpdate,
    doctor_id: int = Depends(get_current_doctor_id),
):
    full_name = body.full_name.strip()
    email = body.email.strip()
    specialty = body.specialty.strip() or None
    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full name is required.",
        )

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM doctors
                WHERE LOWER(email) = LOWER(:email)
                  AND doctor_id <> :doctor_id
                """,
                {"email": email, "doctor_id": doctor_id},
            )
            if cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email already exists.",
                )

            cur.execute(
                """
                UPDATE doctors
                SET full_name = :full_name,
                    email = :email,
                    specialty = :specialty,
                    profile_photo = :profile_photo
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {
                    "full_name": full_name,
                    "email": email,
                    "specialty": specialty,
                    "profile_photo": body.profile_photo,
                    "doctor_id": doctor_id,
                },
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Account not found.",
                )
            conn.commit()
            cur.execute(
                """
                SELECT doctor_id, full_name, email, specialty, profile_photo
                FROM doctors
                WHERE doctor_id = :doctor_id
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return DoctorProfile(
        doctor_id=row[0],
        full_name=row[1],
        email=row[2],
        specialty=row[3],
        profile_photo=row[4],
    )


@router.post("/password")
def change_password(
    body: PasswordChange,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT password_hash
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
            if not row or not verify_password(body.current_password, row[0]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Current password is incorrect.",
                )
            cur.execute(
                """
                UPDATE doctors
                SET password_hash = :password_hash
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {
                    "password_hash": hash_password(body.new_password),
                    "doctor_id": doctor_id,
                },
            )
            conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {"message": "Password updated."}


@router.delete("/account")
def deactivate_account(
    body: AccountDeactivation,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT password_hash
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
            if not row or not verify_password(body.password, row[0]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Password is incorrect.",
                )
            cur.execute(
                """
                UPDATE doctors
                SET full_name = 'Former Doctor',
                    email = :email,
                    password_hash = :password_hash,
                    specialty = NULL,
                    profile_photo = NULL,
                    is_active = 0
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {
                    "email": f"deleted+{doctor_id}@deleted.invalid",
                    "password_hash": hash_password(secrets.token_urlsafe(32)),
                    "doctor_id": doctor_id,
                },
            )
            conn.commit()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return {
        "message": "Account deactivated. Patient records have been retained."
    }
