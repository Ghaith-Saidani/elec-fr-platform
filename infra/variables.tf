variable "project_id" {
  description = "Google Cloud project ID, without a billing account."
  type        = string
}

variable "location" {
  description = "BigQuery location. EU keeps the data in Europe."
  type        = string
  default     = "EU"
}

variable "github_repository" {
  description = "GitHub repository (owner/name) allowed to use the pipeline account."
  type        = string
  default     = "Ghaith-Saidani/elec-fr-platform"
}

variable "enable_keyless_login" {
  description = "Let GitHub Actions log in without a stored key (Workload Identity Federation)."
  type        = bool
  default     = true
}
