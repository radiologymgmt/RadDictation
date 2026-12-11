# Build container images, deploy Firestore rules/indexes, and apply Terraform IaC on Google Cloud
param(
    [Parameter(Mandatory = $true)][string]$ProjectId,
    [string]$Region = "us-central1",
    [string]$Tag = "2.0.0"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Repo = "$Region-docker.pkg.dev/$ProjectId/radscribe"

Write-Host "Building and pushing cloud-orchestrator and web images to $Repo..." -ForegroundColor Cyan
gcloud builds submit $Root --project=$ProjectId --tag="$Repo/cloud-orchestrator:$Tag" --file="$Root\apps\cloud-orchestrator\Dockerfile"
gcloud builds submit $Root --project=$ProjectId --tag="$Repo/web:$Tag" --file="$Root\apps\web\Dockerfile"

Write-Host "Deploying Firestore Security Rules and Composite Indexes..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "infra\firebase")
npx --yes firebase-tools@latest deploy --only firestore --project=$ProjectId --non-interactive
Pop-Location

Write-Host "Applying Terraform infrastructure (Cloud Run min_instances=0, Firestore, Healthcare API, Budget Alerts)..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "infra\terraform")
terraform init
terraform apply `
  -var="project_id=$ProjectId" `
  -var="region=$Region" `
  -var="orchestrator_image=$Repo/cloud-orchestrator:$Tag" `
  -var="web_image=$Repo/web:$Tag"
Pop-Location
