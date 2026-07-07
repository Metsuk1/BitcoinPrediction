package org.storage.entity;

import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.math.BigDecimal;
import java.time.Instant;

@Entity
@Table(name = "order_book_snapshots")
@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class OrderBookSnapshot {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String symbol;
    
    private Instant timestamp;

    private BigDecimal bidVolume;
    
    private BigDecimal askVolume;
    
    private BigDecimal imbalance;
}
