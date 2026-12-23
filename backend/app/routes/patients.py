from typing import List, Optional

import oracledb
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_doctor_id
from app.database import get_connection
from app.schemas import (
    PatientCreate,
    PatientDetail,
    PatientListItem,
    PatientUpdate,
    VisitCreate,
    VisitResponse,
)

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get("", response_model=List[PatientListItem])
def list_patients(
    search: Optional[str] = Query(default=None),
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            params = {"doctor_id": doctor_id}
            search_clause = ""
            if search and search.strip():
                search_clause = "AND LOWER(p.full_name) LIKE :search"
                params["search"] = f"%{search.strip().lower()}%"

            cur.execute(
                f"""
                SELECT
                    p.patient_id,
                    p.full_name,
                    p.age,
                    v.diagnosis,
                    v.plan,
                    v.visit_date
                FROM patients p
                LEFT JOIN (
                    SELECT patient_id, diagnosis, plan, visit_date
                    FROM (
                        SELECT v.patient_id, v.diagnosis, v.plan, v.visit_date,
                               ROW_NUMBER() OVER (
                                   PARTITION BY v.patient_id
                                   ORDER BY v.visit_date DESC, v.visit_id DESC
                               ) AS rn
                        FROM visits v
                        JOIN patients owner ON owner.patient_id = v.patient_id
                        WHERE owner.doctor_id = :doctor_id
                    )
                    WHERE rn = 1
                ) v
                  ON v.patient_id = p.patient_id
                WHERE p.doctor_id = :doctor_id
                  {search_clause}
                ORDER BY NVL(v.visit_date, p.created_at) DESC
                """,
                params,
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    return [
        PatientListItem(
            patient_id=r[0],
            full_name=r[1],
            age=r[2],
            last_diagnosis=r[3],
            last_plan=r[4],
            last_visit_date=r[5],
        )
        for r in rows
    ]


@router.post("", response_model=PatientDetail, status_code=status.HTTP_201_CREATED)
def create_patient_with_first_visit(
    body: PatientCreate,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            patient_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO patients (doctor_id, full_name, age)
                VALUES (:doctor_id, :full_name, :age)
                RETURNING patient_id INTO :patient_id
                """,
                {
                    "doctor_id": doctor_id,
                    "full_name": body.full_name.strip(),
                    "age": body.age,
                    "patient_id": patient_id_var,
                },
            )
            patient_id = int(patient_id_var.getvalue()[0])

            visit_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO visits (patient_id, diagnosis, plan)
                VALUES (:patient_id, :diagnosis, :plan)
                RETURNING visit_id INTO :visit_id
                """,
                {
                    "patient_id": patient_id,
                    "diagnosis": body.diagnosis.strip(),
                    "plan": body.plan.strip(),
                    "visit_id": visit_id_var,
                },
            )
            visit_id = int(visit_id_var.getvalue()[0])

            conn.commit()

            cur.execute(
                "SELECT created_at FROM patients WHERE patient_id = :id",
                {"id": patient_id},
            )
            created_at = cur.fetchone()[0]

            cur.execute(
                "SELECT visit_date FROM visits WHERE visit_id = :id",
                {"id": visit_id},
            )
            visit_date = cur.fetchone()[0]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return PatientDetail(
        patient_id=patient_id,
        full_name=body.full_name.strip(),
        age=body.age,
        created_at=created_at,
        visits=[
            VisitResponse(
                visit_id=visit_id,
                diagnosis=body.diagnosis.strip(),
                plan=body.plan.strip(),
                visit_date=visit_date,
            )
        ],
    )


@router.put("/{patient_id}", response_model=PatientDetail)
def update_patient(
    patient_id: int,
    body: PatientUpdate,
    doctor_id: int = Depends(get_current_doctor_id),
):
    full_name = body.full_name.strip()
    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Patient name is required.",
        )

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE patients
                SET full_name = :full_name, age = :age
                WHERE patient_id = :patient_id
                  AND doctor_id = :doctor_id
                """,
                {
                    "full_name": full_name,
                    "age": body.age,
                    "patient_id": patient_id,
                    "doctor_id": doctor_id,
                },
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found.",
                )
            conn.commit()

            cur.execute(
                """
                SELECT patient_id, full_name, age, created_at
                FROM patients
                WHERE patient_id = :patient_id
                  AND doctor_id = :doctor_id
                """,
                {"patient_id": patient_id, "doctor_id": doctor_id},
            )
            patient_row = cur.fetchone()

            cur.execute(
                """
                SELECT visit_id, diagnosis, plan, visit_date
                FROM visits
                WHERE patient_id = :patient_id
                ORDER BY visit_date DESC, visit_id DESC
                """,
                {"patient_id": patient_id},
            )
            visit_rows = cur.fetchall()
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return PatientDetail(
        patient_id=patient_row[0],
        full_name=patient_row[1],
        age=patient_row[2],
        created_at=patient_row[3],
        visits=[
            VisitResponse(
                visit_id=visit[0],
                diagnosis=visit[1],
                plan=visit[2],
                visit_date=visit[3],
            )
            for visit in visit_rows
        ],
    )


@router.get("/{patient_id}", response_model=PatientDetail)
def get_patient_history(
    patient_id: int,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT patient_id, full_name, age, created_at
                FROM patients
                WHERE patient_id = :patient_id
                  AND doctor_id = :doctor_id
                """,
                {"patient_id": patient_id, "doctor_id": doctor_id},
            )
            patient_row = cur.fetchone()

            if not patient_row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found.",
                )

            cur.execute(
                """
                SELECT visit_id, diagnosis, plan, visit_date
                FROM visits
                WHERE patient_id = :patient_id
                ORDER BY visit_date DESC, visit_id DESC
                """,
                {"patient_id": patient_id},
            )
            visit_rows = cur.fetchall()
    finally:
        conn.close()

    return PatientDetail(
        patient_id=patient_row[0],
        full_name=patient_row[1],
        age=patient_row[2],
        created_at=patient_row[3],
        visits=[
            VisitResponse(
                visit_id=v[0],
                diagnosis=v[1],
                plan=v[2],
                visit_date=v[3],
            )
            for v in visit_rows
        ],
    )


@router.post(
    "/{patient_id}/visits",
    response_model=VisitResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_return_visit(
    patient_id: int,
    body: VisitCreate,
    doctor_id: int = Depends(get_current_doctor_id),
):
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1
                FROM patients
                WHERE patient_id = :patient_id
                  AND doctor_id = :doctor_id
                """,
                {"patient_id": patient_id, "doctor_id": doctor_id},
            )
            if not cur.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Patient not found.",
                )

            visit_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO visits (patient_id, diagnosis, plan)
                VALUES (:patient_id, :diagnosis, :plan)
                RETURNING visit_id INTO :visit_id
                """,
                {
                    "patient_id": patient_id,
                    "diagnosis": body.diagnosis.strip(),
                    "plan": body.plan.strip(),
                    "visit_id": visit_id_var,
                },
            )
            visit_id = int(visit_id_var.getvalue()[0])
            conn.commit()

            cur.execute(
                "SELECT visit_date FROM visits WHERE visit_id = :id",
                {"id": visit_id},
            )
            visit_date = cur.fetchone()[0]
    except HTTPException:
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return VisitResponse(
        visit_id=visit_id,
        diagnosis=body.diagnosis.strip(),
        plan=body.plan.strip(),
        visit_date=visit_date,
    )
