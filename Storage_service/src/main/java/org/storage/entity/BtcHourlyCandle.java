package org.storage.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.math.BigDecimal;
import java.time.OffsetDateTime;

@Entity
@Table(name = "btc_hourly_candles")
public class BtcHourlyCandle {

    @Id
    @Column(name = "open_time", nullable = false, columnDefinition = "TIMESTAMPTZ")
    private OffsetDateTime openTime;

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

    @Column(name = "close_time", columnDefinition = "TIMESTAMPTZ")
    private OffsetDateTime closeTime;

    @Column(name = "quote_volume", precision = 30, scale = 10)
    private BigDecimal quoteVolume;

    @Column(name = "trades")
    private Long trades;

    @Column(name = "taker_buy_base", precision = 30, scale = 10)
    private BigDecimal takerBuyBase;

    @Column(name = "taker_buy_quote", precision = 30, scale = 10)
    private BigDecimal takerBuyQuote;

    public OffsetDateTime getOpenTime() {
        return openTime;
    }

    public void setOpenTime(OffsetDateTime openTime) {
        this.openTime = openTime;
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

    public OffsetDateTime getCloseTime() {
        return closeTime;
    }

    public void setCloseTime(OffsetDateTime closeTime) {
        this.closeTime = closeTime;
    }

    public BigDecimal getQuoteVolume() {
        return quoteVolume;
    }

    public void setQuoteVolume(BigDecimal quoteVolume) {
        this.quoteVolume = quoteVolume;
    }

    public Long getTrades() {
        return trades;
    }

    public void setTrades(Long trades) {
        this.trades = trades;
    }

    public BigDecimal getTakerBuyBase() {
        return takerBuyBase;
    }

    public void setTakerBuyBase(BigDecimal takerBuyBase) {
        this.takerBuyBase = takerBuyBase;
    }

    public BigDecimal getTakerBuyQuote() {
        return takerBuyQuote;
    }

    public void setTakerBuyQuote(BigDecimal takerBuyQuote) {
        this.takerBuyQuote = takerBuyQuote;
    }
}
