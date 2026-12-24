DECLARE
    column_count NUMBER;
    object_count NUMBER;
BEGIN
    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'PATIENTS' AND column_name = 'CLIENT_UUID';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE patients ADD (client_uuid VARCHAR2(64))';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'PATIENTS' AND column_name = 'UPDATED_AT';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE patients ADD (updated_at TIMESTAMP WITH TIME ZONE)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'PATIENTS' AND column_name = 'DELETED_AT';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE patients ADD (deleted_at TIMESTAMP WITH TIME ZONE)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'VISITS' AND column_name = 'CLIENT_UUID';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE visits ADD (client_uuid VARCHAR2(64))';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'VISITS' AND column_name = 'UPDATED_AT';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE visits ADD (updated_at TIMESTAMP WITH TIME ZONE)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'VISITS' AND column_name = 'DELETED_AT';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE visits ADD (deleted_at TIMESTAMP WITH TIME ZONE)';
    END IF;

    UPDATE patients
    SET client_uuid = 'legacy-patient-' || TO_CHAR(patient_id)
    WHERE client_uuid IS NULL;
    UPDATE patients
    SET updated_at = FROM_TZ(CAST(created_at AS TIMESTAMP), 'UTC')
    WHERE updated_at IS NULL;
    UPDATE visits
    SET client_uuid = 'legacy-visit-' || TO_CHAR(visit_id)
    WHERE client_uuid IS NULL;
    UPDATE visits
    SET updated_at = FROM_TZ(CAST(visit_date AS TIMESTAMP), 'UTC')
    WHERE updated_at IS NULL;

    EXECUTE IMMEDIATE
        'ALTER TABLE patients MODIFY (client_uuid NOT NULL, updated_at DEFAULT SYSTIMESTAMP NOT NULL)';
    EXECUTE IMMEDIATE
        'ALTER TABLE visits MODIFY (client_uuid NOT NULL, updated_at DEFAULT SYSTIMESTAMP NOT NULL)';

    SELECT COUNT(*) INTO object_count
    FROM user_indexes
    WHERE index_name = 'SYNC_PATIENT_UUID_UQ';
    IF object_count = 0 THEN
        EXECUTE IMMEDIATE
            'CREATE UNIQUE INDEX sync_patient_uuid_uq ON patients (client_uuid)';
    END IF;

    SELECT COUNT(*) INTO object_count
    FROM user_indexes
    WHERE index_name = 'SYNC_VISIT_UUID_UQ';
    IF object_count = 0 THEN
        EXECUTE IMMEDIATE
            'CREATE UNIQUE INDEX sync_visit_uuid_uq ON visits (client_uuid)';
    END IF;

    SELECT COUNT(*) INTO object_count
    FROM user_tables
    WHERE table_name = 'SYNC_IDEMPOTENCY';
    IF object_count = 0 THEN
        EXECUTE IMMEDIATE q'[
            CREATE TABLE sync_idempotency (
                doctor_id NUMBER NOT NULL,
                idempotency_key VARCHAR2(128) NOT NULL,
                payload_hash VARCHAR2(64) NOT NULL,
                entity_type VARCHAR2(16) NOT NULL,
                client_uuid VARCHAR2(64) NOT NULL,
                entity_id NUMBER NOT NULL,
                updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
                deleted_at TIMESTAMP WITH TIME ZONE,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT SYSTIMESTAMP NOT NULL,
                CONSTRAINT sync_idempotency_pk
                    PRIMARY KEY (doctor_id, idempotency_key)
            )
        ]';
    END IF;
END;
/

CREATE OR REPLACE TRIGGER sync_patients_timestamp_trg
BEFORE INSERT OR UPDATE ON patients
FOR EACH ROW
BEGIN
    IF INSERTING AND :NEW.client_uuid IS NULL THEN
        :NEW.client_uuid := RAWTOHEX(SYS_GUID());
    END IF;
    :NEW.updated_at := SYSTIMESTAMP;
END;
/

CREATE OR REPLACE TRIGGER sync_visits_timestamp_trg
BEFORE INSERT OR UPDATE ON visits
FOR EACH ROW
BEGIN
    IF INSERTING AND :NEW.client_uuid IS NULL THEN
        :NEW.client_uuid := RAWTOHEX(SYS_GUID());
    END IF;
    :NEW.updated_at := SYSTIMESTAMP;
END;
/
