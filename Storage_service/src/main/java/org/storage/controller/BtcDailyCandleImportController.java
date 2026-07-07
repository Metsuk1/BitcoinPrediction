package org.storage.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.storage.dto.CsvImportResult;
import org.storage.service.BtcDailyCandleImportService;

@RestController
@RequestMapping("/api/import")
public class BtcDailyCandleImportController {

    private final BtcDailyCandleImportService importService;

    public BtcDailyCandleImportController(BtcDailyCandleImportService importService) {
        this.importService = importService;
    }

    @PostMapping("/btc-daily-candles")
    public ResponseEntity<CsvImportResult> importBtcDailyCandles() {
        return ResponseEntity.ok(importService.importCsv());
    }
}
