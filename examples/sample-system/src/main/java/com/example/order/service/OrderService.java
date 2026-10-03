package com.example.order.service;

import com.example.order.entity.Order;
import com.example.order.entity.Order.OrderStatus;
import com.example.order.producer.OrderEventProducer;
import com.example.order.repository.OrderRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/**
 * Order service.
 * 
 * ASSUMPTION: State transitions are validated before execution.
 * ASSUMPTION: Events are published after successful state change.
 */
@Service
public class OrderService {
    
    private static final Logger log = LoggerFactory.getLogger(OrderService.class);
    
    private final OrderRepository orderRepository;
    private final OrderEventProducer eventProducer;
    
    public OrderService(OrderRepository orderRepository, OrderEventProducer eventProducer) {
        this.orderRepository = orderRepository;
        this.eventProducer = eventProducer;
    }
    
    /**
     * Create a new order.
     */
    @Transactional
    public Order createOrder(String customerId, BigDecimal amount) {
        Order order = new Order();
        order.setCustomerId(customerId);
        order.setTotalAmount(amount);
        order.setStatus(OrderStatus.CREATED);
        order.setCreatedAt(Instant.now());
        
        order = orderRepository.save(order);
        
        eventProducer.publishOrderCreated(order);
        
        log.info("Order created: id={}, customerId={}", order.getId(), customerId);
        
        return order;
    }
    
    /**
     * Transition order to payment pending.
     * 
     * ASSUMPTION: Only CREATED orders can transition to PAYMENT_PENDING.
     */
    @Transactional
    public Order requestPayment(UUID orderId) {
        Order order = orderRepository.findById(orderId)
                .orElseThrow(() -> new IllegalArgumentException("Order not found: " + orderId));
        
        validateTransition(order.getStatus(), OrderStatus.PAYMENT_PENDING);
        
        order.setStatus(OrderStatus.PAYMENT_PENDING);
        order.setUpdatedAt(Instant.now());
        
        order = orderRepository.save(order);
        
        eventProducer.publishOrderPaymentRequested(order);
        
        return order;
    }
    
    /**
     * Mark order as payment completed.
     * 
     * ASSUMPTION: Only PAYMENT_PENDING orders can transition to PAYMENT_COMPLETED.
     */
    @Transactional
    public Order completePayment(UUID orderId) {
        Order order = orderRepository.findById(orderId)
                .orElseThrow(() -> new IllegalArgumentException("Order not found: " + orderId));
        
        validateTransition(order.getStatus(), OrderStatus.PAYMENT_COMPLETED);
        
        order.setStatus(OrderStatus.PAYMENT_COMPLETED);
        order.setUpdatedAt(Instant.now());
        
        order = orderRepository.save(order);
        
        eventProducer.publishOrderPaymentCompleted(order);
        
        return order;
    }
    
    /**
     * Validate state transition.
     * 
     * Valid transitions:
     * - CREATED -> PAYMENT_PENDING, CANCELLED
     * - PAYMENT_PENDING -> PAYMENT_COMPLETED, CANCELLED
     * - PAYMENT_COMPLETED -> SHIPPED, CANCELLED
     * - SHIPPED -> DELIVERED
     */
    private void validateTransition(OrderStatus current, OrderStatus target) {
        boolean valid = switch (current) {
            case CREATED -> target == OrderStatus.PAYMENT_PENDING || target == OrderStatus.CANCELLED;
            case PAYMENT_PENDING -> target == OrderStatus.PAYMENT_COMPLETED || target == OrderStatus.CANCELLED;
            case PAYMENT_COMPLETED -> target == OrderStatus.SHIPPED || target == OrderStatus.CANCELLED;
            case SHIPPED -> target == OrderStatus.DELIVERED;
            default -> false;
        };
        
        if (!valid) {
            throw new IllegalStateException(
                    "Invalid transition: " + current + " -> " + target
            );
        }
    }
}
