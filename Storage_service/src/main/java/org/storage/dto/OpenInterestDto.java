package org.storage.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.math.BigDecimal;
import java.time.Instant;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class OpenInterestDto {
    private String symbol;
    private BigDecimal openInterest;
    private String source;
    private Instant timestamp;
}
