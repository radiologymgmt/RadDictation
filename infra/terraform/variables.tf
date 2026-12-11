variable "project_id" {
  description = "Google Cloud Project ID (BAA-eligible for HIPAA deployments)"
  type        = string
}

variable "region" {
  description = "Primary GCP region (supports Cloud Run, Firestore, Healthcare API, Vertex AI, STT V2)"
  type        = string
  default     = "us-central1"
}

variable "billing_account_id" {
  description = "Optional GCP Billing Account ID for hardware defense-in-depth budget alerts"
  type        = string
  default     = ""
}

variable "monthly_budget_usd" {
  description = "Monthly budget cap (USD) triggering billing alerts alongside the software AI kill-switch"
  type        = number
  default     = 25
}

variable "orchestrator_image" {
  description = "Container image URI for apps/cloud-orchestrator in Artifact Registry"
  type        = string
}

variable "web_image" {
  description = "Container image URI for unified apps/web in Artifact Registry"
  type        = string
}

variable "allowed_web_origins" {
  description = "Comma-separated CORS origins permitted to call cloud-orchestrator"
  type        = string
  default     = "https://radscribe-web.run.app"
}
