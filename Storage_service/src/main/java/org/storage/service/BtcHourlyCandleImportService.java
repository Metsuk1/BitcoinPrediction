package org.storage.service;

import org.apache.commons.csv.CSVFormat;
import org.apache.commons.csv.CSVParser;
import org.apache.commons.csv.CSVRecord;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.DataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.storage.dto.HourlyCsvImportResult;
import org.storage.entity.BtcHourlyCandle;
import org.storage.repository.BtcHourlyCandleRepository;

import java.io.IOException;
import java.io.Reader;
import java.math.BigDecimal;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

@Service
public class BtcHourlyCandleImportService {

    private static final Logger log = LoggerFactory.getLogger(BtcHourlyCandleImportService.class);
    private static final int BATCH_SIZE = 1_000;
    private static final String UPSERT_SQL = """
            INSERT INTO btc_hourly_candles (
                open_time,
                open_price,
                high_price,
                low_price,
                close_price,
                volume,
                close_time,
                quote_volume,
                trades,
                taker_buy_base,
                taker_buy_quote
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (open_time) DO UPDATE SET
                open_price = EXCLUDED.open_price,
                high_price = EXCLUDED.high_price,
                low_price = EXCLUDED.low_price,
                close_price = EXCLUDED.close_price,
                volume = EXCLUDED.volume,
                close_time = EXCLUDED.close_time,
                quote_volume = EXCLUDED.quote_volume,
                trades = EXCLUDED.trades,
                taker_buy_base = EXCLUDED.taker_buy_base,
                taker_buy_quote = EXCLUDED.taker_buy_quote
            """;
    private static final ZoneOffset CSV_TIME_OFFSET = ZoneOffset.UTC;
    private static final List<DateTimeFormatter> DATE_TIME_FORMATTERS = List.of(
            DateTimeFormatter.ofPattern("M/d/uuuu H:mm"),
            DateTimeFormatter.ofPattern("M/d/uuuu H:mm:ss"),
            DateTimeFormatter.ofPattern("uuuu-MM-dd H:mm"),
            DateTimeFormatter.ofPattern("uuuu-MM-dd H:mm:ss")
    );

    private final BtcHourlyCandleRepository btcHourlyCandleRepository;
    private final JdbcTemplate jdbcTemplate;
    private final Path defaultCsvPath;

    public BtcHourlyCandleImportService(
            BtcHourlyCandleRepository btcHourlyCandleRepository,
            JdbcTemplate jdbcTemplate,
            @Value("${app.csv.btc-hourly-path:data/btc_1h.csv}") String defaultCsvPath
    ) {
        this.btcHourlyCandleRepository = btcHourlyCandleRepository;
        this.jdbcTemplate = jdbcTemplate;
        this.defaultCsvPath = Path.of(defaultCsvPath);
    }

    public HourlyCsvImportResult importHourlyCandles() {
        return importHourlyCandles(defaultCsvPath.toString());
    }

    public HourlyCsvImportResult importHourlyCandles(String filePath) {
        Path csvPath = Path.of(filePath);
        log.info("Starting BTC hourly candles CSV import from {}", csvPath);

        ImportCounters counters = new ImportCounters();
        List<BtcHourlyCandle> candles = new ArrayList<>();

        try (Reader reader = Files.newBufferedReader(csvPath);
             CSVParser parser = CSVFormat.DEFAULT.builder()
                     .setHeader()
                     .setSkipHeaderRecord(true)
                     .setTrim(true)
                     .setIgnoreSurroundingSpaces(true)
                     .build()
                     .parse(reader)) {

            for (CSVRecord record : parser) {
                try {
                    candles.add(toCandle(record));
                } catch (RuntimeException e) {
                    counters.skippedRows++;
                    log.warn("Skipping BTC hourly candle CSV row {}: {}", record.getRecordNumber(), e.getMessage());
                }
            }
        } catch (IOException e) {
            throw new IllegalStateException("Failed to read BTC hourly candles CSV from " + csvPath, e);
        }

        List<CandleImportRow> rows = markInsertOrUpdate(candles);
        writeRows(rows, counters);

        log.info(
                "Finished BTC hourly candles CSV import. Inserted rows={}, updated rows={}, skipped/error rows={}",
                counters.insertedRows,
                counters.updatedRows,
                counters.skippedRows
        );
        return new HourlyCsvImportResult(counters.insertedRows, counters.updatedRows, counters.skippedRows);
    }

    private List<CandleImportRow> markInsertOrUpdate(List<BtcHourlyCandle> candles) {
        Set<OffsetDateTime> knownOpenTimes = findExistingOpenTimes(candles);
        Set<OffsetDateTime> seenOpenTimes = new HashSet<>(knownOpenTimes);
        List<CandleImportRow> rows = new ArrayList<>(candles.size());

        for (BtcHourlyCandle candle : candles) {
            boolean update = !seenOpenTimes.add(candle.getOpenTime());
            rows.add(new CandleImportRow(candle, update));
        }
        return rows;
    }

    private Set<OffsetDateTime> findExistingOpenTimes(List<BtcHourlyCandle> candles) {
        Set<OffsetDateTime> existingOpenTimes = new HashSet<>();
        List<OffsetDateTime> openTimes = candles.stream()
                .map(BtcHourlyCandle::getOpenTime)
                .toList();

        for (int start = 0; start < openTimes.size(); start += BATCH_SIZE) {
            int end = Math.min(start + BATCH_SIZE, openTimes.size());
            btcHourlyCandleRepository.findAllById(openTimes.subList(start, end))
                    .forEach(candle -> existingOpenTimes.add(candle.getOpenTime()));
        }
        return existingOpenTimes;
    }

