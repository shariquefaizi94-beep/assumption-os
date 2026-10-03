package com.example.payment.producer;

import com.example.payment.entity.Payment;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.support.SendResult;
import org.springframework.stereotype.Component;

import java.util.concurrent.CompletableFuture;

/**
 * Kafka producer for payment events.
 * 
 * ASSUMPTION: Events are partitioned by orderId for ordering guarantee.
 * ASSUMPTION: Producer uses idempotent settings to prevent duplicates.
 */
@Component
public class PaymentEventProducer {
    
    private static final Logger log = LoggerFactory.getLogger(PaymentEventProducer.class);
    private static final String TOPIC_PAYMENT_EVENTS = "payment.events";
    
    private final KafkaTemplate<String, Object> kafkaTemplate;
    
    public PaymentEventProducer(KafkaTemplate<String, Object> kafkaTemplate) {
        this.kafkaTemplate = kafkaTemplate;
    }
    
    /**
     * Publish payment created event.
     * 
     * Uses orderId as partition key to ensure all events for
     * the same order go to the same partition (ordering).
     */
    public void publishPaymentCreated(Payment payment) {
        PaymentEvent event = new PaymentEvent(
                payment.getId().toString(),
                payment.getOrderId(),
                payment.getExternalReference(),
                "CREATED",
                payment.getAmount().toString(),
                payment.getCurrency()
        );
        
        // Key = orderId for partition ordering
        CompletableFuture<SendResult<String, Object>> future = 
                kafkaTemplate.send(TOPIC_PAYMENT_EVENTS, payment.getOrderId(), event);
        
        future.whenComplete((result, ex) -> {
            if (ex == null) {
                log.info("Payment event published: paymentId={}, partition={}, offset={}",
                        payment.getId(),
                        result.getRecordMetadata().partition(),
                        result.getRecordMetadata().offset());
            } else {
                log.error("Failed to publish payment event: paymentId={}", payment.getId(), ex);
            }
        });
    }
    
    /**
     * Publish payment completed event.
     */
    public void publishPaymentCompleted(Payment payment) {
        PaymentEvent event = new PaymentEvent(
                payment.getId().toString(),
                payment.getOrderId(),
                payment.getExternalReference(),
                "COMPLETED",
                payment.getAmount().toString(),
                payment.getCurrency()
        );
        
        kafkaTemplate.send(TOPIC_PAYMENT_EVENTS, payment.getOrderId(), event);
    }
    
    // Event class
    public record PaymentEvent(
            String paymentId,
            String orderId,
            String externalReference,
            String eventType,
            String amount,
            String currency
    ) {}
}
