"""Pytest configuration and fixtures."""

import pytest
from pathlib import Path


@pytest.fixture
def sample_system_path():
    """Path to the sample system repository."""
    return Path(__file__).parent.parent / "examples" / "sample-system"


@pytest.fixture
def sample_java_code():
    """Sample Java code for testing."""
    return '''
package com.example.service;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class PaymentService {
    
    @Transactional
    public void processPayment(String orderId) {
        // Process payment
    }
}
'''


@pytest.fixture
def sample_sql_schema():
    """Sample SQL schema for testing."""
    return '''
CREATE TABLE payments (
    id UUID PRIMARY KEY,
    external_reference VARCHAR(255) NOT NULL,
    amount DECIMAL(19, 4) NOT NULL,
    CONSTRAINT uk_external_ref UNIQUE (external_reference)
);

CREATE INDEX idx_payments_external_ref ON payments(external_reference);
'''


@pytest.fixture
def sample_config():
    """Sample application config for testing."""
    return '''
spring:
  kafka:
    bootstrap-servers: localhost:9092
    consumer:
      group-id: test-group
      enable-auto-commit: false
    producer:
      acks: all
      properties:
        enable.idempotence: true
'''
