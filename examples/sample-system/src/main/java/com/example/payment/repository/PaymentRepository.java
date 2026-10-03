package com.example.payment.repository;

import com.example.payment.entity.Payment;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.stereotype.Repository;

import jakarta.persistence.LockModeType;
import java.util.Optional;
import java.util.UUID;

/**
 * Payment repository.
 * 
 * ASSUMPTION: findByExternalReference is used for idempotency checks.
 */
@Repository
public interface PaymentRepository extends JpaRepository<Payment, UUID> {
    
    /**
     * Find payment by external reference.
     * Used to check if a payment already exists (idempotency).
     */
    Optional<Payment> findByExternalReference(String externalReference);
    
    /**
     * Find payment by external reference with pessimistic lock.
     * Prevents race conditions during concurrent payment processing.
     */
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("SELECT p FROM Payment p WHERE p.externalReference = :externalReference")
    Optional<Payment> findByExternalReferenceForUpdate(String externalReference);
    
    /**
     * Check if payment exists by external reference.
     */
    boolean existsByExternalReference(String externalReference);
}
