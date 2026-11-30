---
title: "Column stores and analytics"
slug: "24-column-stores-and-analytics"
number: 24
module: "internals"
summary: "Columnar layout, run-length, dictionary and bit-packing compression, vectorised execution, and why OLTP and OLAP want different engines."
objectives:
  - "Explain why column stores scan faster"
  - "Describe run-length, dictionary and bit-packing compression"
  - "Separate transactional and analytical workloads"
prerequisites: ["21-pages-buffers-and-storage-layout"]
estimatedMinutes: 35
status: "review"
sources:
  - title: "Stonebraker et al., C-Store: A Column-oriented DBMS (VLDB 2005)"
    url: "https://www.vldb.org/archives/website/2005/program/paper/thu/p553-stonebraker.pdf"
  - title: "Abadi, Boncz, Harizopoulos, Idreos and Madden, The Design and Implementation of Modern Column-Oriented Database Systems (Foundations and Trends in Databases, 2013)"
    url: "https://doi.org/10.1561/1900000024"
  - title: "Boncz, Zukowski and Nes, MonetDB/X100: Hyper-Pipelining Query Execution (CIDR 2005)"
    url: "https://www.cidrdb.org/cidr2005/papers/P19.pdf"
  - title: "Apache Parquet documentation"
    url: "https://parquet.apache.org/docs/"
---

## Why this matters

An online shop keeps a `sales` table with 1 billion rows and 20 columns. An analyst runs this every morning:

```sql
SELECT region, SUM(amount)
FROM sales
WHERE sale_date >= DATE '2026-10-01'
GROUP BY region;
```

The query needs 3 of the 20 columns. In a row store such as PostgreSQL, each row is stored whole, so reading 3 columns means reading all 20. If each row takes about 188 bytes on disk, the table is about 190 GB, and a scan at 2 GB/s takes about 95 seconds, assuming nothing is cached.

Store the same table column by column, and the query reads only the 3 columns it needs: about 24 GB uncompressed, 12 seconds. Compress those columns, which works far better when similar values sit together, and it drops to about 2.5 GB. Skip the blocks whose dates are too old, and it reads well under 1 GB. The same question goes from minutes to under a second on the same disk. (All numbers here are illustrative; the worked example shows the arithmetic.)

That is why data warehouses and analytics engines are column stores. This lesson shows how the layout, the compression and the execution engine combine to get there, and why the same design is poor at the single-row writes an order system makes all day.

## Mental model

Picture the table as a spreadsheet. A row store files each row as one card: all of order 1's fields, then all of order 2's. A column store files each column as one long strip: every `region`, then every `amount`. Row *i* is the *i*-th entry of every strip.

```mermaid
flowchart LR
    subgraph Row["Row store: one page"]
        R1["1, EU, 2026-10-01, 40"]
        R2["2, US, 2026-10-01, 15"]
    end
    subgraph Col["Column store: one file per column"]
        C1["id: 1, 2, ..."]
        C2["region: EU, US, ..."]
        C3["date: 10-01, 10-01, ..."]
        C4["amount: 40, 15, ..."]
    end
```

Notice what each layout makes cheap. A row store makes "give me everything about order 2" one page read. A column store makes "give me every amount" one sequential read of one file, with no unrelated bytes in between.

## Column layout

### Files, row groups and positions

A column store keeps each column in its own sequence of blocks. Values for the same row sit at the same **position** in every column, so the engine never stores a row ID per value; position *i* in `region` and position *i* in `amount` belong together.

Most systems split the table horizontally into **row groups** (also called segments or stripes) of, say, a million rows, and store each column of a row group as a separate chunk. Apache Parquet files, for example, are organised as row groups containing one column chunk per column.

Each chunk carries small statistics, at least the minimum and maximum value. These are called **zone maps** or min-max indexes. A filter like `sale_date >= '2026-10-01'` can skip any chunk whose maximum date is earlier, without reading it. If the data is sorted or roughly ordered by date, as it is when rows arrive over time, most chunks are skipped.

### Sort order and projections

