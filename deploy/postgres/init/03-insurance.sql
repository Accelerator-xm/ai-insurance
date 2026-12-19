BEGIN;

CREATE TABLE IF NOT EXISTS refresh_tokens (
    token_hash VARCHAR(64) PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE insurance_plans
    ADD COLUMN IF NOT EXISTS budget_note TEXT,
    ADD COLUMN IF NOT EXISTS version INT NOT NULL DEFAULT 1;

-- 工具恢复时可能重放同一次确认
CREATE TABLE IF NOT EXISTS plan_confirmations (
    id VARCHAR(64) PRIMARY KEY,
    plan_id UUID NOT NULL REFERENCES insurance_plans(id)
);

ALTER TABLE policies ADD COLUMN IF NOT EXISTS plan_item_id UUID REFERENCES insurance_plan_items(id);
CREATE UNIQUE INDEX IF NOT EXISTS uk_policies_plan_item ON policies(plan_item_id);

COMMIT;
