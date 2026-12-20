DECLARE
    column_count NUMBER;
BEGIN
    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'SPECIALTY';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE doctors ADD (specialty VARCHAR2(120))';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'PROFILE_PHOTO';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE 'ALTER TABLE doctors ADD (profile_photo CLOB)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'IS_ACTIVE';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (is_active NUMBER(1) DEFAULT 1 NOT NULL)';
    END IF;
END;
/
