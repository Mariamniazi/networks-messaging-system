# Benchmark results (same-laptop, 2026-12-07 12:08 PM)
Server: http://127.0.0.1:8099, 50 messages per test, times in ms

## 1. Latency (100-byte messages, JSON, 2 clients)
| label | protocol | size_bytes | clients | n | avg | median | p95 |
|---|---|---|---|---|---|---|---|
| same-laptop | json | 100 | 2 | 50 | 1.28 | 1.25 | 2.16 |

## 2. JSON vs TLMP
| protocol | body | wire_bytes_per_msg | n | avg | median | p95 |
|---|---|---|---|---|---|---|
| json | 20 chars plain | 92.0 | 50 | 1.09 | 1.09 | 1.22 |
| tlmp | 20 chars plain | 87.6 | 50 | 1.02 | 0.99 | 1.2 |
| json | 1000 chars plain | 1094.0 | 50 | 1.13 | 1.1 | 1.54 |
| tlmp | 1000 chars plain | 1091.0 | 50 | 0.97 | 0.92 | 1.22 |
| json | 10000 chars plain | 10095.0 | 50 | 0.96 | 1.0 | 1.19 |
| tlmp | 10000 chars plain | 10093.0 | 50 | 1.07 | 0.98 | 1.16 |
| json | 1000 chars special | 1552.9 | 50 | 0.94 | 0.93 | 1.1 |
| tlmp | 1000 chars special | 1369.0 | 50 | 0.91 | 0.84 | 1.13 |

## 3. Scalability (each client sends to the next one)
| clients | messages | throughput_msg_s | n | avg | median | p95 |
|---|---|---|---|---|---|---|
| 2 | 20 | 91.4 | 20 | 0.91 | 0.96 | 1.5 |
| 5 | 50 | 217.5 | 50 | 1.78 | 1.67 | 2.92 |
| 10 | 100 | 433.7 | 100 | 1.77 | 1.33 | 4.49 |
| 20 | 200 | 830.2 | 200 | 2.57 | 1.43 | 12.72 |

## 4. Group chat fan-out vs one-to-one (time until last member has it)
| mode | receivers | n | avg | median | p95 |
|---|---|---|---|---|---|
| one-to-one | 1 | 50 | 1.02 | 0.88 | 1.38 |
| group | 2 | 50 | 0.91 | 0.86 | 1.19 |
| group | 4 | 50 | 1.34 | 0.92 | 2.14 |
| group | 9 | 50 | 1.33 | 1.17 | 1.91 |

