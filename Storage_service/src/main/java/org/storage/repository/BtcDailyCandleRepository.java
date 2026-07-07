package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.storage.entity.BtcDailyCandle;

import java.time.LocalDate;

public interface BtcDailyCandleRepository extends JpaRepository<BtcDailyCandle, LocalDate> {
}
