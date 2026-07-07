package org.storage.kafka;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Service;
import org.storage.dto.OpenInterestDto;
import org.storage.dto.OrderBookDto;
import org.storage.entity.OpenInterestSnapshot;
import org.storage.entity.OrderBookSnapshot;
import org.storage.repository.OpenInterestSnapshotRepository;
import org.storage.repository.OrderBookSnapshotRepository;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.time.LocalDateTime;
import java.time.ZoneOffset;

@Slf4j
@Service
@RequiredArgsConstructor
public class L2MarketDataConsumer {

    private final ObjectMapper objectMapper;
    private final OrderBookSnapshotRepository orderBookRepository;
    private final OpenInterestSnapshotRepository openInterestRepository;

    @KafkaListener(topics = "market.order-book")
    public void consumeOrderBook(String message) {
        // Only save snapshots in the last 15 minutes of an hour
        if (LocalDateTime.now(ZoneOffset.UTC).getMinute() < 45) {
            return;
        }

        try {
            OrderBookDto dto = objectMapper.readValue(message, OrderBookDto.class);
            
            BigDecimal bidVolume = dto.getBids().stream()
                    .map(level -> new BigDecimal(level.getSize()))
                    .reduce(BigDecimal.ZERO, BigDecimal::add);
                    
            BigDecimal askVolume = dto.getAsks().stream()
                    .map(level -> new BigDecimal(level.getSize()))
                    .reduce(BigDecimal.ZERO, BigDecimal::add);
                    
            BigDecimal totalVolume = bidVolume.add(askVolume);
            BigDecimal imbalance = BigDecimal.ZERO;
            
            if (totalVolume.compareTo(BigDecimal.ZERO) > 0) {
                imbalance = bidVolume.subtract(askVolume)
                        .divide(totalVolume, 4, RoundingMode.HALF_UP);
            }

            OrderBookSnapshot snapshot = OrderBookSnapshot.builder()
                    .symbol(dto.getSymbol())
                    .timestamp(dto.getTimestamp())
                    .bidVolume(bidVolume)
                    .askVolume(askVolume)
                    .imbalance(imbalance)
                    .build();

            orderBookRepository.save(snapshot);
            log.debug("Saved OrderBook Snapshot for {}, Imbalance: {}", dto.getSymbol(), imbalance);

        } catch (JsonProcessingException e) {
            log.error("Failed to parse OrderBook message", e);
        }
    }

    @KafkaListener(topics = "market.open-interest")
    public void consumeOpenInterest(String message) {
        // Only save snapshots in the last 15 minutes of an hour
        if (LocalDateTime.now(ZoneOffset.UTC).getMinute() < 45) {
            return;
        }

        try {
            OpenInterestDto dto = objectMapper.readValue(message, OpenInterestDto.class);
            
            OpenInterestSnapshot snapshot = OpenInterestSnapshot.builder()
                    .symbol(dto.getSymbol())
                    .timestamp(dto.getTimestamp())
                    .openInterest(dto.getOpenInterest())
                    .build();

            openInterestRepository.save(snapshot);
            log.debug("Saved OpenInterest Snapshot for {}, OI: {}", dto.getSymbol(), dto.getOpenInterest());

        } catch (JsonProcessingException e) {
            log.error("Failed to parse OpenInterest message", e);
        }
    }
}
