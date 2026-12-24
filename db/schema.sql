BEGIN;
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS clean;
CREATE SCHEMA IF NOT EXISTS quarantine;
CREATE SCHEMA IF NOT EXISTS ops;
CREATE TABLE IF NOT EXISTS ops.run_log(
 run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), table_name text NOT NULL,
 source_file text, source_sha256 text, contract_version text, owner_name text, git_sha text,
 started_at timestamptz DEFAULT now(),finished_at timestamptz,status text NOT NULL,
 rows_read bigint DEFAULT 0,rows_clean bigint DEFAULT 0,rows_quarantined bigint DEFAULT 0,rows_warned bigint DEFAULT 0,
 quarantine_pct numeric(6,2),newest_value timestamptz,max_age_hours numeric);
ALTER TABLE ops.run_log ADD COLUMN IF NOT EXISTS contract_sha256 text;
CREATE INDEX IF NOT EXISTS load_lookup ON ops.run_log(table_name,contract_version,source_sha256);
CREATE TABLE IF NOT EXISTS ops.check_results(
 id bigserial PRIMARY KEY, run_id uuid REFERENCES ops.run_log NOT NULL,
 table_name text, check_name text,column_name text,severity text,checked bigint,failed bigint);
CREATE TABLE IF NOT EXISTS quarantine.rejected_rows(
 id bigserial PRIMARY KEY,run_id uuid REFERENCES ops.run_log NOT NULL,
 table_name text,row_num bigint NOT NULL,column_name text,check_name text,reason text NOT NULL,row_data jsonb NOT NULL);
CREATE INDEX IF NOT EXISTS rejected_lookup ON quarantine.rejected_rows(run_id,row_num);
CREATE OR REPLACE VIEW ops.v_run_summary AS SELECT * FROM ops.run_log;
CREATE OR REPLACE VIEW ops.v_quarantine_by_reason AS
 SELECT run_id,table_name,column_name,check_name,count(*) failures,count(distinct row_num) affected_rows
 FROM quarantine.rejected_rows GROUP BY 1,2,3,4;
CREATE OR REPLACE VIEW ops.v_check_pass_rate AS
 SELECT *,1-failed::numeric/nullif(checked,0) pass_rate FROM ops.check_results;
CREATE OR REPLACE VIEW ops.v_freshness AS
 SELECT DISTINCT ON(table_name) table_name,contract_version,owner_name,newest_value,max_age_hours,
 extract(epoch FROM now()-newest_value)/3600 hours_old FROM ops.run_log
 WHERE status IN ('SUCCESS','SUCCESS_WITH_WARNINGS') AND newest_value IS NOT NULL
 ORDER BY table_name,finished_at DESC NULLS LAST;
CREATE TABLE IF NOT EXISTS raw.orders(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "order_id" text,
  "plant_id" text,
  "customer" text,
  "product_code" text,
  "quantity" text,
  "unit_price" text,
  "status" text,
  "order_date" text,
  "discount" text,
  row_num bigint NOT NULL,
  PRIMARY KEY(run_id,row_num));
CREATE TABLE IF NOT EXISTS clean.orders(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "order_id" text NOT NULL,
  "plant_id" bigint NOT NULL,
  "customer" text NOT NULL,
  "product_code" text NOT NULL,
  "quantity" bigint NOT NULL,
  "unit_price" numeric NOT NULL,
  "status" text NOT NULL,
  "order_date" date NOT NULL,
  "discount" numeric,
  PRIMARY KEY(order_id));
CREATE TABLE IF NOT EXISTS raw.plants(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "plant_id" text,
  "city" text,
  row_num bigint NOT NULL,
  PRIMARY KEY(run_id,row_num));
CREATE TABLE IF NOT EXISTS clean.plants(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "plant_id" bigint NOT NULL,
  "city" text NOT NULL,
  PRIMARY KEY(plant_id));
CREATE TABLE IF NOT EXISTS raw.production(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "batch_id" text,
  "plant_id" text,
  "units" text,
  "produced_on" text,
  row_num bigint NOT NULL,
  PRIMARY KEY(run_id,row_num));
CREATE TABLE IF NOT EXISTS clean.production(
  run_id uuid NOT NULL REFERENCES ops.run_log,
  "batch_id" bigint NOT NULL,
  "plant_id" bigint NOT NULL,
  "units" bigint NOT NULL,
  "produced_on" date NOT NULL,
  PRIMARY KEY(batch_id));
ALTER TABLE raw.plants ADD COLUMN IF NOT EXISTS region text;
ALTER TABLE clean.plants ADD COLUMN IF NOT EXISTS region text;
COMMIT;
