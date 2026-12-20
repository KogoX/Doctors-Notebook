from app.auth import hash_password
from app.database import close_db_pool, get_connection, init_db_pool

FULL_NAME = "Dr. Dennis Test"
EMAIL = "doctor@notebook.local"
PASSWORD = "Password123!"


def main():
    init_db_pool()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT doctor_id FROM doctors WHERE LOWER(email) = LOWER(:email)",
                {"email": EMAIL},
            )
            if cur.fetchone():
                print(f"Doctor {EMAIL} already exists.")
                return

            cur.execute(
                """
                INSERT INTO doctors (full_name, email, password_hash)
                VALUES (:full_name, :email, :password_hash)
                """,
                {
                    "full_name": FULL_NAME,
                    "email": EMAIL,
                    "password_hash": hash_password(PASSWORD),
                },
            )
            conn.commit()
            print(f"Created doctor: {EMAIL} / {PASSWORD}")
    finally:
        conn.close()
        close_db_pool()


if __name__ == "__main__":
    main()