C-Store (Stonebraker and colleagues, VLDB 2005) went further. It stored groups of columns, called **projections**, each sorted on some column, and kept several projections of the same data with different sort orders. A query uses whichever projection's order suits it. Sorting matters for two reasons: zone maps become precise, and sorted columns compress extremely well, as the next section shows.

### Late materialisation

A query eventually needs rows, so the engine must stitch columns back together. **Late materialisation** delays that as long as possible:

1. Scan `sale_date` and produce the list of matching positions.
2. Read `region` and `amount` only at those positions.
3. Aggregate. Build output rows only for the final result, which here has a handful of rows.

```mermaid
flowchart LR
    D["Scan sale_date"] --> P["Matching positions"]
    P --> R["Fetch region at positions"]
    P --> A["Fetch amount at positions"]
    R --> G["Group and sum"]
    A --> G
    G --> O["Result: a few rows"]
```

Notice that no 20-column row is ever built. Abadi and colleagues' survey describes late materialisation as one of the main reasons column stores outperform a row store that merely stores columns separately.

## Compression

Values in one column share a type and often a small set of values, so they compress far better than mixed rows. Column stores pick an encoding per column chunk. Three are basic.

### Run-length encoding

**Run-length encoding (RLE)** replaces a run of repeated values with (value, count). It shines on sorted or low-cardinality columns. If 1 billion rows are sorted by `sale_date` and cover 365 days, the column becomes 365 pairs, a few kilobytes instead of 4 GB of 4-byte dates.

### Dictionary encoding

**Dictionary encoding** stores each distinct value once in a dictionary and replaces every value with a small integer code. A `region` column with values such as `"Europe"` and `"North America"` might take 10 bytes per value as text. With 8 regions, each value becomes a code from 0 to 7.

### Bit-packing

**Bit-packing** stores integers using only as many bits as the largest value needs. Codes 0 to 7 need 3 bits each, not 32. Amounts in cents up to 100,000 need 17 bits. Packed together, a billion 3-bit codes take 375 MB instead of 4 GB as 32-bit integers.

Related encodings build on these: **frame of reference** stores each value as a small offset from a block's minimum, and **delta** encoding stores differences between neighbours, useful for timestamps and IDs.

```anim
{
  "type": "array",
  "title": "Encoding a region column",
  "frames": [
    { "values": ["Europe", "Europe", "Europe", "Asia", "Asia", "Americas", "Americas", "Americas"], "caption": "Eight raw text values, about 6 to 8 bytes each." },
    { "values": [0, 0, 0, 1, 1, 2, 2, 2], "highlight": [0, 3, 5], "caption": "Dictionary: Europe is 0, Asia is 1, Americas is 2." },
    { "values": ["0x3", "1x2", "2x3"], "done": [0, 1, 2], "caption": "Run-length: three (code, count) pairs replace eight values." },
    { "values": ["00", "00", "00", "01", "01", "10", "10", "10"], "highlight": [0, 1, 2, 3, 4, 5, 6, 7], "caption": "Or bit-pack the codes: 2 bits each, 16 bits for all eight." }
  ]
}
```

Notice that dictionary encoding comes first and makes the other two possible. Whether RLE or bit-packing wins depends on how long the runs are, which depends on sort order.

| Encoding | Works best on | Example saving (illustrative) | Can filter without decoding? |
|---|---|---|---|
| Run-length | Sorted or low-cardinality columns | 1 B dates to 365 pairs | Yes: test each run once |
| Dictionary | Repeated strings | 10-byte strings to small codes | Yes: translate the constant to a code |
| Bit-packing | Small integers, dictionary codes | 32 bits to 3 bits per value | Yes, with packed comparisons |
| Delta / frame of reference | Timestamps, IDs, prices | 8-byte values to 1 to 2 bytes | Often, for range checks |

### Operating on compressed data

C-Store emphasised a further step: run operators directly on compressed data. A filter `region = 'Asia'` becomes "code = 1", an integer comparison, tested once per RLE run instead of once per row. A `SUM(amount)` over an RLE column multiplies each value by its count. Less data moved means fewer cache misses as well as fewer disk reads.

