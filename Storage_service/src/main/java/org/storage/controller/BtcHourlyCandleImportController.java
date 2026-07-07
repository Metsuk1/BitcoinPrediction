package org.storage.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.storage.dto.HourlyCsvImportResult;
import org.storage.service.BtcHourlyCandleImportService;

@RestController
@RequestMapping("/api/import")
public class BtcHourlyCandleImportController {

    private final BtcHourlyCandleImportService importService;

    public BtcHourlyCandleImportController(BtcHourlyCandleImportService importService) {
        this.importService = importService;
    }

    @PostMapping("/btc-hourly-candles")
    public ResponseEntity<HourlyCsvImportResult> importBtcHourlyCandles() {
        return ResponseEntity.ok(importService.importHourlyCandles());
    }
}
