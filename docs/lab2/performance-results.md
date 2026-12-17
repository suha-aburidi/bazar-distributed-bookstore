# Bazar.com Lab 2 Performance Results

## 1. Experimental Setup

Six isolated Docker Compose deployments on one Docker Desktop host formed three independent pairs. Each deployment ran one Frontend, two Catalog replicas and two Order replicas with fresh, equivalent databases. Cache order was off/on, on/off and off/on.

A sequential client queried and purchased the same book. Each run included 10 warm-up iterations and 100 measured iterations per operation, yielding 300 samples per operation per configuration. Client timings covered the HTTP request through receipt of the response body. Setup, stock preparation, warm-up and direct notification probes were excluded. All measured requests succeeded.

## 2. Average Response Times

| Operation | Cache Disabled (ms) | Cache Enabled (ms) | Improvement (%) |
|---|---:|---:|---:|
| Query | 14.613 | 10.151 | 30.53 |
| Purchase | 60.306 | 59.573 | 1.22 |

Improvement is 100 × (disabled mean − enabled mean) / disabled mean. Negative values indicate slower responses with caching.

![Mean query latency by cache setting](graphs/query_response_time.png)

*Figure 1. Repeated queries were faster with caching in all three pairs (300 queries per setting).*

![Mean purchase latency by cache setting](graphs/purchase_response_time.png)

*Figure 2. Purchase means differed by less than 1 ms overall (300 purchases per setting).*

## 3. Results Across Individual Runs

Each mean covers 100 requests. Off and on refer to the Frontend cache.

| Pair | Query off (ms) | Query on (ms) | Improvement (%) | Purchase off (ms) | Purchase on (ms) | Improvement (%) |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 12.730 | 8.727 | 31.44 | 58.057 | 58.805 | -1.29 |
| 2 | 15.890 | 10.844 | 31.76 | 61.967 | 57.126 | 7.81 |
| 3 | 15.218 | 10.883 | 28.49 | 60.894 | 62.787 | -3.11 |

## 4. Cache Hit and Miss Latency

With caching enabled, repeated queries returned `HIT` and the first read after each purchase returned `MISS`. P95 uses the nearest-rank method.

| Read | Mean (ms) | Median (ms) | P95 (ms) | Samples |
|---|---:|---:|---:|---:|
| Cache hit | 10.151 | 6.718 | 27.340 | 300 |
| First miss after purchase | 14.158 | 10.740 | 32.294 | 300 |

![Client latency for hits and first post-purchase misses](graphs/cache_hit_miss.png)

*Figure 3. The first read after a purchase took longer on average than a hit (300 reads per category).*

## 5. Cache Consistency Overhead

Catalog logged the HTTP round-trip time (RTT) of each notification to the Frontend. The combined mean uses the sum of both RTTs for each matching operation ID before rounding. The first miss was timed separately at the client.

| Measurement | Mean (ms) | Samples |
|---|---:|---:|
| Invalidation RTT | 2.872 | 300 |
| Release RTT | 2.783 | 300 |
| Combined notification overhead | 5.655 | 300 |
| First post-purchase cache miss | 14.158 | 300 |

![Catalog notification components and their combined duration](graphs/cache_consistency_overhead.png)

*Figure 4. The total includes both notification round trips for each of 300 purchases with caching enabled. It excludes database replication and the subsequent read.*

## 6. Performance Analysis

Cache hits avoided a Catalog request and database lookup. Mean query latency fell by 30.53% overall, with reductions of 28.49% to 31.76% across pairs. After a purchase, invalidation forced the next read to fetch the updated record from Catalog and repopulate the cache.

Every purchase reached Order and required stock and order replication. Notifications remained active in both configurations, averaging 5.339 ms per purchase with caching disabled and 5.655 ms with caching enabled. Purchase latency rose in two pairs and fell in one. The pooled 1.22% reduction therefore provides little evidence of a consistent purchase benefit.

These descriptive results cover sequential requests for one book on a single local host. Shared resources, network conditions and different access patterns may change the observed benefit. No statistical significance test was performed.
