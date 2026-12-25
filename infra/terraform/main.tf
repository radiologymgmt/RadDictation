locals {
  required_apis = toset([
    "run.googleapis.com",
    "cloudbuild.googleapis.com",
    "firestore.googleapis.com",
    "firebaserules.googleapis.com",
    "storage.googleapis.com",
    "healthcare.googleapis.com",
    "dlp.googleapis.com",
    "aiplatform.googleapis.com",
    "speech.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
    "cloudscheduler.googleapis.com",
    "identitytoolkit.googleapis.com",
    "iap.googleapis.com",
    "billingbudgets.googleapis.com",
  ])
}

resource "google_project_service" "apis" {
  for_each           = local.required_apis
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

# --- Artifact Registry ---
resource "google_artifact_registry_repository" "radscribe" {
  location      = var.region
  repository_id = "radscribe"
  format        = "DOCKER"
  description   = "RadScribe Non-SaMD Cloud Run container images"
  depends_on    = [google_project_service.apis]
}

# --- Least-Privilege Service Accounts ---
resource "google_service_account" "orchestrator" {
  account_id   = "radscribe-orchestrator-sa"
  display_name = "RadScribe Cloud Orchestrator (Least Privilege)"
}

resource "google_service_account" "web" {
  account_id   = "radscribe-web-sa"
  display_name = "RadScribe Unified Web App"
}

resource "google_service_account" "scheduler" {
  account_id   = "radscribe-scheduler-sa"
  display_name = "RadScribe Stale AI Flag Cleanup Scheduler"
}

resource "google_service_account" "builder" {
  account_id   = "radscribe-builder-sa"
  display_name = "RadScribe Cloud Build Image Builder (Least Privilege)"
}

locals {
  builder_roles = toset([
    "roles/storage.objectAdmin",
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
  ])
}

resource "google_project_iam_member" "builder_iam" {
  for_each = local.builder_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.builder.email}"
}

locals {
  orchestrator_roles = toset([
    "roles/datastore.user",
    "roles/storage.objectAdmin",
    "roles/healthcare.dicomEditor",
    "roles/healthcare.hl7V2Ingest",
    "roles/healthcare.fhirResourceEditor",
    "roles/dlp.user",
    "roles/aiplatform.user",
    "roles/speech.client",
    "roles/secretmanager.secretAccessor",
  ])
}

resource "google_project_iam_member" "orchestrator_iam" {
  for_each = local.orchestrator_roles
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.orchestrator.email}"
}

# --- Secret Manager (Device Pairing HMAC Key, auto-generated version 1) ---
resource "random_password" "device_token_secret" {
  length  = 48
  special = false
}

resource "google_secret_manager_secret" "device_token_secret" {
  secret_id = "radscribe-device-token-secret"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_version" "device_token_secret_v1" {
  secret      = google_secret_manager_secret.device_token_secret.id
  secret_data = random_password.device_token_secret.result
}

# --- Cloud Firestore (Default Native DB) + Security Rules ---
resource "google_firestore_database" "default" {
  project                           = var.project_id
  name                              = "(default)"
  location_id                       = var.region
  type                              = "FIRESTORE_NATIVE"
  delete_protection_state           = "DELETE_PROTECTION_ENABLED"
  point_in_time_recovery_enablement = "POINT_IN_TIME_RECOVERY_ENABLED"
  depends_on                        = [google_project_service.apis]
}

resource "google_firebaserules_ruleset" "firestore" {
  project = var.project_id
  source {
    files {
      name    = "firestore.rules"
      content = file("${path.module}/../firebase/firestore.rules")
    }
  }
  depends_on = [google_firestore_database.default]
}

resource "google_firebaserules_release" "firestore" {
  project      = var.project_id
  name         = "cloud.firestore"
  ruleset_name = google_firebaserules_ruleset.firestore.name
  depends_on   = [google_firebaserules_ruleset.firestore]
}

