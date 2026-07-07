package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;
import org.storage.entity.OrderBookSnapshot;

@Repository
public interface OrderBookSnapshotRepository extends JpaRepository<OrderBookSnapshot, Long> {
}
