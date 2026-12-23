DECLARE
    column_count NUMBER;
BEGIN
    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'EMAIL_VERIFIED';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (email_verified NUMBER(1) DEFAULT 0 NOT NULL)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'EMAIL_VERIFICATION_CODE_HASH';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (email_verification_code_hash VARCHAR2(64))';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'EMAIL_VERIFICATION_EXPIRES';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (email_verification_expires TIMESTAMP WITH TIME ZONE)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'EMAIL_VERIFICATION_ATTEMPTS';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (email_verification_attempts NUMBER(2) DEFAULT 0 NOT NULL)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'PASSWORD_RESET_CODE_HASH';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (password_reset_code_hash VARCHAR2(64))';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'PASSWORD_RESET_EXPIRES';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (password_reset_expires TIMESTAMP WITH TIME ZONE)';
    END IF;

    SELECT COUNT(*) INTO column_count
    FROM user_tab_columns
    WHERE table_name = 'DOCTORS' AND column_name = 'PASSWORD_RESET_ATTEMPTS';
    IF column_count = 0 THEN
        EXECUTE IMMEDIATE
            'ALTER TABLE doctors ADD (password_reset_attempts NUMBER(2) DEFAULT 0 NOT NULL)';
    END IF;
END;
/