# --- De-Identified Priors Bucket (Uniform Access, Public Access Prevented) ---
resource "google_storage_bucket" "priors_deid" {
  name                        = "${var.project_id}-radscribe-priors-deid"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.apis]
}

# --- Cloud Healthcare API Dataset & DICOM Store ---
resource "google_healthcare_dataset" "radscribe" {
  name       = "radscribe-dicom-dataset"
  location   = var.region
  depends_on = [google_project_service.apis]
}

resource "google_healthcare_dicom_store" "priors" {
  name    = "radscribe-priors-store"
  dataset = google_healthcare_dataset.radscribe.id
}

resource "google_healthcare_hl7_v2_store" "ris_oru_store" {
  name    = "radscribe-hl7v2-oru"
  dataset = google_healthcare_dataset.radscribe.id
}

resource "google_healthcare_fhir_store" "fhir_r4_store" {
  name    = "radscribe-fhir-r4"
  dataset = google_healthcare_dataset.radscribe.id
  version = "R4"
}

# --- Cloud Run v2: Cloud Orchestrator (min_instances = 0 for $0.00 idle) ---
resource "google_cloud_run_v2_service" "orchestrator" {
  name     = "radscribe-orchestrator"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account  = google_service_account.orchestrator.email
    timeout          = "3600s"
    session_affinity = true

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.orchestrator_image
      ports {
        container_port = 8000
      }

      env {
        name  = "RADSCRIBE_ENV"
        value = "production"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_REGION"
        value = var.region
      }
      env {
        name  = "USE_IN_MEMORY_STORE"
        value = "false"
      }
      env {
        name  = "AUTH_DEV_BYPASS"
        value = tostring(var.auth_dev_bypass)
      }
      env {
        name  = "TRUST_IAP_HEADERS"
        value = "true"
      }
      env {
        name  = "IAP_ALLOWED_DOMAIN"
        value = var.iap_allowed_domain
      }
      env {
        name  = "ADMIN_EMAILS"
        value = var.admin_emails
      }
      env {
        name  = "TRUSTED_SCHEDULER_SA"
        value = google_service_account.scheduler.email
      }
      env {
        name  = "USE_MOCK_AI_ADAPTERS"
        value = tostring(var.use_mock_ai_adapters)
      }
      env {
        name  = "VERTEX_AI_MODEL"
        value = "gemini-2.5-flash"
      }
      env {
        name  = "VERTEX_FALLBACK_MODEL"
        value = "gemini-2.5-flash-lite"
      }
      env {
        name  = "ENABLE_CLOUD_DLP"
        value = "true"
      }
      env {
        name  = "STT_V2_LOCATION"
        value = var.region
      }
      env {
        name  = "STT_V2_MODEL"
        value = "chirp_2"
      }
      env {
        name  = "ORCHESTRATOR_CORS_ORIGINS"
        value = var.allowed_web_origins
      }
      env {
        name = "DEVICE_TOKEN_SECRET"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.device_token_secret.secret_id
            version = "latest"
          }
        }
      }
    }
  }

  depends_on = [
    google_project_service.apis,
    google_project_iam_member.orchestrator_iam,
    google_secret_manager_secret_version.device_token_secret_v1,
  ]
}

# --- Cloud Run v2: Unified Next.js Web App (min_instances = 0) ---
resource "google_cloud_run_v2_service" "web" {
  name     = "radscribe-web"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account  = google_service_account.web.email
    timeout          = "3600s"
    session_affinity = true

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.web_image
      ports {
        container_port = 3000
      }
      env {
        name  = "ORCHESTRATOR_INTERNAL_URL"
        value = google_cloud_run_v2_service.orchestrator.uri
      }
      env {
        name  = "NEXT_PUBLIC_USE_EMULATORS"
        value = "false"
      }
    }
  }

  lifecycle {
    ignore_changes = [scaling, client, client_version]
  }

  depends_on = [google_project_service.apis]
}

data "google_project" "current" {
  project_id = var.project_id
}

