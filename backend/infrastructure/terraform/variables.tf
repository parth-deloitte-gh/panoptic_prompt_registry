# AgentOS Infrastructure Variables

variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP region for resource deployment"
  type        = string
  default     = "us-central1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, staging, prod."
  }
}

variable "redis_tier" {
  description = "Memorystore Redis tier"
  type        = string
  default     = "BASIC"
}

variable "redis_memory_gb" {
  description = "Redis instance memory in GB"
  type        = number
  default     = 1
}

variable "secret_names" {
  description = "List of secrets to create in Secret Manager"
  type        = list(string)
  default = [
    "openai-api-key",
    "jira-api-token",
    "servicenow-credentials",
    "dlp-service-account-key",
  ]
}