    private void writeRows(List<CandleImportRow> rows, ImportCounters counters) {
        for (int start = 0; start < rows.size(); start += BATCH_SIZE) {
            int end = Math.min(start + BATCH_SIZE, rows.size());
            List<CandleImportRow> batch = rows.subList(start, end);

            try {
                jdbcTemplate.batchUpdate(UPSERT_SQL, batch, BATCH_SIZE, (ps, row) -> bindCandle(ps, row.candle()));
                countWrittenRows(batch, counters);
            } catch (DataAccessException e) {
                log.warn("BTC hourly candle batch write failed for rows {}-{}. Falling back to row-by-row writes: {}",
                        start + 1, end, e.getMessage());
                writeRowsIndividually(batch, counters);
            }
        }
    }

    private void writeRowsIndividually(Collection<CandleImportRow> rows, ImportCounters counters) {
        for (CandleImportRow row : rows) {
            try {
                jdbcTemplate.update(UPSERT_SQL, ps -> bindCandle(ps, row.candle()));
                countWrittenRow(row, counters);
            } catch (DataAccessException e) {
                counters.skippedRows++;
                log.warn("Skipping BTC hourly candle with open_time {} during database write: {}",
                        row.candle().getOpenTime(), e.getMessage());
            }
        }
    }

    private void countWrittenRows(Collection<CandleImportRow> rows, ImportCounters counters) {
        for (CandleImportRow row : rows) {
            countWrittenRow(row, counters);
        }
    }

    private void countWrittenRow(CandleImportRow row, ImportCounters counters) {
        if (row.update()) {
            counters.updatedRows++;
        } else {
            counters.insertedRows++;
        }
    }

    private void bindCandle(java.sql.PreparedStatement ps, BtcHourlyCandle candle) throws java.sql.SQLException {
        ps.setObject(1, candle.getOpenTime());
        ps.setBigDecimal(2, candle.getOpenPrice());
        ps.setBigDecimal(3, candle.getHighPrice());
        ps.setBigDecimal(4, candle.getLowPrice());
        ps.setBigDecimal(5, candle.getClosePrice());
        ps.setBigDecimal(6, candle.getVolume());
        ps.setObject(7, candle.getCloseTime());
        ps.setBigDecimal(8, candle.getQuoteVolume());
        ps.setLong(9, candle.getTrades());
        ps.setBigDecimal(10, candle.getTakerBuyBase());
        ps.setBigDecimal(11, candle.getTakerBuyQuote());
    }

    private BtcHourlyCandle toCandle(CSVRecord record) {
        String openTime = requiredValue(record, "open_time");
        String closePrice = requiredValue(record, "close");

        BtcHourlyCandle candle = new BtcHourlyCandle();
        candle.setOpenTime(parseDateTime(openTime, "open_time"));
        candle.setOpenPrice(parseDecimal(value(record, "open"), "open"));
        candle.setHighPrice(parseDecimal(value(record, "high"), "high"));
        candle.setLowPrice(parseDecimal(value(record, "low"), "low"));
        candle.setClosePrice(parseDecimal(closePrice, "close"));
        candle.setVolume(parseDecimal(value(record, "volume"), "volume"));
        candle.setCloseTime(parseDateTime(requiredValue(record, "close_time"), "close_time"));
        candle.setQuoteVolume(parseDecimal(value(record, "quote_volume"), "quote_volume"));
        candle.setTrades(parseLong(value(record, "trades"), "trades"));
        candle.setTakerBuyBase(parseDecimal(value(record, "taker_buy_base"), "taker_buy_base"));
        candle.setTakerBuyQuote(parseDecimal(value(record, "taker_buy_quote"), "taker_buy_quote"));
        return candle;
    }

    private String requiredValue(CSVRecord record, String header) {
        String value = value(record, header);
        if (value.isBlank()) {
            throw new IllegalArgumentException("Missing required value for " + header);
        }
        return value;
    }

    private String value(CSVRecord record, String header) {
        for (Map.Entry<String, String> entry : record.toMap().entrySet()) {
            if (normalizeHeader(entry.getKey()).equals(header)) {
                return entry.getValue() == null ? "" : entry.getValue().trim();
            }
        }
        throw new IllegalArgumentException("Missing CSV header " + header);
    }

    private String normalizeHeader(String value) {
        if (value == null) {
            return "";
        }

        String normalized = value.replace("\uFEFF", "").trim();
        if (normalized.length() >= 2 && normalized.startsWith("\"") && normalized.endsWith("\"")) {
            return normalized.substring(1, normalized.length() - 1).trim();
        }
        return normalized;
    }

    private OffsetDateTime parseDateTime(String value, String header) {
        for (DateTimeFormatter formatter : DATE_TIME_FORMATTERS) {
            try {
                return LocalDateTime.parse(value, formatter).atOffset(CSV_TIME_OFFSET);
            } catch (DateTimeParseException ignored) {
            }
        }
        throw new IllegalArgumentException("Invalid datetime value for " + header + ": " + value);
    }

    private BigDecimal parseDecimal(String value, String header) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException("Missing numeric value for " + header);
        }

        try {
            return new BigDecimal(value.replace(",", ""));
        } catch (NumberFormatException e) {
            throw new IllegalArgumentException("Invalid numeric value for " + header + ": " + value, e);
        }
    }

    private Long parseLong(String value, String header) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException("Missing numeric value for " + header);
        }

        try {
            return Long.parseLong(value.replace(",", ""));
        } catch (NumberFormatException e) {
            throw new IllegalArgumentException("Invalid numeric value for " + header + ": " + value, e);
        }
    }

    private static class ImportCounters {
        private int insertedRows;
        private int updatedRows;
        private int skippedRows;
    }

    private record CandleImportRow(BtcHourlyCandle candle, boolean update) {
    }
}
