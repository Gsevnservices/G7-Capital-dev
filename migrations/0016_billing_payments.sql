-- 0016_billing_payments.sql — each Razorpay payment can be used once, by one firm
-- payment_id is the PRIMARY KEY (unique): a second firm can never claim it.
-- applied = 0 while the billing row is being updated, 1 once it has been.
CREATE TABLE IF NOT EXISTS billing_payments (
  payment_id      TEXT PRIMARY KEY,                  -- pay_...
  firm_code       TEXT NOT NULL,
  plan            TEXT NOT NULL,                     -- monthly or yearly
  subscription_id TEXT,
  order_id        TEXT,
  amount          INTEGER,                           -- paise
  applied         INTEGER NOT NULL DEFAULT 0,
  created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_billing_payments_firm ON billing_payments (firm_code, created_at);

-- When a renewal payment first failed. Access continues for 3 days from here.
ALTER TABLE billing ADD COLUMN past_due_since TEXT;

-- Payments taken before this table existed count as already used
INSERT OR IGNORE INTO billing_payments (payment_id, firm_code, plan, subscription_id, applied)
  SELECT razorpay_payment_id, firm_code, plan, razorpay_subscription_id, 1 FROM billing WHERE razorpay_payment_id LIKE 'pay_%';
