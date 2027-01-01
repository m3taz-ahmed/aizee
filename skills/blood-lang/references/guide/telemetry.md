# Telemetry: Logging, Metrics and Tracing

`std.Log` is Blood's single write-only structured logging and span seam (`shareable`, `default std.Log.Null`).
Libraries ask for `needs { std.Log }`; roots wire sinks and exporters from `pkg/log`, `pkg/metrics`,
and `pkg/otel`.

## Structured logging and spans (`std.Log`)

- Levels (`std.log.Level`): `Trace`, `Debug`, `Info`, `Warn`, `Error` (`.as_str()`, `.severity()`).
- Fields (`std.log.Field`, borrowed, no allocation): `Str(k, v)`, `Int(k, i64)`, `Uint(k, u64)`,
  `Float(k, f64)`, `Bool(k, bool)`.
- Events: `std.Log.trace/debug/info/warn/error(msg, fields = [])` and
  `std.Log.log(level, target, msg, fields = [], ctx = .None)`.
- Spans: `std.Log.with_span` opens an `Info` span for a block and marks `SpanStatus.Error` if the
  body fails. `std.Log.span(name)` returns a linear, thread-bound `std.log.Span` (`.context()`,
  `.is_active()`, `.set_status(mut s, status)`, `.mark_error(mut s)`). Consume it with
  `Span.end(move s)` or `Span.end_with(move s, status, fields)` under the same `std.Log` provider
  chain that opened it.
- Forked tasks do not inherit the active span: capture `Span.context(s)` and pass it explicitly as
  the parent when opening a child span (see `blood map --sig 'std.Log.*'`).
- Wrap secrets in `std.Redacted<T>` so `Show`, `dbg`, and `std.Json` emit `"<REDACTED>"`.

```blood
fn record_job(id: u64) -> u64 needs { std.Log } {
    std.Log.with_span("job.run") {
        std.Log.info("started", [.Uint("id", id)])
        id + 1
    }
}
```

## Log layers (`pkg/log`, namespace `log`)

Every layer wraps `needs { std.Log }`, so stack them left-to-right above a base such as
`std.Log.Null` in one `provide`:

- `log.Stderr(config: Stderr.Config)` (also provides `Stderr.Control`; needs `Stdio, Clock`).
- `log.File(move config: File.Config)` (also provides `File.Control`; needs `Fs, Clock`;
  `fails { std.sys.IoError }`).
- `log.Ring(buf: Ring.Buffer)` (in-memory ring buffer; needs `Clock`).
- `log.Filter(min: std.log.Level)` and `log.Filter.By(move spec: Filter.Spec)`.
- `log.With(move fields)` attaches shared owned fields to downstream events and spans.

## Metrics (`pkg/metrics`, namespace `metrics`)

Pure, service-free instruments (`caps: []`):

- `Counter` (`.new()`, `.inc`, `.add(u64)`, `.get() -> u64`), `FloatCounter`, `Gauge`
  (`.set/inc/dec/add/sub/get`), `FloatGauge`, `Histogram` (`.new(buckets)`,
  `.with_default_buckets()`, `.observe(value)`), plus labeled `CounterVec`, `FloatCounterVec`,
  `GaugeVec`, `FloatGaugeVec`, and `HistogramVec`.
- `Registry.new()` / `Registry.with_config(move config)` registers instruments
  (`.counter`, `.float_counter`, `.gauge`, `.float_gauge`, `.histogram`, and `*_vec`, all
  `fails { metrics.Error }`).
- Export with `.export_prometheus() -> str`, `.export_openmetrics() -> str`, or
  `.gather() -> Vec<MetricFamily>`.

## OpenTelemetry (`pkg/otel`, `otel.http`, `otel.grpc`)

- `pkg/otel` (`otel`): `Tracer.new(move config)` (needs `std.sys.Random`, fails `std.os.Errno`)
  and `Tracer.seeded(move config, seed)`; `start_span`, `start_root`, `start_now` (needs `Clock`);
  `Span.set_str/set_int/set_float/set_bool/set_attribute/set_status/add_event/record_error/add_link`
  and `finish`/`finish_now`.
- Sampling and batching: `Sampler.{always_on, always_off, trace_id_ratio, parent_based}`,
  `BatchProcessor`, `SharedBatchProcessor`, `MemoryExporter`, plus OTLP protobuf/JSON encoders
  (`encode_export_trace_request`, `encode_spans_proto`, `encode_export_trace_json`, `encode_export_metrics_request`,
  `encode_export_logs_request`).
- `pkg/otel/http` (`otel.http`): `Config.from_env(signal = .Traces)`, `Exporter.new(move config)`,
  `export_traces/spans/metrics/logs` and `flush_batch/flush_all/flush_shared_batch/flush_shared_all`
  (need `http.Client, std.sys.Clock`). Bridge `std.Log` with `Queue.new(capacity = 4096)`,
  `LogSink.Config.from_env()`, `layer otel.http.LogSink` (skips exporting unsampled spans while
  still exporting correlated logs), and `drain_once` / `run_worker` / `with_worker`. Put
  `std.Log.Null` and `http.Client` in an outer `provide` and `LogSink` in a nested inner `provide`
  (or inside `with_worker`) so a logging client does not wire back to `LogSink` and recurse.
- Header propagation (`otel.http`): `inject_trace_context`, `extract_trace_context`,
  `inject_baggage`, `extract_baggage` on `http.ClientHeaders`.
- `pkg/otel/grpc` (`otel.grpc`): `Config.from_env()`, `Exporter.new(move config)`,
  `export_traces/spans/metrics/logs` (need `Net, Poll, Clock, tls.Tls`).
- Host snapshots: `std.sys.HostTelemetry` (`default HostTelemetry.Live`, needs `std.os.Libc`) exposes `sample()` for
  host CPU, cgroup, and PSI readings.

See also: `blood guide effects`, `blood guide http`, `blood guide concurrency`.