General-purpose compressors such as LZ4 or Zstandard are often applied on top of these encodings to squeeze the bytes further, at some CPU cost when reading.

## Vectorised execution

Reading less data only helps if the CPU can keep up. At 2 GB/s of compressed input that expands to several times more values, the bottleneck often moves from disk to CPU.

### Tuple at a time

Classic row engines use the **iterator** (or Volcano) model: each operator has a `next()` method that returns one row. A plan of scan, filter and aggregate calls `next()` through a chain of operators for every single row. For a billion rows that is billions of function calls, type checks and branches, and the actual work, an addition, is a tiny part of it.

### A vector at a time

**Vectorised execution**, developed in MonetDB/X100 (Boncz, Zukowski and Nes, CIDR 2005), changes `next()` to return a batch of values from one column, typically around a thousand, sized to fit in the CPU cache. Each operator then runs a tight loop over plain arrays:

```python
# Pseudocode in Python form: shows the shape of vectorised operators, not their speed.
def filter_ge(dates: list[int], threshold: int) -> list[int]:
    """Return positions in this vector where date >= threshold."""
    return [i for i, d in enumerate(dates) if d >= threshold]

def sum_by_code(codes: list[int], amounts: list[int], positions: list[int], totals: list[int]) -> None:
    """Add amounts at the selected positions into per-code totals."""
    for i in positions:
        totals[codes[i]] += amounts[i]

totals = [0] * 3
dates, codes, amounts = [20261001, 20250105, 20261002], [0, 1, 2], [40, 15, 70]
sum_by_code(codes, amounts, filter_ge(dates, 20261001), totals)
print(totals)  # [40, 0, 70]
```

In a compiled engine, loops like these have no per-row function calls, run with predictable branches, and can use SIMD instructions that process several values per instruction. The per-call overhead is paid once per thousand values instead of once per value.

```mermaid
flowchart TD
    subgraph T["Tuple at a time"]
        T1["Aggregate.next()"] --> T2["Filter.next()"]
        T2 --> T3["Scan.next(): 1 row"]
    end
    subgraph V["Vector at a time"]
        V1["Aggregate: loop over 1,000"] --> V2["Filter: loop over 1,000"]
        V2 --> V3["Scan: 1,000 values of one column"]
    end
```

Notice that the operator chain is the same. Only the unit passed between operators changes, from one row to a vector of one column's values. Some engines go a different route and compile the whole query into machine code; both approaches aim to remove per-row interpretation overhead.

## OLTP versus OLAP

### Why column stores struggle with writes

Inserting one order into a column store touches 20 column files, each compressed, sorted and packed. Updating one field means finding its position and rewriting a compressed block. That is the opposite of what an order system needs: thousands of small inserts and updates per second, each touching all columns of one row.

Column stores handle writes with a two-part design. C-Store had a small **writeable store** (WS) for recent inserts and a large **read-optimised store** (RS), with a background "tuple mover" that merged batches from WS into RS. Modern systems do something similar with in-memory delta stores, or write data in large batches, such as one file per load. Queries read both parts and combine the results. This is close in spirit to the LSM tree from lesson 23.

### Two workloads, two engines

| Property | OLTP (transactions) | OLAP (analytics) |
|---|---|---|
| Typical query | Read or change one order | Aggregate millions of orders |
| Rows per query | 1 to 100 | Millions to billions |
| Columns per query | Most of the row | A few of many |
| Writes | Constant small writes | Batch loads or streams |
| Best layout | Row store with B-tree indexes | Column store with compression |
| Latency goal | Milliseconds per query | Seconds per query, high throughput |

Running heavy analytics on the OLTP primary is risky: big scans flood the buffer pool (lesson 21), use I/O and CPU, and can hold back cleanup of old row versions (lesson 25). The usual pattern is to copy data from the OLTP database into an analytical store, either in batches or continuously with change data capture, and run reports there.

