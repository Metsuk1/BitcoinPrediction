package org.storage.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.LocalDate;

@Entity
@Table(name = "btc_daily_candles")
public class BtcDailyCandle {

    @Id
    @Column(name = "date", nullable = false)
    private LocalDate date;

    @Column(name = "open_price", precision = 30, scale = 10)
    private BigDecimal openPrice;

    @Column(name = "high_price", precision = 30, scale = 10)
    private BigDecimal highPrice;

    @Column(name = "low_price", precision = 30, scale = 10)
    private BigDecimal lowPrice;

    @Column(name = "close_price", precision = 30, scale = 10)
    private BigDecimal closePrice;

    @Column(name = "volume", precision = 30, scale = 10)
    private BigDecimal volume;

    @Column(name = "change_percent", precision = 30, scale = 10)
    private BigDecimal changePercent;

    public LocalDate getDate() {
        return date;
    }

    public void setDate(LocalDate date) {
        this.date = date;
    }

    public BigDecimal getOpenPrice() {
        return openPrice;
    }

    public void setOpenPrice(BigDecimal openPrice) {
        this.openPrice = openPrice;
    }

    public BigDecimal getHighPrice() {
        return highPrice;
    }

    public void setHighPrice(BigDecimal highPrice) {
        this.highPrice = highPrice;
    }

    public BigDecimal getLowPrice() {
        return lowPrice;
    }

    public void setLowPrice(BigDecimal lowPrice) {
        this.lowPrice = lowPrice;
    }

    public BigDecimal getClosePrice() {
        return closePrice;
    }

    public void setClosePrice(BigDecimal closePrice) {
        this.closePrice = closePrice;
    }

    public BigDecimal getVolume() {
        return volume;
    }

    public void setVolume(BigDecimal volume) {
        this.volume = volume;
    }

    public BigDecimal getChangePercent() {
        return changePercent;
    }

    public void setChangePercent(BigDecimal changePercent) {
        this.changePercent = changePercent;
    }
}
