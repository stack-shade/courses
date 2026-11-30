---
title: "Column stores and analytics"
subtitle: "Module 5: Storage engines and internals"
---

<!-- layout: title -->
# Column stores and analytics
Read only what the query asks for.

???
This lesson flips the storage layout from rows to columns. We look at why that makes analytical scans hundreds of times cheaper, and why it makes small writes harder.

---

<!-- layout: numbers -->
# One report, two layouts (illustrative)
- **1 billion** rows, **20** columns, query needs **3**
- **190 GB** read by a row store scan: about **95 s**
- **0.6 GB** read by a compressed column store with skipping
- **2 GB/s** disk, nothing cached

???
The analyst's query sums amounts by region for one quarter. A row store must read every column of every row. A column store reads three columns, compressed, and skips old blocks, so the same disk finishes in a fraction of a second.

---

<!-- layout: diagram -->
# Rows versus columns
```mermaid
flowchart LR
    subgraph Row["Row store page"]
        R1["1, EU, 10-01, 40"]
        R2["2, US, 10-01, 15"]
    end
    subgraph Col["Column files"]
        C2["region: EU, US"]
        C4["amount: 40, 15"]
    end
```
Row i is position i in every column.

???
A row store keeps each row together, which is ideal for fetching one order. A column store keeps each column together, which is ideal for reading one field from millions of rows. Positions line up across columns, so no row ID is stored per value.

---

<!-- layout: bullets -->
# How the layout is organised
- **Row groups** of about a million rows
- One **column chunk** per column per group
- **Zone maps**: min and max per chunk
- Sorted data makes zone maps **skip** most chunks

???
Tables are split into row groups, and each column of a group is stored as its own chunk. Each chunk records its minimum and maximum, so a date filter can skip chunks without reading them. Parquet files use this same structure.

---

<!-- layout: section -->
# Compression
Similar values side by side compress well.

???
A block that holds one column of one type, often with few distinct values, compresses far better than a block of mixed rows. Compression is the second big multiplier after reading fewer columns.

---

<!-- layout: anim -->
# Encoding a region column

```anim
{
  "type": "array",
  "title": "Dictionary, run-length, bit-packing",
  "frames": [
    { "values": ["Europe", "Europe", "Europe", "Asia", "Asia", "Americas", "Americas", "Americas"], "caption": "Eight raw text values." },
    { "values": [0, 0, 0, 1, 1, 2, 2, 2], "highlight": [0, 3, 5], "caption": "Dictionary codes: 0, 1 and 2." },
    { "values": ["0x3", "1x2", "2x3"], "done": [0, 1, 2], "caption": "Run-length: three pairs." },
    { "values": ["00", "00", "00", "01", "01", "10", "10", "10"], "caption": "Or bit-packed: 2 bits per value." }
  ]
}
```

???
Dictionary encoding replaces each string with a small code. If equal codes sit together, run-length encoding stores each run as a value and a count. Otherwise bit-packing stores each code in just enough bits, here two.

---

<!-- layout: compare -->
# Which encoding when
## Run-length and delta
- **Sorted** or low-cardinality columns
- 1 B sorted dates become **365 runs**
- Delta for timestamps and IDs
## Dictionary and bit-packing
- **Repeated strings** become codes
- 8 regions need **3 bits** each
- 1 B codes: **375 MB**, not 4 GB

???
Run-length encoding wins when values repeat in long runs, which sorting creates. Dictionary encoding turns strings into integers, and bit-packing stores those integers in as few bits as their range needs.

---

<!-- layout: statement -->
# Filter without decompressing
`region = 'Asia'` becomes `code = 1`, tested once per run.

???
C-Store showed that operators can work directly on compressed data. A string comparison turns into an integer comparison, and with run-length encoding it runs once per run instead of once per row. Less data moved means fewer cache misses too.

---

<!-- layout: section -->
# Execution
Keeping the CPU up with the disk.

???
Once the disk reads very little, the CPU becomes the bottleneck. The execution engine has to change too.

---

<!-- layout: compare -->
# Tuple at a time versus vector at a time
## Iterator model
- `next()` returns **one row**
- Billions of calls and branches
- The real work is a tiny fraction
## Vectorised
- `next()` returns **about 1,000 values**
- Tight loops over arrays, SIMD
- Overhead paid once per vector

???
The classic iterator model pays function call and interpretation overhead for every row. MonetDB X100 passed vectors of about a thousand values of one column between operators, so loops are tight, cache friendly and can use SIMD instructions.

---

<!-- layout: diagram -->
# Late materialisation
```mermaid
flowchart LR
    D["Scan date"] --> P["Positions"]
    P --> R["Fetch region"]
    P --> A["Fetch amount"]
    R --> G["Group and sum"]
    A --> G
```
Full rows are never built for rows that fail the filter.

???
The engine scans the filter column first and produces matching positions. It then fetches the other columns only at those positions and aggregates. Only the final result is assembled into rows.

---

<!-- layout: anim -->
# Bytes read, step by step

```anim
{
  "type": "bars",
  "title": "Bytes read for the morning report",
  "unit": "GB",
  "frames": [
    { "bars": [{ "label": "Row scan", "value": 190 }], "caption": "Row store: about 190 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }], "caption": "Only 3 columns: 24 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }, { "label": "Compressed", "value": 2.5 }], "caption": "Compressed: about 2.5 GB." },
    { "bars": [{ "label": "Row scan", "value": 190 }, { "label": "3 columns", "value": 24 }, { "label": "Compressed", "value": 2.5 }, { "label": "Zone maps", "value": 0.6 }], "highlight": ["Zone maps"], "caption": "Skipping old groups: about 0.6 GB." }
  ]
}
```

???
Reading three of twenty columns saves about eight times. Compression saves about ten times more. Skipping row groups outside the date range saves about four times again. Together it is over three hundred times less data than the row scan.

---

<!-- layout: compare -->
# OLTP versus OLAP
## OLTP
- One order at a time
- Constant **small writes**
- Row store plus B-tree indexes
## OLAP
- Millions of rows per query
- **Batch** loads or streams
- Column store plus compression

???
Transaction systems touch whole rows, one at a time, all day. Analytical systems touch a few columns of huge numbers of rows. Inserting one row into twenty compressed column files is slow, so the two workloads usually live in different engines.

---

<!-- layout: bullets -->
# How column stores take writes
- C-Store: small **writeable store** plus **read-optimised store**
- A background mover merges batches
- Modern engines: **delta stores** or batch files
- Usual pipeline: OLTP, then **CDC or batches**, then warehouse

???
Column stores absorb writes in a write-friendly area and merge them into compressed columns in the background, much like an LSM tree. In practice, data is copied from the OLTP database into the analytical store, accepting a few minutes of lag.

---

<!-- layout: quiz -->
# A column of 1 B values has 8 distinct values. Bit-packed codes take about?
- 4 GB
- 375 MB (correct)
- 1 GB
- 125 MB

???
Eight values need three bits. A billion times three bits is three hundred and seventy-five megabytes. Four gigabytes would be thirty-two-bit integers.

---

<!-- layout: recap -->
# Recap
- Column layout reads **only the columns named**
- **Zone maps** skip chunks, best on sorted data
- **RLE, dictionary, bit-packing** shrink columns many times
- **Vectorised** operators and late materialisation keep CPUs fed
- Column stores are poor at small writes: **separate OLTP and OLAP**

???
Column stores win analytics by reading less and processing it efficiently. Next lesson we go back to a row store and tour a real relational engine from processes to catalogs.
