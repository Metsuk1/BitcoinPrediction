package org.storage.dto;

public record HourlyCsvImportResult(int insertedRows, int updatedRows, int skippedRows) {
}
