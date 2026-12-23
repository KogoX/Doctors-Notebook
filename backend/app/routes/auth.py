import hashlib
import hmac
import logging
import secrets

import oracledb
from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import (
    JWT_SECRET,
    create_access_token,
    get_current_doctor_id,
    hash_password,
    verify_password,
)
from app.database import get_connection
from app.email_delivery import EmailDeliveryError, send_auth_code
from app.schemas import (
    AccountDeactivation,
    AuthActionResponse,
    DoctorCreate,
    DoctorInfo,
    DoctorProfile,
    DoctorProfileUpdate,
    EmailRequest,
    EmailVerificationCode,
    LoginRequest,
    LoginResponse,
    PasswordChange,
    PasswordReset,
)

router = APIRouter(prefix="/auth", tags=["Auth"])
logger = logging.getLogger(__name__)
MAX_AUTH_CODE_ATTEMPTS = 5


def _new_auth_code(purpose: str) -> tuple[str, str]:
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = hmac.new(
        JWT_SECRET.encode("utf-8"),
        f"{purpose}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return code, digest


def _send_code(recipient: str, subject: str, code: str, purpose: str) -> bool:
    try:
        send_auth_code(recipient, subject, code, purpose)
    except EmailDeliveryError as error:
        logger.warning("Authentication email could not be delivered: %s", error)
        return False
    return True


@router.post(
    "/register",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
)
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

    return LoginResponse(
        access_token=create_access_token(doctor_id, email),
        doctor=DoctorInfo(
            doctor_id=doctor_id,
            full_name=full_name,
            email=email,
            email_verified=False,
        ),
    )


@router.post("/request-email-verification", response_model=AuthActionResponse)
def request_email_verification(doctor_id: int = Depends(get_current_doctor_id)):
    conn = get_connection()
    code = None
    email = None
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT email, email_verified
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                FOR UPDATE
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Account not found.",
                )
            email = row[0]
            if row[1]:
                return AuthActionResponse(message="This email is already verified.")
            code, code_hash = _new_auth_code("email-verification")
            cur.execute(
                """
                UPDATE doctors
                SET email_verification_code_hash = :code_hash,
                    email_verification_expires =
                        SYSTIMESTAMP + INTERVAL '15' MINUTE,
                    email_verification_attempts = 0
                WHERE doctor_id = :doctor_id
                """,
                {"code_hash": code_hash, "doctor_id": doctor_id},
            )
            conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not _send_code(
        email,
        "Verify your Doctor's Notebook email",
        code,
        "email verification",
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Email delivery is not configured. Please try again later.",
        )
    return AuthActionResponse(message=f"A verification code was sent to {email}.")


@router.post("/verify-email", response_model=AuthActionResponse)
def verify_email(
    body: EmailVerificationCode,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT email_verification_code_hash,
                       CASE WHEN email_verification_expires > SYSTIMESTAMP
                            THEN 1 ELSE 0 END,
                       email_verification_attempts, email_verified
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                FOR UPDATE
                """,
                {"doctor_id": doctor_id},
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Account not found.",
                )
            if row[3]:
                conn.rollback()
                return AuthActionResponse(message="This email is already verified.")
            if (
                not row[0]
                or not row[1]
                or row[2] >= MAX_AUTH_CODE_ATTEMPTS
                or not hmac.compare_digest(
                    row[0],
                    _code_digest("email-verification", body.code),
                )
            ):
                if row[2] < MAX_AUTH_CODE_ATTEMPTS:
                    cur.execute(
                        """
                        UPDATE doctors
                        SET email_verification_attempts =
                            email_verification_attempts + 1
                        WHERE doctor_id = :doctor_id
                        """,
                        {"doctor_id": doctor_id},
                    )
                    conn.commit()
                else:
                    conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="The verification code is invalid or expired.",
                )
            cur.execute(
                """
                UPDATE doctors
                SET email_verified = 1,
                    email_verification_code_hash = NULL,
                    email_verification_expires = NULL,
                    email_verification_attempts = 0
                WHERE doctor_id = :doctor_id
                """,
                {"doctor_id": doctor_id},
            )
            conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return AuthActionResponse(message="Email verified successfully.")


@router.post("/forgot-password", response_model=AuthActionResponse)
def forgot_password(body: EmailRequest):
    conn = get_connection()
    code = None
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id
                FROM doctors
                WHERE LOWER(email) = LOWER(:email) AND is_active = 1
                FOR UPDATE
                """,
                {"email": body.email.strip()},
            )
            row = cur.fetchone()
            if row:
                code, code_hash = _new_auth_code("password-reset")
                cur.execute(
                    """
                    UPDATE doctors
                    SET password_reset_code_hash = :code_hash,
                        password_reset_expires = SYSTIMESTAMP + INTERVAL '15' MINUTE,
                        password_reset_attempts = 0
                    WHERE doctor_id = :doctor_id
                    """,
                    {"code_hash": code_hash, "doctor_id": row[0]},
                )
                conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if code:
        _send_code(
            body.email.strip(),
            "Reset your Doctor's Notebook password",
            code,
            "password reset",
        )
    return AuthActionResponse(
        message="If an active account uses this email, a password reset code has been sent."
    )


