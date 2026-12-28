terraform {
  required_version = ">= 1.9"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }

  # Local state on purpose: a Cloud Storage backend would need a billing account.
}

provider "google" {
  project = var.project_id
}
