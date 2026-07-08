"""OpenTelemetry tracer configuration for AgentOS."""

import os

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource


def configure_tracing(service_name: str) -> trace.Tracer:
    """Configure and return an OpenTelemetry tracer with GCP export."""
    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": os.environ.get("SERVICE_VERSION", "0.1.0"),
            "deployment.environment": os.environ.get("ENVIRONMENT", "development"),
        }
    )

    provider = TracerProvider(resource=resource)

    # Configure exporter based on environment
    exporter = _get_exporter()
    if exporter:
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    return trace.get_tracer(service_name)


def _get_exporter():
    """Get the appropriate span exporter for the environment."""
    environment = os.environ.get("ENVIRONMENT", "development")

    if environment == "development":
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter
        return ConsoleSpanExporter()

    # Production: use Google Cloud Trace exporter
    from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
    return CloudTraceSpanExporter()
