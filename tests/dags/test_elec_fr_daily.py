"""Needs Airflow, which is installed apart from the project: see requirements-airflow.txt."""

import pytest

pytest.importorskip("airflow")

from airflow.dag_processing.dagbag import DagBag  # noqa: E402


@pytest.fixture(scope="module")
def dag():
    bag = DagBag("dags")
    assert bag.import_errors == {}
    return bag.dags["elec_fr_daily"]


def test_tasks_run_one_after_the_other(dag):
    order = [
        "renew_raw",
        "ingest",
        "check_freshness",
        "build_models",
        "forecast",
        "publish_archive",
    ]
    assert [task.task_id for task in dag.topological_sort()] == order
    for before, after in zip(order, order[1:], strict=False):
        assert dag.get_task(before).downstream_task_ids == {after}


def test_runs_never_overlap(dag):
    assert dag.max_active_runs == 1
    assert dag.catchup is False


def test_every_task_has_retries_and_a_timeout(dag):
    for task in dag.tasks:
        assert task.retries == 2
        assert task.execution_timeout is not None


def test_no_command_is_read_as_a_template_file(dag):
    for task in dag.tasks:
        assert not task.bash_command.endswith(tuple(task.template_ext))
