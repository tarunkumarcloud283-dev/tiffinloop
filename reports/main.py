"""Nightly repoort: yesterday's paid orders per dish, from BigQuery to a CSV file."""
import csv
import datetime
import io
import json
import os
import sys

from google.cloud import bigquery, storage

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

QUERY = """
SELECT
  JSON_VALUE(data, '$.dish') AS dish,
  COUNT(*) AS orders,
  SUM(CAST(JSON_VALUE(data, '$.quantity') AS INT64)) AS tiffins,
  SUM(CAST(JSON_VALUE(data, '$.amount') AS INT64)) AS revenue_inr
FROM `{table}`
WHERE JSON_VALUE(data, '$.type') = 'order_paid'
  AND DATE(publish_time, 'Asia/Kolkata') = @day
GROUP BY dish
ORDER BY revenue_inr DESC
"""


def log(event, severity="INFO", **fields):
    print(json.dumps({"severity": severity, "event": event, **fields}, default=str), file=sys.stdout, flush=True)


def report_day():
    """REPORT_DATE=today runs the report for today, which helps when testing."""
    today = datetime.datetime.now(IST).date()
    if os.environ.get("REPORT_DATE", "") == "today":
        return today
    return today - datetime.timedelta(days=1)


def main():
    day = report_day()
    table = os.environ["BQ_TABLE"]
    job = bigquery.Client().query(
        QUERY.format(table=table),
        job_config=bigquery.QueryJobConfig(
            query_parameters=[bigquery.ScalarQueryParameter("day", "DATE", day.isoformat())]
        ),
    )
    rows = list(job.result())

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["day", "dish", "orders", "tiffins", "revenue_inr"])
    for row in rows:
        writer.writerow([day.isoformat(), row.dish, row.orders, row.tiffins, row.revenue_inr])

    # The job's account may create files but never overwrite them, so every run,
    # and every retry, writes a new file named after its execution.
    run = os.environ.get("CLOUD_RUN_EXECUTION", "local")
    attempt = os.environ.get("CLOUD_RUN_TASK_ATTEMPT", "0")
    name = f"daily/{day.isoformat()}/{run}-{attempt}.csv"
    storage.Client().bucket(os.environ["REPORT_BUCKET"]).blob(name).upload_from_string(
        output.getvalue(), content_type="text/csv"
    )
    log(
        "report_written",
        day=day.isoformat(),
        object=name,
        dishes=len(rows),
        revenue_inr=sum(row.revenue_inr or 0 for row in rows),
    )


if __name__ == "__main__":
    main()
