package org.storage.repository;

import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;
import org.storage.entity.OpenInterestSnapshot;

@Repository
public interface OpenInterestSnapshotRepository extends JpaRepository<OpenInterestSnapshot, Long> {
}