# --- Direct IAP for Cloud Run (Google Workspace Browser SSO restricted to domain) ---
resource "google_cloud_run_v2_service_iam_member" "iap_web_invoker" {
  name     = google_cloud_run_v2_service.web.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:service-${data.google_project.current.number}@gcp-sa-iap.iam.gserviceaccount.com"
}

resource "google_iap_web_cloud_run_service_iam_member" "radmgmt_domain_access" {
  project                = var.project_id
  location               = var.region
  cloud_run_service_name = google_cloud_run_v2_service.web.name
  role                   = "roles/iap.httpsResourceAccessor"
  member                 = "domain:${var.iap_allowed_domain}"
  depends_on             = [google_project_service.apis]
}

# --- Cloud Run Service-to-Service IAM: Web Proxy & Scheduler invoke Private Orchestrator ---
resource "google_cloud_run_v2_service_iam_member" "web_invoker" {
  name     = google_cloud_run_v2_service.orchestrator.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.web.email}"
}

resource "google_cloud_run_v2_service_iam_member" "scheduler_invoker" {
  name     = google_cloud_run_v2_service.orchestrator.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.scheduler.email}"
}

resource "google_cloud_scheduler_job" "expire_ai_flag" {
  name        = "radscribe-expire-stale-ai-flag"
  description = "Flips expired ai_enabled UI flag back to false every 15 minutes (backend already fails closed)"
  schedule    = "*/15 * * * *"
  time_zone   = "Etc/UTC"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.orchestrator.uri}/api/v1/runtime-flags/expire-check"
    oidc_token {
      service_account_email = google_service_account.scheduler.email
      audience              = google_cloud_run_v2_service.orchestrator.uri
    }
  }

  depends_on = [google_cloud_run_v2_service_iam_member.scheduler_invoker]
}

resource "google_cloud_scheduler_job" "learning_weekly" {
  name        = "radscribe-learning-weekly"
  description = "Runs Weekly per-radiologist report-diff review and queues rule promotion proposals"
  schedule    = "0 23 * * 0"
  time_zone   = "America/New_York"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.orchestrator.uri}/api/v1/learning/review/weekly"
    oidc_token {
      service_account_email = google_service_account.scheduler.email
      audience              = google_cloud_run_v2_service.orchestrator.uri
    }
  }

  depends_on = [google_cloud_run_v2_service_iam_member.scheduler_invoker]
}

resource "google_cloud_scheduler_job" "learning_monthly" {
  name        = "radscribe-learning-monthly"
  description = "Runs Monthly cross-user practice-wide rule promotion review"
  schedule    = "0 2 1 * *"
  time_zone   = "America/New_York"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.orchestrator.uri}/api/v1/learning/review/monthly"
    oidc_token {
      service_account_email = google_service_account.scheduler.email
      audience              = google_cloud_run_v2_service.orchestrator.uri
    }
  }

  depends_on = [google_cloud_run_v2_service_iam_member.scheduler_invoker]
}

resource "google_cloud_scheduler_job" "learning_quarterly" {
  name        = "radscribe-learning-quarterly"
  description = "Runs Quarterly template and rule hygiene review"
  schedule    = "0 3 1 1,4,7,10 *"
  time_zone   = "America/New_York"
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.orchestrator.uri}/api/v1/learning/review/quarterly"
    oidc_token {
      service_account_email = google_service_account.scheduler.email
      audience              = google_cloud_run_v2_service.orchestrator.uri
    }
  }

  depends_on = [google_cloud_run_v2_service_iam_member.scheduler_invoker]
}

# --- Hardware Defense-in-Depth: GCP Billing Budget Alert ---
resource "google_billing_budget" "radscribe_monthly_guard" {
  count           = var.billing_account_id != "" ? 1 : 0
  billing_account = var.billing_account_id
  display_name    = "RadScribe Monthly Cost Guard"

  budget_filter {
    projects = ["projects/${var.project_id}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.monthly_budget_usd)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.8
  }
  threshold_rules {
    threshold_percent = 1.0
  }

  depends_on = [google_project_service.apis]
}
