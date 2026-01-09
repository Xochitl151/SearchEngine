-- 回滚初始数据库结构迁移
-- 注意：此迁移不应该被回滚，因为它是初始状态

-- 如果确实需要回滚，可以删除 schema_migrations 表
-- 但这会清除所有迁移记录，不推荐

-- DROP TABLE IF EXISTS schema_migrations;

