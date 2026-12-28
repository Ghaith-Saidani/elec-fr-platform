locals {
  datasets = {
    raw          = "Source data, one integer partition per month"
    staging      = "dbt: cleaned sources"
    intermediate = "dbt: joins and time alignment"
    marts        = "dbt: tables for the forecast and the dashboard"
    ci           = "Small temporary tables created by pull request checks"
  }

  services = [
    "bigquery.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
  ]

  sixty_days_ms = 60 * 24 * 60 * 60 * 1000
}

resource "google_project_service" "enabled" {
  for_each = toset(local.services)

  service            = each.value
  disable_on_destroy = false
}

resource "google_bigquery_dataset" "this" {
  for_each = local.datasets

  dataset_id  = each.key
  description = each.value
  location    = var.location

  # The sandbox enforces this maximum. Declaring it avoids permanent drift.
  default_table_expiration_ms     = local.sixty_days_ms
  default_partition_expiration_ms = local.sixty_days_ms

  depends_on = [google_project_service.enabled]
}

resource "google_service_account" "pipeline" {
  account_id   = "elec-fr-pipeline"
  display_name = "Runs the daily pipeline and CI"

  depends_on = [google_project_service.enabled]
}

# Least privilege: run queries in the project, write only to our datasets.
resource "google_project_iam_member" "job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = google_service_account.pipeline.member
}

resource "google_bigquery_dataset_iam_member" "editor" {
  for_each = google_bigquery_dataset.this

  dataset_id = each.value.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = google_service_account.pipeline.member
}
