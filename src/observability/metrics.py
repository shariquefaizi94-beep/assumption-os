"""Metrics collection for AssumptionOS."""

import time
from dataclasses import dataclass, field
from typing import Any

import structlog

logger = structlog.get_logger()


@dataclass
class MetricsCollector:
    """Collects and reports metrics for AssumptionOS operations."""
    
    counters: dict[str, int] = field(default_factory=dict)
    gauges: dict[str, float] = field(default_factory=dict)
    histograms: dict[str, list[float]] = field(default_factory=dict)
    timers: dict[str, float] = field(default_factory=dict)
    
    def increment(self, name: str, value: int = 1) -> None:
        """Increment a counter."""
        self.counters[name] = self.counters.get(name, 0) + value
    
    def gauge(self, name: str, value: float) -> None:
        """Set a gauge value."""
        self.gauges[name] = value
    
    def histogram(self, name: str, value: float) -> None:
        """Add a value to a histogram."""
        if name not in self.histograms:
            self.histograms[name] = []
        self.histograms[name].append(value)
    
    def time_start(self, name: str) -> None:
        """Start a timer."""
        self.timers[f"{name}_start"] = time.time()
    
    def time_end(self, name: str) -> float:
        """End a timer and return duration in ms."""
        start = self.timers.get(f"{name}_start", time.time())
        duration_ms = (time.time() - start) * 1000
        self.histogram(f"{name}_duration_ms", duration_ms)
        return duration_ms
    
    def get_summary(self) -> dict[str, Any]:
        """Get summary of all metrics."""
        summary: dict[str, Any] = {
            "counters": dict(self.counters),
            "gauges": dict(self.gauges),
            "histograms": {},
        }
        
        for name, values in self.histograms.items():
            if values:
                sorted_vals = sorted(values)
                summary["histograms"][name] = {
                    "count": len(values),
                    "min": min(values),
                    "max": max(values),
                    "avg": sum(values) / len(values),
                    "p50": sorted_vals[len(sorted_vals) // 2],
                    "p95": sorted_vals[int(len(sorted_vals) * 0.95)] if len(sorted_vals) > 1 else sorted_vals[0],
                }
        
        return summary
    
    def reset(self) -> None:
        """Reset all metrics."""
        self.counters.clear()
        self.gauges.clear()
        self.histograms.clear()
        self.timers.clear()


# Global metrics instance
_metrics = MetricsCollector()


def get_metrics() -> MetricsCollector:
    """Get the global metrics collector."""
    return _metrics
