package com.example.payment.consumer;

import com.example.payment.service.PaymentService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.support.KafkaHeaders;
import org.springframework.messaging.handler.annotation.Header;
import org.springframework.messaging.handler.annotation.Payload;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

/**
 * Kafka consumer for payment events.
 * 
 * ASSUMPTION: Messages with the same orderId are in the same partition (ordering).
 * ASSUMPTION: Consumer must handle duplicate messages (at-least-once delivery).
 * ASSUMPTION: Processing is idempotent via external_reference uniqueness.
 */
@Component
public class PaymentEventConsumer {
    
    private static final Logger log = LoggerFactory.getLogger(PaymentEventConsumer.class);
    
    private final PaymentService paymentService;
    
    public PaymentEventConsumer(PaymentService paymentService) {
        this.paymentService = paymentService;
    }
    
    /**
     * Process payment request events.
     * 
     * Topic partitioned by orderId to ensure ordering per order.
     * Idempotency handled via unique external_reference constraint.
     */
    @KafkaListener(
        topics = "payment.requests",
        groupId = "payment-service",
        containerFactory = "kafkaListenerContainerFactory"
    )
    @Transactional
    public void onPaymentRequest(
            @Payload PaymentRequestEvent event,
            @Header(KafkaHeaders.RECEIVED_KEY) String key,
            @Header(KafkaHeaders.RECEIVED_PARTITION) int partition,
            @Header(KafkaHeaders.OFFSET) long offset
    ) {
        log.info("Received payment request: eventId={}, orderId={}, partition={}, offset={}",
                event.getEventId(), event.getOrderId(), partition, offset);
        
        try {
            // Process payment - idempotent via external_reference
            paymentService.processPayment(
                    event.getEventId(),  // Used as external_reference
                    event.getOrderId(),
                    event.getAmount(),
                    event.getCurrency()
            );
            
            log.info("Payment processed successfully: eventId={}", event.getEventId());
        } catch (DuplicatePaymentException e) {
            // Expected for retries - not an error
            log.info("Duplicate payment request ignored: eventId={}", event.getEventId());
        } catch (Exception e) {
            log.error("Failed to process payment: eventId={}", event.getEventId(), e);
            throw e; // Will trigger retry
        }
    }
    
    // Event class
    public static class PaymentRequestEvent {
        private String eventId;
        private String orderId;
        private java.math.BigDecimal amount;
        private String currency;
        
        public String getEventId() { return eventId; }
        public void setEventId(String eventId) { this.eventId = eventId; }
        public String getOrderId() { return orderId; }
        public void setOrderId(String orderId) { this.orderId = orderId; }
        public java.math.BigDecimal getAmount() { return amount; }
        public void setAmount(java.math.BigDecimal amount) { this.amount = amount; }
        public String getCurrency() { return currency; }
        public void setCurrency(String currency) { this.currency = currency; }
    }
    
    public static class DuplicatePaymentException extends RuntimeException {
        public DuplicatePaymentException(String message) {
            super(message);
        }
    }
}
