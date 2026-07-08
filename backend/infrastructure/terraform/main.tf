# AgentOS Infrastructure - Terraform Configuration
# Manages Redis, Secret Manager, and DLP resources

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
  }

  backend "gcs" {
    bucket = "agentos-terraform-state"
    prefix = "terraform/state"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# --- Redis (Memorystore) for Circuit Breaker & Caching ---

resource "google_redis_instance" "agent_cache" {
  name           = "agentos-cache-${var.environment}"
  tier           = var.redis_tier
  memory_size_gb = var.redis_memory_gb
  region         = var.region

  redis_version = "REDIS_7_0"

  labels = {
    managed_by  = "agentos"
    environment = var.environment
  }

  auth_enabled            = true
  transit_encryption_mode = "SERVER_AUTHENTICATION"
}

# --- Secret Manager for API Keys & Credentials ---

resource "google_secret_manager_secret" "agent_secrets" {
  for_each  = toset(var.secret_names)
  secret_id = "agentos-${each.key}-${var.environment}"

  replication {
    auto {}
  }

  labels = {
    managed_by  = "agentos"
    environment = var.environment
  }
}

# --- Cloud DLP Inspection Template ---

resource "google_data_loss_prevention_inspect_template" "pii_template" {
  parent       = "projects/${var.project_id}/locations/${var.region}"
  display_name = "AgentOS PII Inspection Template"
  description  = "Detects PII in agent inputs and outputs"

  inspect_config {
    info_types {
      name = "PERSON_NAME"
    }
    info_types {
      name = "EMAIL_ADDRESS"
    }
    info_types {
      name = "PHONE_NUMBER"
    }
    info_types {
      name = "CREDIT_CARD_NUMBER"
    }
    info_types {
      name = "US_SOCIAL_SECURITY_NUMBER"
    }

    min_likelihood = "LIKELY"

    limits {
      max_findings_per_request = 100
    }
  }
}

# --- Cloud Run Services ---

resource "google_cloud_run_v2_service" "gateway" {
  name     = "agentos-gateway-${var.environment}"
  location = var.region

  template {
    containers {
      image = "${var.region}-docker.pkg.dev/${var.project_id}/agentos/gateway:latest"

      env {
        name  = "REDIS_URL"
        value = "redis://${google_redis_instance.agent_cache.host}:${google_redis_instance.agent_cache.port}"
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "1Gi"
        }
      }
    }

    scaling {
      min_instance_count = var.environment == "prod" ? 1 : 0
      max_instance_count = 10
    }
  }
}

resource "google_cloud_run_v2_service" "bff" {
  name     = "agentos-bff-${var.environment}"
  location = var.region

  template {
    containers {
      image = "${var.region}-docker.pkg.dev/${var.project_id}/agentos/bff:latest"

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "ENVIRONMENT"
        value = var.environment
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "1Gi"
        }
      }
    }

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }
  }
}
