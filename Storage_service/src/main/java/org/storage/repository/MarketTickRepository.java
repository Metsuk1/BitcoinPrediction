package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.storage.entity.MarketTick;

public interface MarketTickRepository extends JpaRepository<MarketTick, Long> {
}
