package org.storage.kafka;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.stereotype.Component;
import org.storage.dto.MarketDataDto;
import org.storage.service.MarketTickService;

@Component
public class MarketTickerConsumer {

    private static final Logger log = LoggerFactory.getLogger(MarketTickerConsumer.class);

    private final ObjectMapper objectMapper;
    private final MarketTickService marketTickService;

    public MarketTickerConsumer(ObjectMapper objectMapper, MarketTickService marketTickService) {
        this.objectMapper = objectMapper;
        this.marketTickService = marketTickService;
    }

    @KafkaListener(topics = "${app.kafka.market-tickers-topic:market.tickers}")
    public void consume(String message) {
        log.info("Received Kafka ticker message: {}", message);

        try {
            MarketDataDto dto = objectMapper.readValue(message, MarketDataDto.class);
            boolean saved = marketTickService.saveIfBtcUsdt(dto);
            if (!saved) {
                log.debug("Ignored market ticker message for symbol={}", dto.getSymbol());
            }
        } catch (JsonProcessingException e) {
            log.warn("Failed to parse Kafka ticker message: {}", message, e);
        } catch (RuntimeException e) {
            log.error("Failed to save Kafka ticker message: {}", message, e);
            throw e;
        }
    }
}
