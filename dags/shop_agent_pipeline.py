"""DAG pipeline агента поддержки"""
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / "bin" / "python"
ENV = {"PROMPT_VERSION": "{{ params.prompt_version }}", "LLM_MODE": "{{ params.llm_mode }}"}


def step(name, retries=0):
    """Задача Airflow которая запускает один шаг pipeline той же командой, что и вручную"""
    return BashOperator(
        task_id=name,
        bash_command=f"cd {ROOT} && {PYTHON} -m pipeline.{name}",
        env=ENV,
        append_env=True,
        retries=retries,
        retry_delay=timedelta(seconds=30),
    )


with DAG(
    dag_id="shop_agent_pipeline",
    schedule=None,
    start_date=datetime(2026, 12, 1),
    catchup=False,
    params={
        "prompt_version": Param("v2", enum=["v1", "v2"]),
        "llm_mode": Param("fake", enum=["fake", "real"]),
    },
    tags=["shop_agent"],
):
    prepare = step("prepare")
    evaluate = step("evaluate", retries=1)
    validate = step("validate")
    publish = step("publish")
    prepare >> evaluate >> validate >> publish