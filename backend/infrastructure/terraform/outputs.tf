# AgentOS Infrastructure Outputs

output "redis_host" {
  description = "Redis (Memorystore) instance host"
  value       = google_redis_instance.agent_cache.host
}

output "redis_port" {
  description = "Redis instance port"
  value       = google_redis_instance.agent_cache.port
}

output "gateway_url" {
  description = "Cloud Run Gateway service URL"
  value       = google_cloud_run_v2_service.gateway.uri
}

output "bff_url" {
  description = "Cloud Run BFF service URL"
  value       = google_cloud_run_v2_service.bff.uri
}

output "dlp_template_name" {
  description = "Cloud DLP inspection template resource name"
  value       = google_data_loss_prevention_inspect_template.pii_template.name
}
