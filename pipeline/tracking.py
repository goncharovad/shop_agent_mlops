"""Запись в MLflow"""
import os
import mlflow

from agent.prompts import load_prompt
from pipeline.common import ROOT, read_json

EXPERIMENT = "shop_agent_eval"
PROMPT_NAME = "shop_agent_prompt"
CATEGORY_KEYS = {"обычный": "normal", "пограничный": "boundary", "невалидный": "invalid"}


def setup():
    """Подключает MLflow к локальной базе и выбирает эксперимент"""
    mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
    if mlflow.get_experiment_by_name(EXPERIMENT) is None:
        mlflow.create_experiment(EXPERIMENT, artifact_location=(ROOT / "mlruns").as_uri())
    mlflow.set_experiment(EXPERIMENT)


def log_eval_run(prepared, metrics, run_dir, prompt_path, trace_path):
    """Один прогон возвращает параметры, теги версий, метрики и артефакты оценки, run_id"""
    setup()
    with mlflow.start_run(run_name=f"{prepared['prompt_version']}_{prepared['llm_mode']}") as run:
        mlflow.log_params({
            "prompt_version": prepared["prompt_version"],
            "model": prepared["model"],
            "llm_mode": prepared["llm_mode"],
            "temperature": prepared["temperature"],
            "eval_version": prepared["eval_version"],
            "runs_per_case": prepared["params"]["runs"],
            "threshold": prepared["params"]["threshold"]})
        mlflow.set_tags({
            "git_commit": prepared["git_commit"],
            "airflow_dag_run_id": os.environ.get("AIRFLOW_CTX_DAG_RUN_ID", "manual"),
            "git_dirty": prepared["git_dirty"],
            "prompt_sha256": prepared["prompt_sha256"],
            "eval_sha256": prepared["eval_sha256"],
            "python": prepared["python"],
            **prepared["packages"]})
        mlflow.log_metrics({
            "pass_rate": metrics["pass_rate"],
            "critical_failures": metrics["critical_failures"],
            "server_errors": metrics["server_errors"],
            "avg_tokens_in": metrics["avg_tokens_in"],
            "avg_tokens_out": metrics["avg_tokens_out"],
            "avg_seconds": metrics["avg_seconds"],
            "avg_steps": metrics["avg_steps"]})
        for category, value in metrics["by_category"].items():
            mlflow.log_metric(f"pass_rate_{CATEGORY_KEYS[category]}", value)
        mlflow.log_artifacts(str(run_dir), artifact_path="eval")
        mlflow.log_artifact(str(prompt_path), artifact_path="prompt")
        if trace_path:
            mlflow.log_artifact(trace_path, artifact_path="trace_example")
        return run.info.run_id


def mark_gate(run_dir, passed):
    """Отмечает решение gate тегом в run из mlflow.json и прикладывает gate.json"""
    setup()
    run_id = read_json(run_dir / "mlflow.json")["run_id"]
    client = mlflow.MlflowClient()
    client.set_tag(run_id, "quality_gate", "passed" if passed else "blocked")
    client.log_artifact(run_id, str(run_dir / "gate.json"), artifact_path="eval")
    return run_id


def register_prompt(prepared, run_id):
    """Регистрирует промпт в Prompt Registry, ставит алиас production и возвращает номер версии"""
    setup()
    prompt = mlflow.genai.register_prompt(
        name=PROMPT_NAME,
        template=load_prompt(prepared["prompt_version"]),
        commit_message=f"Выпуск {prepared['prompt_version']} по run {run_id}",
        tags={"prompt_version": prepared["prompt_version"], "prompt_sha256": prepared["prompt_sha256"],
              "model": prepared["model"], "run_id": run_id})
    mlflow.genai.set_prompt_alias(PROMPT_NAME, alias="production", version=prompt.version)
    mlflow.MlflowClient().set_tag(run_id, "registered_prompt", f"{PROMPT_NAME}/{prompt.version}")
    return prompt.version