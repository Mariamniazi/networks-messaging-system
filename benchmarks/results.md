# Benchmark results (Home Wi-Fi, 1 m from router, 2026-12-07 11:49 PM)
Server: http://192.168.1.4:8080, 50 messages per test, times in ms

## 1. Latency (100-byte messages, JSON, 2 clients)
| label | protocol | size_bytes | clients | n | avg | median | p95 |
|---|---|---|---|---|---|---|---|
| Home Wi-Fi, 1 m from router | json | 100 | 2 | 50 | 31.75 | 8.49 | 112.79 |

## 2. JSON vs TLMP
| protocol | body | wire_bytes_per_msg | n | avg | median | p95 |
|---|---|---|---|---|---|---|
| json | 20 chars plain | 92.0 | 50 | 8.52 | 7.46 | 10.12 |
| tlmp | 20 chars plain | 87.6 | 50 | 26.35 | 10.13 | 109.57 |
| json | 1000 chars plain | 1094.7 | 50 | 7.59 | 7.24 | 9.23 |
| tlmp | 1000 chars plain | 1091.6 | 50 | 8.29 | 7.91 | 11.46 |
| json | 10000 chars plain | 10095.0 | 50 | 14.46 | 12.08 | 25.47 |
| tlmp | 10000 chars plain | 10093.6 | 50 | 11.73 | 10.75 | 14.28 |
| json | 1000 chars special | 1552.9 | 50 | 8.76 | 7.71 | 14.43 |
| tlmp | 1000 chars special | 1369.0 | 50 | 8.53 | 7.71 | 10.75 |

## 3. Scalability (each client sends to the next one)
| clients | messages | throughput_msg_s | n | avg | median | p95 |
|---|---|---|---|---|---|---|
| 2 | 20 | 57.3 | 20 | 9.01 | 9.18 | 11.44 |
| 5 | 50 | 133.9 | 50 | 10.35 | 10.3 | 14.85 |
| 10 | 100 | 271.9 | 100 | 12.41 | 10.74 | 24.27 |
| 20 | 200 | 376.7 | 200 | 27.55 | 26.44 | 41.44 |

## 4. Group chat fan-out vs one-to-one (time until last member has it)
| mode | receivers | n | avg | median | p95 |
|---|---|---|---|---|---|
| one-to-one | 1 | 50 | 8.29 | 7.54 | 11.23 |
| group | 2 | 50 | 9.61 | 8.54 | 12.57 |
| group | 4 | 50 | 14.38 | 11.56 | 28.76 |
| group | 9 | 50 | 10.27 | 9.82 | 13.37 |

