output "orchestrator_url" {
  description = "Deployed RadScribe Cloud Orchestrator HTTPS URL"
  value       = google_cloud_run_v2_service.orchestrator.uri
}

output "web_url" {
  description = "Deployed RadScribe Unified Web App HTTPS URL"
  value       = google_cloud_run_v2_service.web.uri
}

output "artifact_registry_repo" {
  description = "Artifact Registry repository path"
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.radscribe.repository_id}"
}

output "priors_bucket_name" {
  description = "De-identified prior studies GCS bucket"
  value       = google_storage_bucket.priors_deid.name
}

output "healthcare_dicom_store" {
  description = "Cloud Healthcare API DICOM Store resource ID"
  value       = google_healthcare_dicom_store.priors.id
}
