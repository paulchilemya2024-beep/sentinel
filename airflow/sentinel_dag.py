from datetime import datetime, timedelta, timezone

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    dag_id="sentinel_security_analytics",
    schedule="@daily",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=1), "execution_timeout": timedelta(minutes=20)},
) as dag:
    previous = None
    for stage in ("ingest", "transform", "train", "evaluate", "graph", "publish"):
        task = BashOperator(
            task_id=stage,
            bash_command=f'/usr/local/bin/python -m sentinel.batch {stage} --batch "$SENTINEL_BATCH" --seed "$SENTINEL_SEED"',
            env={"SENTINEL_BATCH": "scheduled-{{ ts_nodash }}", "SENTINEL_SEED": "{{ ds_nodash }}"},
            append_env=True,
            cwd="/app",
        )
        if previous is not None:
            previous >> task
        previous = task

