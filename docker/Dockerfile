FROM apache/airflow:slim-3.4.1-python3.12

USER root
RUN mkdir /opt/elec-fr && chown airflow /opt/elec-fr
USER airflow
WORKDIR /opt/elec-fr

# The project gets its own environment, apart from Airflow's. Its code is linked, not
# copied (-e), so that compose.yaml can mount `src` and edits need no rebuild.
COPY --chown=airflow pyproject.toml ./
COPY --chown=airflow src src
RUN python -m venv .venv && .venv/bin/pip install --no-cache-dir -e ".[dbt]"
