

PRAGMA foreign_keys=ON;
BEGIN;


ALTER TABLE trip ADD COLUMN misc_expenses_rupees REAL CHECK (misc_expenses_rupees >= 0);
ALTER TABLE trip ADD COLUMN driver_expense_rupees REAL CHECK (driver_expense_rupees >= 0);

COMMIT;
