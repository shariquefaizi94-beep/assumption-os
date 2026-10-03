"""Evaluation framework for AssumptionOS.

Measures the quality and accuracy of assumption discovery.
"""

from .metrics import EvaluationMetrics, EvaluationResult, GroundTruth
from .runner import EvaluationRunner

__all__ = ["EvaluationMetrics", "EvaluationResult", "GroundTruth", "EvaluationRunner"]
