"""OpenTelemetry tracing and metrics (plan FND-06; spec S3.2, S16.1).

Providers are created per process and passed explicitly instead of being registered as
global singletons. Tests can therefore attach in-memory exporters without leaking state
between tests. Export uses OTLP over HTTP to the collector configured by
``INSUREDOCS_OTEL_EXPORTER_OTLP_ENDPOINT``. The collector forwards traces to the trace
viewer and exposes metrics for Prometheus (deploy/otel/collector.yaml).

Span and metric attributes follow the same rule as logs: no document text, queries,
prompts or secrets.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.metrics import Meter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader, PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import SpanProcessor, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Tracer

INSTRUMENTATION_SCOPE = "insuredocs"
METRIC_EXPORT_INTERVAL_MS = 10_000


@dataclass(frozen=True)
class Telemetry:
    """Tracer and meter for one process, plus the providers that own them."""

    tracer_provider: TracerProvider
    meter_provider: MeterProvider
    tracer: Tracer
    meter: Meter

    def shutdown(self) -> None:
        """Flush and stop exporters. Call once when the process exits."""
        self.tracer_provider.shutdown()
        self.meter_provider.shutdown()


def create_telemetry(
    service_name: str,
    otlp_endpoint: str | None,
    *,
    extra_span_processors: Sequence[SpanProcessor] = (),
    extra_metric_readers: Sequence[MetricReader] = (),
) -> Telemetry:
    """Create tracing and metrics for ``service_name``.

    When ``otlp_endpoint`` is ``None`` nothing is exported, except to the extra
    processors and readers supplied (used by tests).
    """
    resource = Resource.create({SERVICE_NAME: service_name})

    span_processors: list[SpanProcessor] = list(extra_span_processors)
    metric_readers: list[MetricReader] = list(extra_metric_readers)
    if otlp_endpoint is not None:
        base = otlp_endpoint.rstrip("/")
        span_processors.append(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{base}/v1/traces")))
        metric_readers.append(
            PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=f"{base}/v1/metrics"),
                export_interval_millis=METRIC_EXPORT_INTERVAL_MS,
            )
        )

    tracer_provider = TracerProvider(resource=resource)
    for processor in span_processors:
        tracer_provider.add_span_processor(processor)
    meter_provider = MeterProvider(resource=resource, metric_readers=metric_readers)

    return Telemetry(
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        tracer=tracer_provider.get_tracer(INSTRUMENTATION_SCOPE),
        meter=meter_provider.get_meter(INSTRUMENTATION_SCOPE),
    )