Some systems offer both in one product, often called HTAP, by keeping a row store for writes and a columnar copy for analytics. That reduces copying but still runs two layouts underneath.

## Worked example

Estimate the morning report on both engines. Assumptions (illustrative):

- 1 billion rows, 20 columns, 8 bytes per column on average, so 160 bytes of data per row.
- Row store: PostgreSQL-style heap, 24-byte tuple header and 4-byte slot per row, 8 KB pages.
- Column store: 3 needed columns. `sale_date` sorted, 365 distinct days. `region` has 8 values. `amount` fits in 17 bits.
- The query keeps the last 3 months: about 25% of rows. Disk reads at 2 GB/s, nothing cached.

**Step 1: row store size.** 24 + 160 + 4 = 188 bytes per row. 8,168 / 188 ≈ 43 rows per page. 1,000,000,000 / 43 ≈ 23.3 million pages × 8 KB ≈ 190 GB. A full scan: 190 / 2 ≈ 95 s. An index on `sale_date` would not help much: 25% of rows is far past the break-even from lesson 21.

**Step 2: column store, uncompressed.** 3 columns × 8 bytes × 1 billion = 24 GB. Time: 12 s.

**Step 3: compress.**

- `sale_date`, sorted: RLE gives 365 pairs, effectively 0 GB.
- `region`: dictionary codes, bit-packed at 3 bits: 1 billion × 3 bits = 375 MB.
- `amount`: bit-packed at 17 bits: 1 billion × 17 bits ≈ 2.1 GB.
- Total ≈ 2.5 GB. Time: about 1.25 s.

**Step 4: skip with zone maps.** Because the table is sorted by date, only the newest 25% of row groups can match. The engine reads about 0.6 GB of `region` and `amount`. Time: about 0.3 s.

```anim
{
  "type": "bars",
  "title": "Bytes read for the morning report",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Row scan", "value": 190 }], "caption": "The row store reads all 20 columns of every row: about 190 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }], "caption": "Reading only the 3 needed columns cuts it to 24 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }, { "label": "Compressed", "value": 2.5 }], "caption": "RLE, dictionary codes and bit-packing shrink those columns to about 2.5 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }, { "label": "Compressed", "value": 2.5 }, { "label": "Zone maps", "value": 0.6 }], "highlight": ["Zone maps"], "caption": "Skipping old row groups leaves about 0.6 GB: over 300 times less than the row scan." }
  ]
}
```

Notice that each step multiplies the saving. Column pruning gives about 8×, compression about 10×, and skipping about 4×. Together they turn a 95-second scan into a fraction of a second, before any parallelism.

**Step 5: CPU.** At 0.3 s of I/O, the engine must process 250 million rows in about that time, almost a billion rows per second. That is only realistic with vectorised operators running on compressed data, often across several cores.

**Step 6: the write side.** The same table receives 2,000 new orders per second from the shop. Writing each one into 20 compressed column files would be slow, so new orders go to the OLTP row store and are copied into the column store in batches every few minutes. The report is a few minutes behind, which is acceptable for a morning report.

## Trade-offs and failure modes

| Option | Gains | Costs | Choose when |
|---|---|---|---|
| Row store | Fast single-row reads and writes | Scans read every column | OLTP: orders, users, payments |
| Column store | Reads only needed columns, compresses well | Slow single-row writes and updates | Analytics over many rows and few columns |
| Sort by a filter column | Tight zone maps, long RLE runs | One sort order per copy; re-sorting on load | Most queries filter on time or one key |
| Heavy compression | Less I/O and memory | CPU to decode | I/O-bound scans |
| Separate warehouse | Isolates analytics from OLTP | Copy pipeline, data lag | Reports are heavy or frequent |
| HTAP engine | Fresher analytics, one system | Two layouts to run and tune | Freshness in seconds really matters |

Failure modes to plan for:

- **Small writes into a column store.** Row-by-row inserts create many tiny files or segments, compression suffers and queries slow down. Batch loads instead.
- **`SELECT *` on a wide table.** Reconstructing every column for millions of rows throws away the column advantage.
- **Unsorted data.** Zone maps overlap everywhere and RLE runs are short, so nothing is skipped and compression is weak.
- **Analytics on the primary.** Scans compete with customer traffic and flood caches. Move them to a replica or warehouse.

