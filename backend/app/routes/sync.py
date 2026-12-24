import hashlib
import json
import re
from datetime import datetime, timezone
import oracledb
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.auth import get_current_doctor_id
from app.database import get_connection
from app.schemas import (
    SyncOperation,
    SyncPullResponse,
    SyncPushRequest,
    SyncPushResponse,
)

router = APIRouter(prefix="/sync", tags=["Sync"])
IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def _push_response(
    entity_type: str,
    client_uuid: str,
    server_id: int,
    updated_at: datetime,
    deleted_at: datetime | None,
) -> SyncPushResponse:
    return SyncPushResponse(
        entity_type=entity_type,
        client_uuid=client_uuid,
        server_id=server_id,
        updated_at=updated_at,
        deleted_at=deleted_at,
    )


def _read_idempotency_result(
    cursor,
    doctor_id: int,
    idempotency_key: str,
    payload_hash: str,
) -> SyncPushResponse | None:
    cursor.execute(
        """
        SELECT payload_hash, entity_type, client_uuid, entity_id,
               updated_at, deleted_at
        FROM sync_idempotency
        WHERE doctor_id = :doctor_id
          AND idempotency_key = :idempotency_key
        """,
        {"doctor_id": doctor_id, "idempotency_key": idempotency_key},
    )
    row = cursor.fetchone()
    if not row:
        return None
    if row[0] != payload_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This Idempotency-Key was already used for a different sync operation.",
        )
    return _push_response(row[1], row[2], int(row[3]), row[4], row[5])


def _ensure_entity_belongs_to_doctor(
    cursor,
    table: str,
    client_uuid: str,
    doctor_id: int,
) -> None:
    if table == "patients":
        cursor.execute(
            "SELECT doctor_id FROM patients WHERE client_uuid = :client_uuid",
            {"client_uuid": client_uuid},
        )
        row = cursor.fetchone()
        if row and int(row[0]) != doctor_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sync record not found.",
            )
        return

    cursor.execute(
        """
        SELECT p.doctor_id
        FROM visits v
        JOIN patients p ON p.patient_id = v.patient_id
        WHERE v.client_uuid = :client_uuid
        """,
        {"client_uuid": client_uuid},
    )
    row = cursor.fetchone()
    if row and int(row[0]) != doctor_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sync record not found.",
        )


