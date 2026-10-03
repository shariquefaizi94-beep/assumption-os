# Sample System

A sample Spring Boot application designed to demonstrate AssumptionOS capabilities.

## Overview

This is a simplified order/payment system with:
- **Order Service**: Creates and manages orders
- **Payment Service**: Processes payments with idempotency guarantees
- **Kafka Integration**: Event-driven communication between services

## Implicit Assumptions

This codebase contains several implicit assumptions that AssumptionOS should discover:

### Messaging Assumptions
1. **Kafka Ordering**: Events for the same order are in the same partition (partitioned by orderId)
2. **At-Least-Once Delivery**: Consumers must handle duplicate messages
3. **Idempotent Processing**: Payment processing is idempotent via unique `external_reference`

### Data Consistency Assumptions
1. **Unique Constraint**: `external_reference` uniqueness prevents duplicate payments
2. **Optimistic Locking**: `@Version` annotation prevents concurrent modification issues
3. **Transaction Boundaries**: Payment creation and event publishing are atomic

### Reliability Assumptions
1. **Retry Safety**: Operations are safe to retry due to idempotency
2. **Idempotent Producer**: Kafka producer has `enable.idempotence=true`
3. **Manual Commit**: Consumer doesn't auto-commit (processes before ack)

### State Machine Assumptions
1. **Order State Transitions**: Orders follow a defined state machine
2. **Valid Transitions**: Only certain state transitions are allowed

## Running the Analysis

```bash
# From AssumptionOS root directory
curl -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"repository_path": "./examples/sample-system"}'
```

## Expected Discoveries

AssumptionOS should discover and generate invariants for:

| ID | Assumption | Category | Verification |
|----|------------|----------|--------------|
| ASM-001 | Payment idempotency via external_reference | idempotency | SQL constraint check |
| ASM-002 | Kafka ordering by orderId partition key | ordering | Config check |
| ASM-003 | Transaction boundary includes event publish | transactional_integrity | Static analysis |
| ASM-004 | Consumer handles duplicates | retry_safety | Runtime test |
| ASM-005 | Order state transitions are validated | data_consistency | Static analysis |

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Order     │────▶│   Kafka     │────▶│  Payment    │
│   Service   │     │   Topics    │     │  Service    │
└─────────────┘     └─────────────┘     └─────────────┘
      │                                        │
      ▼                                        ▼
┌─────────────┐                         ┌─────────────┐
│   Orders    │                         │  Payments   │
│   Table     │                         │   Table     │
└─────────────┘                         └─────────────┘
```