## Common mistakes

- **Using a column store as the system of record for an order app:** each order is a small write touching every column. Keep OLTP in a row store and copy to the warehouse.
- **Selecting every column out of habit:** column stores charge by columns read. List only the columns you need.
- **Ignoring sort order:** an unsorted fact table gets weak compression and no skipping. Sort or cluster by the most common filter, usually time.
- **Loading one row at a time:** it creates many small segments and slows queries. Load in batches of thousands to millions of rows.
- **Expecting a row index to fix analytics:** an index helps when few rows match. Aggregates over a quarter of a table need a scan, so make the scan cheap.

## In an interview

This comes up as "design an analytics dashboard", "why is our reporting query slow?" or "OLTP versus OLAP".

A strong answer covers: column layout reads only needed columns; per-column compression with RLE, dictionary and bit-packing, helped by sort order; zone maps skip blocks; late materialisation and vectorised execution keep the CPU busy on compressed data; and column stores are poor at small writes, so OLTP data is copied to an analytical store in batches or via change data capture.

Likely follow-ups:

- **"Why does compression work better in a column store?"** Each block holds one column's values, of one type and often few distinct values, and sorting creates long runs. Mixed rows have none of that regularity.
- **"How do column stores handle inserts?"** Into a write-optimised delta or in batches, merged into the compressed columnar part in the background, like C-Store's writeable and read-optimised stores.
- **"When would you not use a column store?"** For point lookups and frequent small updates of whole rows, which is most transactional work.

## Practice

1. A column of 500 million country codes has 200 distinct values. How many bits per value does bit-packed dictionary encoding need, and how big is the column?

> [!TIP]
> **Answer:** 200 values need 8 bits, since 2⁷ = 128 is too few and 2⁸ = 256 is enough. 500,000,000 × 1 byte = 500 MB, plus a tiny dictionary. As 2-letter text with a length byte it would be about 1.5 GB.

2. A row store table has 40 columns of 8 bytes plus 28 bytes of per-row overhead. A query reads 2 columns. Ignoring compression, roughly how many times fewer bytes does a column store read?

> [!TIP]
> **Answer:** Row store: 40 × 8 + 28 = 348 bytes per row. Column store: 2 × 8 = 16 bytes per row. 348 / 16 ≈ 22 times fewer bytes.

3. Why does late materialisation help a query that filters on one column and returns two others?

> [!TIP]
> **Answer:** The engine scans only the filter column first and gets the matching positions. It then fetches the two output columns only at those positions, and never builds full rows for rows that fail the filter.

## Recap

- A column store keeps each column in its own blocks, so a query reads only the columns it names.
- Row groups with min-max zone maps let filters skip whole chunks, especially on sorted data.
- Run-length, dictionary and bit-packing encodings shrink columns by large factors, and operators can often run on compressed data.
- Vectorised execution passes batches of about a thousand values between operators, removing per-row overhead.
- Late materialisation builds rows only at the end, and only for rows that survive filters.
- Column stores are poor at small writes, so OLTP lives in a row store and data is copied to an analytical store.

## Further reading

- [C-Store: A Column-oriented DBMS (VLDB 2005)](https://www.vldb.org/archives/website/2005/program/paper/thu/p553-stonebraker.pdf): projections, compression and the writeable and read-optimised stores.
- [The Design and Implementation of Modern Column-Oriented Database Systems](https://doi.org/10.1561/1900000024): a survey of column layout, compression, late materialisation and vectorised execution.
- [MonetDB/X100: Hyper-Pipelining Query Execution (CIDR 2005)](https://www.cidrdb.org/cidr2005/papers/P19.pdf): the paper that introduced vector-at-a-time execution.
- [Apache Parquet documentation](https://parquet.apache.org/docs/): a widely used columnar file format with row groups, encodings and statistics.
