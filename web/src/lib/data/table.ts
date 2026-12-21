// Decodes the columnar tables of the public files into objects.

export interface Columnar<T = unknown> {
  columns: string[];
  rows: T[][];
}

/** Returns one object per row, keyed by column name. Throws on a malformed row. */
export function decodeColumns<T = unknown>(table: Columnar<T>): Record<string, T>[] {
  const { columns, rows } = table;
  if (new Set(columns).size !== columns.length) throw new Error('duplicate column name');
  return rows.map((row, i) => {
    if (row.length !== columns.length) {
      throw new Error(`row ${i} has ${row.length} cells, expected ${columns.length}`);
    }
    const out: Record<string, T> = {};
    columns.forEach((c, j) => {
      out[c] = row[j];
    });
    return out;
  });
}

/** Builds a columnar table from objects. Missing values become null. */
export function encodeColumns(columns: string[], items: Record<string, unknown>[]): Columnar {
  return {
    columns,
    rows: items.map((it) => columns.map((c) => (it[c] === undefined ? null : it[c]))),
  };
}