def _apply_operation(
    cursor,
    operation: SyncOperation,
    doctor_id: int,
) -> tuple[str, int, datetime, datetime | None]:
    if operation.operation == "patient.upsert":
        _ensure_entity_belongs_to_doctor(
            cursor, "patients", operation.client_uuid, doctor_id
        )
        cursor.execute(
            """
            MERGE INTO patients p
            USING (
                SELECT :doctor_id AS doctor_id,
                       :client_uuid AS client_uuid
                FROM dual
            ) incoming
            ON (p.client_uuid = incoming.client_uuid)
            WHEN MATCHED THEN
                UPDATE SET
                    p.full_name = :full_name,
                    p.age = :age,
                    p.deleted_at = NULL
                WHERE p.doctor_id = incoming.doctor_id
            WHEN NOT MATCHED THEN
                INSERT (doctor_id, client_uuid, full_name, age)
                VALUES (:doctor_id, :client_uuid, :full_name, :age)
            """,
            {
                "doctor_id": doctor_id,
                "client_uuid": operation.client_uuid,
                "full_name": operation.full_name.strip(),
                "age": operation.age,
            },
        )
        cursor.execute(
            """
            SELECT patient_id, updated_at, deleted_at
            FROM patients
            WHERE doctor_id = :doctor_id
              AND client_uuid = :client_uuid
            """,
            {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient sync record not found.",
            )
        return "patient", int(row[0]), row[1], row[2]

    if operation.operation == "visit.upsert":
        cursor.execute(
            """
            SELECT patient_id
            FROM patients
            WHERE doctor_id = :doctor_id
              AND client_uuid = :patient_client_uuid
              AND deleted_at IS NULL
            """,
            {
                "doctor_id": doctor_id,
                "patient_client_uuid": operation.patient_client_uuid,
            },
        )
        patient_row = cursor.fetchone()
        if not patient_row:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The parent patient must sync before this visit.",
            )
        patient_id = int(patient_row[0])
        _ensure_entity_belongs_to_doctor(
            cursor, "visits", operation.client_uuid, doctor_id
        )
        cursor.execute(
            """
            MERGE INTO visits v
            USING (
                SELECT :patient_id AS patient_id,
                       :client_uuid AS client_uuid
                FROM dual
            ) incoming
            ON (v.client_uuid = incoming.client_uuid)
            WHEN MATCHED THEN
                UPDATE SET
                    v.patient_id = incoming.patient_id,
                    v.diagnosis = :diagnosis,
                    v.plan = :plan,
                    v.visit_date = COALESCE(:visit_date, v.visit_date),
                    v.deleted_at = NULL
            WHEN NOT MATCHED THEN
                INSERT (
                    patient_id, client_uuid, diagnosis, plan, visit_date
                )
                VALUES (
                    :patient_id, :client_uuid, :diagnosis, :plan,
                    COALESCE(:visit_date, SYSTIMESTAMP)
                )
            """,
            {
                "patient_id": patient_id,
                "client_uuid": operation.client_uuid,
                "diagnosis": operation.diagnosis.strip(),
                "plan": operation.plan.strip(),
                "visit_date": operation.visit_date,
            },
        )
        cursor.execute(
            """
            SELECT v.visit_id, v.updated_at, v.deleted_at
            FROM visits v
            JOIN patients p ON p.patient_id = v.patient_id
            WHERE p.doctor_id = :doctor_id
              AND v.client_uuid = :client_uuid
            """,
            {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Visit sync record not found.",
            )
        return "visit", int(row[0]), row[1], row[2]

    if operation.operation == "patient.delete":
        _ensure_entity_belongs_to_doctor(
            cursor, "patients", operation.client_uuid, doctor_id
        )
        cursor.execute(
            """
            UPDATE patients
            SET deleted_at = SYSTIMESTAMP
            WHERE doctor_id = :doctor_id
              AND client_uuid = :client_uuid
            """,
            {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
        )
        if cursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Patient sync record not found.",
            )
        cursor.execute(
            """
            SELECT patient_id, updated_at, deleted_at
            FROM patients
            WHERE doctor_id = :doctor_id
              AND client_uuid = :client_uuid
            """,
            {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
        )
        row = cursor.fetchone()
        return "patient", int(row[0]), row[1], row[2]

    _ensure_entity_belongs_to_doctor(cursor, "visits", operation.client_uuid, doctor_id)
    cursor.execute(
        """
        UPDATE visits v
        SET deleted_at = SYSTIMESTAMP
        WHERE v.client_uuid = :client_uuid
          AND EXISTS (
              SELECT 1
              FROM patients p
              WHERE p.patient_id = v.patient_id
                AND p.doctor_id = :doctor_id
          )
        """,
        {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
    )
    if cursor.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visit sync record not found.",
        )
    cursor.execute(
        """
        SELECT v.visit_id, v.updated_at, v.deleted_at
        FROM visits v
        JOIN patients p ON p.patient_id = v.patient_id
        WHERE p.doctor_id = :doctor_id
          AND v.client_uuid = :client_uuid
        """,
        {"doctor_id": doctor_id, "client_uuid": operation.client_uuid},
    )
    row = cursor.fetchone()
    return "visit", int(row[0]), row[1], row[2]


@router.post("/push", response_model=SyncPushResponse)
def push_sync_operation(
    body: SyncPushRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    doctor_id: int = Depends(get_current_doctor_id),
):
    if not IDEMPOTENCY_KEY_PATTERN.fullmatch(idempotency_key):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key must be 1-128 URL-safe characters.",
        )

    operation = body.operation
    serialized = json.dumps(
        operation.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    )
    payload_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            replay = _read_idempotency_result(
                cur, doctor_id, idempotency_key, payload_hash
            )
            if replay:
                return replay

            entity_type, server_id, updated_at, deleted_at = _apply_operation(
                cur, operation, doctor_id
            )
            cur.execute(
                """
                INSERT INTO sync_idempotency (
                    doctor_id, idempotency_key, payload_hash, entity_type,
                    client_uuid, entity_id, updated_at, deleted_at
                )
                VALUES (
                    :doctor_id, :idempotency_key, :payload_hash, :entity_type,
                    :client_uuid, :entity_id, :updated_at, :deleted_at
                )
                """,
                {
                    "doctor_id": doctor_id,
                    "idempotency_key": idempotency_key,
                    "payload_hash": payload_hash,
                    "entity_type": entity_type,
                    "client_uuid": operation.client_uuid,
                    "entity_id": server_id,
                    "updated_at": updated_at,
                    "deleted_at": deleted_at,
                },
            )
            conn.commit()
            return _push_response(
                entity_type,
                operation.client_uuid,
                server_id,
                updated_at,
                deleted_at,
            )
    except oracledb.IntegrityError as error:
        conn.rollback()
        oracle_error = error.args[0] if error.args else None
        if getattr(oracle_error, "code", None) == 1:
            with conn.cursor() as cur:
                replay = _read_idempotency_result(
                    cur, doctor_id, idempotency_key, payload_hash
                )
                if replay:
                    return replay
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@router.get("/pull", response_model=SyncPullResponse)
def pull_sync_changes(
    since: datetime | None = Query(default=None),
    doctor_id: int = Depends(get_current_doctor_id),
):
    if since is not None and since.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="since must include a timezone offset.",
        )
    since_utc = since.astimezone(timezone.utc) if since else datetime(1970, 1, 1, tzinfo=timezone.utc)
    server_time = datetime.now(timezone.utc)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT patient_id, client_uuid, full_name, age, created_at,
                       updated_at, deleted_at
                FROM patients
                WHERE doctor_id = :doctor_id
                  AND updated_at > :since
                  AND updated_at <= :server_time
                ORDER BY updated_at, patient_id
                """,
                {
                    "doctor_id": doctor_id,
                    "since": since_utc,
                    "server_time": server_time,
                },
            )
            patients = [
                {
                    "patient_id": int(row[0]),
                    "client_uuid": row[1],
                    "full_name": row[2],
                    "age": int(row[3]),
                    "created_at": row[4],
                    "updated_at": row[5],
                    "deleted_at": row[6],
                }
                for row in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT v.visit_id, v.client_uuid, v.patient_id, p.client_uuid,
                       v.diagnosis, v.plan, v.visit_date, v.updated_at,
                       v.deleted_at
                FROM visits v
                JOIN patients p ON p.patient_id = v.patient_id
                WHERE p.doctor_id = :doctor_id
                  AND v.updated_at > :since
                  AND v.updated_at <= :server_time
                ORDER BY v.updated_at, v.visit_id
                """,
                {
                    "doctor_id": doctor_id,
                    "since": since_utc,
                    "server_time": server_time,
                },
            )
            visits = [
                {
                    "visit_id": int(row[0]),
                    "client_uuid": row[1],
                    "patient_id": int(row[2]),
                    "patient_client_uuid": row[3],
                    "diagnosis": row[4],
                    "plan": row[5],
                    "visit_date": row[6],
                    "updated_at": row[7],
                    "deleted_at": row[8],
                }
                for row in cur.fetchall()
            ]
    finally:
        conn.close()

    return SyncPullResponse(
        patients=patients,
        visits=visits,
        server_time=server_time,
    )
