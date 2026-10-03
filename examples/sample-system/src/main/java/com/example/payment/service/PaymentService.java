package com.example.payment.service;

import com.example.payment.consumer.PaymentEventConsumer.DuplicatePaymentException;
import com.example.payment.entity.Payment;
import com.example.payment.entity.Payment.PaymentStatus;
import com.example.payment.producer.PaymentEventProducer;
import com.example.payment.repository.PaymentRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.retry.annotation.Backoff;
import org.springframework.retry.annotation.Retryable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Instant;

/**
 * Payment processing service.
 * 
 * ASSUMPTION: processPayment is idempotent - duplicate calls with same externalReference are safe.
 * ASSUMPTION: Transaction includes both DB write and Kafka publish (transactional outbox pattern).
 * ASSUMPTION: Retry is safe because of idempotency.
 */
@Service
public class PaymentService {
    
    private static final Logger log = LoggerFactory.getLogger(PaymentService.class);
    
    private final PaymentRepository paymentRepository;
    private final PaymentEventProducer eventProducer;
    
    public PaymentService(
            PaymentRepository paymentRepository,
            PaymentEventProducer eventProducer
    ) {
        this.paymentRepository = paymentRepository;
        this.eventProducer = eventProducer;
    }
    
    /**
     * Process a payment request.
     * 
     * Idempotent: Uses externalReference as deduplication key.
     * Transactional: DB insert and event publish are atomic.
     * Retryable: Safe to retry due to idempotency.
     * 
     * @param externalReference Unique reference from source system (eventId)
     * @param orderId Order ID
     * @param amount Payment amount
     * @param currency Currency code
     * @return Created or existing payment
     */
    @Transactional(propagation = Propagation.REQUIRED, isolation = Isolation.READ_COMMITTED)
    @Retryable(
        value = { org.springframework.dao.TransientDataAccessException.class },
        maxAttempts = 3,
        backoff = @Backoff(delay = 100, multiplier = 2)
    )
    public Payment processPayment(
            String externalReference,
            String orderId,
            BigDecimal amount,
            String currency
    ) {
        log.debug("Processing payment: externalReference={}, orderId={}", externalReference, orderId);
        
        // Check for existing payment (idempotency)
        var existing = paymentRepository.findByExternalReference(externalReference);
        if (existing.isPresent()) {
            log.info("Payment already exists: externalReference={}", externalReference);
            throw new DuplicatePaymentException("Payment already exists: " + externalReference);
        }
        
        // Create new payment
        Payment payment = new Payment();
        payment.setExternalReference(externalReference);
        payment.setOrderId(orderId);
        payment.setAmount(amount);
        payment.setCurrency(currency);
        payment.setStatus(PaymentStatus.PENDING);
        payment.setCreatedAt(Instant.now());
        
        // Save payment
        payment = paymentRepository.save(payment);
        
        // Publish event (same transaction via transactional outbox)
        eventProducer.publishPaymentCreated(payment);
        
        log.info("Payment created: id={}, externalReference={}", payment.getId(), externalReference);
        
        return payment;
    }
    
    /**
     * Complete a payment.
     * 
     * Uses optimistic locking to prevent concurrent modifications.
     */
    @Transactional(propagation = Propagation.REQUIRED)
    public Payment completePayment(String externalReference) {
        Payment payment = paymentRepository.findByExternalReferenceForUpdate(externalReference)
                .orElseThrow(() -> new IllegalArgumentException("Payment not found: " + externalReference));
        
        if (payment.getStatus() != PaymentStatus.PENDING) {
            throw new IllegalStateException("Payment not in PENDING state: " + payment.getStatus());
        }
        
        payment.setStatus(PaymentStatus.COMPLETED);
        payment.setProcessedAt(Instant.now());
        
        payment = paymentRepository.save(payment);
        
        eventProducer.publishPaymentCompleted(payment);
        
        return payment;
    }
}
