-- Миграция: 000003_seed_admin.down.sql
DELETE FROM users WHERE email = 'admin@helpdesk.local';
