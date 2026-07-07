package org.storage.service;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.storage.dto.MarketDataDto;
import org.storage.entity.MarketTick;
import org.storage.repository.MarketTickRepository;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

@Service
public class MarketTickService {

    private static final Logger log = LoggerFactory.getLogger(MarketTickService.class);
    private static final String BTCUSDT = "BTCUSDT";

    private final MarketTickRepository marketTickRepository;

    public MarketTickService(MarketTickRepository marketTickRepository) {
        this.marketTickRepository = marketTickRepository;
    }

    public boolean saveIfBtcUsdt(MarketDataDto dto) {
        if (dto == null || dto.getSymbol() == null || !BTCUSDT.equalsIgnoreCase(dto.getSymbol())) {
            return false;
        }

        MarketTick tick = new MarketTick();
        tick.setSymbol(dto.getSymbol());
        tick.setPrice(parseDecimal(dto.getPrice()));
        tick.setVolume(parseDecimal(dto.getVolume()));
        tick.setSource(dto.getSource());
        tick.setAssetType(dto.getAssetType());
        tick.setTimestamp(OffsetDateTime.parse(dto.getTimestamp()));

        MarketTick savedTick = marketTickRepository.save(tick);
        log.info("Saved market tick id={} symbol={} timestamp={}",
                savedTick.getId(), savedTick.getSymbol(), savedTick.getTimestamp());
        return true;
    }

    private BigDecimal parseDecimal(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        return new BigDecimal(value.trim().replace(",", ""));
    }
}
