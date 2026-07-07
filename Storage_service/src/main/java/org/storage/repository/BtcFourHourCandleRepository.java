package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.storage.entity.BtcFourHourCandle;

import java.time.OffsetDateTime;

public interface BtcFourHourCandleRepository extends JpaRepository<BtcFourHourCandle, OffsetDateTime> {
}
