package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.storage.entity.BtcHourlyCandle;

import java.time.OffsetDateTime;

public interface BtcHourlyCandleRepository extends JpaRepository<BtcHourlyCandle, OffsetDateTime> {
}