@router.post("/reset-password", response_model=AuthActionResponse)
def reset_password(body: PasswordReset):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id, password_reset_code_hash,
                       CASE WHEN password_reset_expires > SYSTIMESTAMP
                            THEN 1 ELSE 0 END,
                       password_reset_attempts
                FROM doctors
                WHERE LOWER(email) = LOWER(:email) AND is_active = 1
                FOR UPDATE
                """,
                {"email": body.email.strip()},
            )
            row = cur.fetchone()
            if (
                not row
                or not row[1]
                or not row[2]
                or row[3] >= MAX_AUTH_CODE_ATTEMPTS
                or not hmac.compare_digest(
                    row[1],
                    _code_digest("password-reset", body.code),
                )
            ):
                if row and row[3] < MAX_AUTH_CODE_ATTEMPTS:
                    cur.execute(
                        """
                        UPDATE doctors
                        SET password_reset_attempts = password_reset_attempts + 1
                        WHERE doctor_id = :doctor_id
                        """,
                        {"doctor_id": row[0]},
                    )
                    conn.commit()
                else:
                    conn.rollback()
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="The reset code is invalid or expired.",
                )
            cur.execute(
                """
                UPDATE doctors
                SET password_hash = :password_hash,
                    password_reset_code_hash = NULL,
                    password_reset_expires = NULL,
                    password_reset_attempts = 0
                WHERE doctor_id = :doctor_id
                """,
                {
                    "password_hash": hash_password(body.new_password),
                    "doctor_id": row[0],
                },
            )
            conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return AuthActionResponse(message="Password reset. You can now sign in.")


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id, full_name, email, password_hash, specialty,
                       is_active, email_verified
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
            email_verified=bool(row[6]),
        ),
    )


def _code_digest(purpose: str, code: str) -> str:
    return hmac.new(
        JWT_SECRET.encode("utf-8"),
        f"{purpose}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


@router.get("/profile", response_model=DoctorProfile)
def get_profile(doctor_id: int = Depends(get_current_doctor_id)):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT doctor_id, full_name, email, specialty, profile_photo,
                       email_verified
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
        email_verified=bool(row[5]),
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
    email_changed = False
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
                SELECT email
                FROM doctors
                WHERE doctor_id = :doctor_id AND is_active = 1
                """,
                {"doctor_id": doctor_id},
            )
            current = cur.fetchone()
            if not current:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Account not found.",
                )
            email_changed = current[0].lower() != email.lower()
            if email_changed:
                cur.execute(
                    """
                    UPDATE doctors
                    SET full_name = :full_name,
                        email = :email,
                        specialty = :specialty,
                        profile_photo = :profile_photo,
                        email_verified = 0,
                        email_verification_code_hash = NULL,
                        email_verification_expires = NULL,
                        email_verification_attempts = 0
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
            else:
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
                SELECT doctor_id, full_name, email, specialty, profile_photo,
                       email_verified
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
        email_verified=bool(row[5]),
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
