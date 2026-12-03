-- Миграция: 000003_seed_admin.up.sql
-- Начальный администратор (пароль: Admin1234!)

INSERT INTO users (name, email, password_hash, role)
VALUES (
    'System Admin',
    'admin@helpdesk.local',
    '$2b$12$bNgVyG1Q0B2q5HXM5gooqegxUM8psnCDWRgt3SMJAnWnioRLwCtOG',
    'ADMIN'
)
ON CONFLICT (email) DO NOTHING;
