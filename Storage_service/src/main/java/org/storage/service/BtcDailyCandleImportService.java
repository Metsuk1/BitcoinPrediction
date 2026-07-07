package org.storage.service;

import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVParser;
import org.apache.commons.csv.CSVRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.storage.dto.CsvImportResult;
import org.storage.entity.BtcDailyCandle;
import org.storage.repository.BtcDailyCandleRepository;

import java.io.IOException;
import java.io.Reader;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

@Service
public class BtcDailyCandleImportService {

    private static final Logger log = LoggerFactory.getLogger(BtcDailyCandleImportService.class);
    private static final DateTimeFormatter DATE_FORMATTER = DateTimeFormatter.ofPattern("M/d/yyyy");

    private final BtcDailyCandleRepository btcDailyCandleRepository;
    private final Path csvPath;

    public BtcDailyCandleImportService(
            BtcDailyCandleRepository btcDailyCandleRepository,
            @Value("${app.csv.btc-daily-path:data/btc_4y.csv}") String csvPath
    ) {
        this.btcDailyCandleRepository = btcDailyCandleRepository;
        this.csvPath = Path.of(csvPath);
    }

    @Transactional
    public CsvImportResult importCsv() {
        log.info("Starting BTC daily candles CSV import from {}", csvPath);

        List<BtcDailyCandle> candles = readCandles();
        btcDailyCandleRepository.saveAll(candles);

        log.info("Finished BTC daily candles CSV import. Imported rows={}", candles.size());
        return new CsvImportResult(candles.size());
    }

    private List<BtcDailyCandle> readCandles() {
        try (Reader reader = Files.newBufferedReader(csvPath);
             CSVParser parser = CSVFormat.DEFAULT.builder()
                     .setHeader()
                     .setSkipHeaderRecord(true)
                     .setTrim(true)
                     .build()
                     .parse(reader)) {

            List<BtcDailyCandle> candles = new ArrayList<>();
            for (CSVRecord record : parser) {
                candles.add(toCandle(record));
            }
            return candles;
        } catch (IOException e) {
            throw new IllegalStateException("Failed to read BTC daily candles CSV from " + csvPath, e);
        }
    }

    private BtcDailyCandle toCandle(CSVRecord record) {
        BtcDailyCandle candle = new BtcDailyCandle();
        candle.setDate(LocalDate.parse(value(record, "Date"), DATE_FORMATTER));
        candle.setClosePrice(parseDecimal(value(record, "Price")));
        candle.setOpenPrice(parseDecimal(value(record, "Open")));
        candle.setHighPrice(parseDecimal(value(record, "High")));
        candle.setLowPrice(parseDecimal(value(record, "Low")));
        candle.setVolume(parseVolume(value(record, "Vol.")));
        candle.setChangePercent(parseChangePercent(value(record, "Change %")));
        return candle;
    }

    private String value(CSVRecord record, String header) {
        try {
            return record.get(header).trim();
        } catch (IllegalArgumentException ignored) {
            for (Map.Entry<String, String> entry : record.toMap().entrySet()) {
                if (normalizeHeader(entry.getKey()).equals(header)) {
                    return entry.getValue().trim();
                }
            }
            throw ignored;
        }
    }

    private String normalizeHeader(String value) {
        if (value == null) {
            return "";
        }

        String normalized = value.replace("\uFEFF", "").trim();
        if (normalized.length() >= 2 && normalized.startsWith("\"") && normalized.endsWith("\"")) {
            return normalized.substring(1, normalized.length() - 1);
        }
        return normalized;
    }

    private BigDecimal parseDecimal(String value) {
        if (isBlankValue(value)) {
            return null;
        }
        return new BigDecimal(value.trim().replace(",", ""));
    }

    private BigDecimal parseVolume(String value) {
        if (isBlankValue(value)) {
            return null;
        }

        String normalized = value.trim().replace(",", "").toUpperCase(Locale.ROOT);
        BigDecimal multiplier = BigDecimal.ONE;

        if (normalized.endsWith("K")) {
            multiplier = BigDecimal.valueOf(1_000L);
            normalized = normalized.substring(0, normalized.length() - 1);
        } else if (normalized.endsWith("M")) {
            multiplier = BigDecimal.valueOf(1_000_000L);
            normalized = normalized.substring(0, normalized.length() - 1);
        } else if (normalized.endsWith("B")) {
            multiplier = BigDecimal.valueOf(1_000_000_000L);
            normalized = normalized.substring(0, normalized.length() - 1);
        }

        return new BigDecimal(normalized).multiply(multiplier);
    }

    private BigDecimal parseChangePercent(String value) {
        if (isBlankValue(value)) {
            return null;
        }
        return parseDecimal(value.replace("%", ""));
    }

    private boolean isBlankValue(String value) {
        return value == null || value.isBlank() || "-".equals(value.trim());
    }
}
