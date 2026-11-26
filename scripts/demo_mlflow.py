"""Seed the MLflow registry with the bank's own model versions, so the Model page shows Git-to-registry lineage.

- CR-PD-0001 (M1) and CR-APP-0002 (M2): older builds with no commit and no review, then the build from the current
  Git commit, in use. A review of that commit is recorded on it, so the version history shows build, commit, review.
- FR-TXN-0003 (M3, in Git): three builds, the older two with no commit recorded; v3 is built from the current Git commit and holds the `production` alias,
  with no Proofline review yet. Reviewing M3 and syncing records the review on v3 and adds `validated`.

No metrics are logged: every number on screen comes from a Proofline review. Versions are tagged bank.demo and
replaced on each run. Uses MLFLOW_TRACKING_URI, else the local mlflow.db.

    MRF_MODEL_REPO=../proofline-demo-bank uv run python scripts/demo_mlflow.py
"""

from __future__ import annotations

import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
from mlflow import MlflowClient

from mrf.ingest import list_models
from mrf.repo.registry import tracking_uri
from mrf.repo.sources import COMMIT_TAG, folder_commit

DEMO = "bank.demo"


def register(client: MlflowClient, name: str, commits: list[str | None], description: str | None = None) -> None:
    versions = client.search_model_versions(f"name = '{name}'")
    if versions and all(v.tags.get(DEMO) == "true" for v in versions):
        client.delete_registered_model(name)  # start again at version 1
    else:
        for v in versions:
            if v.tags.get(DEMO) == "true":
                client.delete_model_version(name, v.version)
    try:
        client.get_registered_model(name)
    except mlflow.exceptions.MlflowException:
        client.create_registered_model(name, description=description)
    mlflow.set_experiment(f"bank/{name}")
    version = None
    for commit in commits:
        with mlflow.start_run(run_name=f"train {name}") as run:
            mlflow.set_tags({DEMO: "true", COMMIT_TAG: commit or ""})
        version = client.create_model_version(
            name, source=f"{run.info.artifact_uri}/model", run_id=run.info.run_id, tags={DEMO: "true"}
        )
    client.set_registered_model_alias(name, "production", version.version)


def main() -> None:
    mlflow.set_tracking_uri(tracking_uri())
    client = MlflowClient()
    models = list_models()
    if "m3" not in models:
        raise SystemExit("No M3 in the model repo")
    register(client, "FR-TXN-0003", [None, None, folder_commit(models["m3"])])
    # M1 and M2: older builds, then the build from the current commit, which the seeded review is recorded on
    for key, name, older in (("m1", "CR-PD-0001", 2), ("m2", "CR-APP-0002", 1)):
        if key in models and (commit := folder_commit(models[key])):
            register(client, name, [*[None] * older, commit])
    print(f"Seeded the bank's versions in {tracking_uri()}")


if __name__ == "__main__":
    main()
