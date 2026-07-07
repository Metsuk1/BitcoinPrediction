package org.storage.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.storage.dto.HourlyCsvImportResult;
import org.storage.service.BtcFourHourCandleImportService;

@RestController
@RequestMapping("/api/import")
public class BtcFourHourCandleImportController {

    private final BtcFourHourCandleImportService importService;

    public BtcFourHourCandleImportController(BtcFourHourCandleImportService importService) {
        this.importService = importService;
    }

    @PostMapping("/btc-4h-candles")
    public ResponseEntity<HourlyCsvImportResult> importBtcFourHourCandles() {
        return ResponseEntity.ok(importService.importFourHourCandles());
    }
}
