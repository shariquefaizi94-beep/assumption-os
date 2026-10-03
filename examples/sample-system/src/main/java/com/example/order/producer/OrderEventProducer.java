package com.example.order.producer;

import com.example.order.entity.Order;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

/**
 * Kafka producer for order events.
 * 
 * ASSUMPTION: Events are partitioned by orderId.
 */
@Component
public class OrderEventProducer {
    
    private static final Logger log = LoggerFactory.getLogger(OrderEventProducer.class);
    private static final String TOPIC_ORDER_EVENTS = "order.events";
    
    private final KafkaTemplate<String, Object> kafkaTemplate;
    
    public OrderEventProducer(KafkaTemplate<String, Object> kafkaTemplate) {
        this.kafkaTemplate = kafkaTemplate;
    }
    
    public void publishOrderCreated(Order order) {
        publish(order, "ORDER_CREATED");
    }
    
    public void publishOrderPaymentRequested(Order order) {
        publish(order, "PAYMENT_REQUESTED");
    }
    
    public void publishOrderPaymentCompleted(Order order) {
        publish(order, "PAYMENT_COMPLETED");
    }
    
    private void publish(Order order, String eventType) {
        OrderEvent event = new OrderEvent(
                order.getId().toString(),
                order.getCustomerId(),
                eventType,
                order.getStatus().name(),
                order.getTotalAmount().toString()
        );
        
        // Key = orderId for partition ordering
        kafkaTemplate.send(TOPIC_ORDER_EVENTS, order.getId().toString(), event);
        
        log.info("Order event published: orderId={}, eventType={}", order.getId(), eventType);
    }
    
    public record OrderEvent(
            String orderId,
            String customerId,
            String eventType,
            String status,
            String amount
    ) {}
}
