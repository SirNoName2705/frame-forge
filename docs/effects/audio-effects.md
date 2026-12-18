# Audio Effects

In **Audio Effects**, choose one processing rate and configure Cleanup and Studio Voice. The live microphone, sample preview and audio demo use the same settings. The last configuration is saved. Sending through Frame Forge Mic still requires explicit permission.

- **48 kHz** is the default model rate. **16 kHz** uses filtered rate conversion around the Cleanup model and turns Studio Voice off. Switching back to 48 kHz leaves Studio Voice off.
- Use the two Cleanup checkboxes to select Noise Removal, Room Echo Removal or Combined. Noise Removal offers Denoiser v1 and experimental BNR 2.0. Room Echo Removal reduces room reverberation. Combined uses one strength control and remembers the Denoiser choice for Noise Removal alone.
- At 48 kHz, Studio Voice Low Latency can run on its own or after Cleanup. Natural is available with the main model. Other microphone profiles need the additional profile model. Missing packages can be installed from **Models & Setup**.
- In the sample preview and audio demo, **Original audio** bypasses the effects and their model-rate conversion. The reference file and saved settings are preserved. Listening to a sample revokes permission to send from the live microphone.

## Technical verification

The shared PCM transport uses 48 kHz mono. Each active model has its own SDK session. In two-stage mode, a 10 ms block goes through Cleanup and then Studio Voice before the next block is consumed. There is no queue between the sessions. Model or profile changes run in a new session. The live path discards pending application audio on changes and checks its revision again before submitting a processed block. Frames already delivered to PipeWire or the client can still play out.

| Setting | Model rate | Live path | Local sample |
|---|---|---|---|
| Bypass | 16 and 48 kHz selection | Original microphone signal | Original PCM before model-rate conversion |
| Denoiser v1 and BNR 2.0 | 16 and 48 kHz | AFX and strength changes | Shared model and effective strength |
| Dereverb | 16 and 48 kHz | AFX | Shared model |
| Combined | 16 and 48 kHz | AFX and strength changes | Shared model and effective strength |
| Studio Voice Low Latency | 48 kHz | Natural and profile changes | Natural and six optional profiles verified on MKV |
| Cleanup followed by Studio Voice | 48 kHz | Two sessions in order | Same sessions and order as live |
| Studio Voice at 16 kHz | Unavailable | Card hidden and effect disabled | Same rate limit |

On the test RTX 4090 with AFX SDK 3.0.0.12, all four Cleanup modes were verified with Natural
and the six optional Studio Voice profiles. Each combined result differed
from both corresponding standalone results. In the native stream test, the
two stages took an average of 1.02–1.32 ms per 10 ms block across the matrix.
The test processed 3,000 blocks per Cleanup mode with Natural and 300 blocks per
optional profile and mode. Each completed block was returned before the next
input block was consumed. The native MKV test also verified the output length
and confirmed that the reference file was preserved byte for byte.

## Live latency on the test system

An isolated PipeWire-Pulse session delivered synthetic speech to two local
clients. One read from the test source directly and one read from Frame Forge
Mic. The values are the median and 95th percentile of the measured delay
relative to the direct client, in milliseconds. The comparison used
1.8-second speech-envelope windows with a 10 ms lag search step.

| Cleanup | 16 kHz selection, p50 / p95 | 48 kHz selection, p50 / p95 |
|---|---:|---:|
| Bypass | 25.3 / 25.3 | 35.3 / 35.3 |
| Denoiser v1 | 54.8 / 54.8 | 60.0 / 60.0 |
| BNR 2.0 | 80.0 / 88.0 | 65.2 / 73.2 |
| Dereverb | 65.3 / 65.3 | 64.7 / 64.7 |
| Combined | 65.5 / 65.5 | 55.4 / 65.4 |

The following 48 kHz measurements were taken in one run with both standalone
and chained settings. Standalone Studio Voice measured **90.6 / 100.6 ms** for
Natural and **134.7 / 142.7 ms** for Warm.

| Cleanup | Cleanup alone p50 / p95 | Chain with Natural p50 / p95 | Chain with Warm p50 / p95 | Added median vs. voice alone (Natural / Warm) | Added median vs. Cleanup alone (Natural / Warm) |
|---|---:|---:|---:|---:|---:|
| BNR 2.0 | 70.0 / 70.0 | 134.7 / 134.7 | 184.8 / 184.8 | 44.1 / 50.1 | 64.7 / 114.8 |
| Denoiser v1 | 55.3 / 65.3 | 125.4 / 125.4 | 170.2 / 180.2 | 34.8 / 35.5 | 70.1 / 114.9 |
| Dereverb | 64.6 / 64.6 | 125.6 / 125.6 | 165.5 / 173.5 | 35.0 / 30.8 | 61.0 / 100.9 |
| Combined | 55.2 / 55.2 | 125.4 / 125.4 | 175.5 / 175.5 | 34.8 / 40.8 | 70.2 / 120.3 |

The live measurement used 27 seconds for each chain with Natural and
9 seconds with Warm. The median of the final three delay windows increased
by at most 20 ms over the median of the initial three windows. With the
bounded live buffers and the native throughput test, this provides a check
against growing backlog on the test machine. These figures are local audio
measurements. Hardware capture, video timing, concurrent video GPU load and
call clients were outside the measurement. Check lip sync, loop transitions,
output routing and sound with a personal listening test.
