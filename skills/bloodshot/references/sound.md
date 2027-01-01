# Put the sound on the cause

Watch once in silence. Mark the source of each sound, the first visible cause, the intended audible onset and the moment quiet should return. Listen again with just the defining transient. Does it still land on the action?

## Spot a contact

At 60 fps and 48 kHz, f90 starts at sample **72,000 per channel**. A recording with 37 ms of lead needs to start at `72,000 − 1,776 = 70,224`. For other rates convert each absolute cue to a sample. Rounding the duration of one frame and adding it repeatedly drifts.

[The relay](../examples/copper_relay.blood) shares `bloodshot.BeatGrid.new(120.0)` between picture and sound. `beat_ns(3)` locates the pose, `beat_s(3)` schedules the tick. The audio package has its own `audio.BeatGrid`: there `beat_ns()` returns the **period**.

| Cue | Build it in Blood | Listen for |
|---|---|---|
| A control locks | `audio.sfx.Track.new(duration_ns, 48000u32)`, `add_anticipation_riser` then `add_harmonic_tick` | The first argument to each method is the hit time in **seconds**. Leave space around it. |
| A heavy object hits | `add_cinema_impact` or [cinema_impact](../../../src/audio/sampler.blood) with a `SampleKit` | Separate the fast edge, slower body and resonance. Mute the edge. Can you still identify the material? |
| Recorded one-shot | `audio.sfx.Track.sample_hit(clip, hit_ns, gain_db, pan, pitch)` as a method on the track | It compensates for the detected onset and playback pitch. Verify the result by ear. |
| An irregular roll | Derive gain and pitch from speed and contact. Use actual impacts for ticks. | A roll thins out in flight. Pan follows screen position. |
| Bowed, sung or struck phrase | [Ensemble](../../../src/audio/ensemble.blood): `bow`, `sing`, `brass`, `drum`, `bronze` | Give resonance time to leave before the cut. |
| Picture follows music | [detect_beats](../../../src/audio/audio_analysis_beats.blood), [envelope or Timeline.convert_audio_to_keyframes](../../../src/audio/audio_analysis_levels.blood), [AudioSpectrum](../../../src/audio/audio_analysis.blood) | Build once and read by time. Use a brief attack and a slower release to avoid chatter. |

## Write a bar

The pinned `pkg/audio/score/` package has sequencers, racks and offline bounces. This four-beat phrase leaves the last beat open for the relay hit. Build it once in the constructor.

```blood
priv fn phrase() -> audio.Buffer {
    let score = audio.Score.new(audio.Groove.straight(120.0), audio.Key.d_minor(), bloodshot.ms(2000))
    score.drums(audio.Rack.braun_kit(), .Kick, 1u32, 1u32, "x.......x.......", "8.......6.......")
    score.pluck(audio.Rack.glass_fm_pluck(), 1u32, 1u32, "1...3...5.......", "7...6...5.......", 4)
    score.bounce_raw(audio.KitBank.empty())
}
```

Bars start at **1** and include both endpoints. This grid has 16 steps per bar. Dots rest, pluck digits are scale degrees and the second string sets velocities. `Groove.mpc` adds swing; `with_humanize_ms` and `with_seed` control timing variation. Kicks stay on the straight grid. `Score.cue_ns` places an exact hit. Use `bounce_stems` to isolate parts.

## Master once

**Silence is the default.** Keep the room off unless the director explicitly wants it. `MixGraph.new` sets `room_tone_dbfs` to `.None` (`Option<f32>`; `.None`, any value `<= -90.0`, or non-finite stays strictly off, keeping an empty bounce bit-silent). Never fill gaps with hiss or a continuous bed. Check for baked-in noise in recordings and long tails. If exact zeros matter, check samples after quantization.

For voice, use the [three-bus mixer](../../../src/audio/mix.blood). Feed **unmastered** music from `phrase()`. `at_ns` is the destination; the next two times select the source interval `[in,out)`. `add_voice` aims for −18 dBFS active RMS on that region, limits the correction to ±18 dB, then applies the requested gain. `add_music` preserves dynamics and fades the edges. The voice can duck music and foley independently.

```blood
priv fn soundtrack(voice: audio.Buffer) -> bloodshot.MixBounce {
    let mix = bloodshot.MixGraph.new(bloodshot.ms(2500), 48000u32)
    mix.add_voice(voice, bloodshot.ms(80), 0, bloodshot.ms(1200), 0.0)
    mix.add_music(phrase(), 0, 0, bloodshot.ms(2000), -9.0)
    mix.foley.add_harmonic_tick(1.5, 660.0, 0.36, -10.0)
    mix.bounce_report()
}
```

Read `report` and write `buffer` with `bloodshot.write_wav_i16(path, buf)` (16-bit stereo) or `bloodshot.write_wav_i24(path, buf)` (24-bit stereo) in [audio_files](../../../src/host/io/audio_files.blood) (`path: str, buf: audio.Buffer`). To keep declared silent windows (such as head/tail black-frame loop seams after `Track.master_loop` or `Score.bounce_loop`) bit-exact `0x0000` after TPDF dither while leaving every other byte unchanged, pass `bloodshot.WavEncodeOptions { silent_windows: [...] }` (default-off `[]`, `Span` in ns) to `bloodshot.write_wav_i16_with` or `bloodshot.encode_wav_i16_with`; only pre-dither exact-zero stereo frames inside a declared window are cleared. Attach the WAV with `AudioClip.single`. The default program target is −16.5 LUFS with a −1.6 dBTP ceiling. If a consonant disappears, check lookahead and transient timing before raising the voice.

- **Only music:** use `Score.bounce` for a finished master. For a **seamless looping score**, pass `audio.LoopSpec.bars` to `Score.bounce_loop` so reverb and release tails fold cleanly into the head. Master once to a single BS.1770-4 target with zero room-tone or hiss bed, and never run single-pass dynamic `loudnorm`. Concatenate the bounced loop with itself (`loop + loop`) and verify the **doubled** WAV with `./scripts/bloodshot qa --audio target/loop2x.wav --loop` (add `--loop-audio` for cyclic step, slope, RMS and crossfade hints, and `--seam-wave-out` for a zoomed ±20 ms seam PNG).
- **Only effects:** follow Copper Relay's `master_clean(-21.5, -2.5)` for a similar mix. Never normalize sparse foley alone to −16 LUFS or use a single-pass dynamic `loudnorm` filter. It can raise faint tails into audible noise. Preserve intentional dynamics with fixed gain and a ceiling if needed.
- **Trim, fade and automate WAV cues:** on `Scene.audio`, `AudioClip` accepts optional `src_in_ns` (default `0`), `src_out_ns` (`Option<u64>`, `.None` through EOF), raised-cosine `fade_in_ns` / `fade_out_ns` (scaled proportionally when their sum exceeds the trimmed region), and `gain_keys: Vec<GainKey>` (`at_ns` relative to the trimmed cue start, additive `gain_db` interpolated linearly in dB, holding endpoints and stepping to the later key on ties). `verify`, `--audio-out`, excerpt renders, `AVAssetWriter`, and FFmpeg all share the same 48 kHz delivery mix; shaped clips require decodable WAV inputs.
- **Pre-encoded master:** pass `--audio-copy <PATH>` on `--render` (or `./scripts/bloodshot render`) to stream-copy an existing audio file without re-encoding or bouncing the film's audio (see [qa](qa.md#choose-the-output)). For seamless loops during CPU verification, run `./target/<film> --lint --loop --json` to check the cyclic audio seam instead of start/end edge chops.
- **Check the export:** `audio.analyze_qa` and `analyze_qa_loop` return `QaReport` with integrated and momentary loudness, true peak, range, crest, band levels, stereo correlation, DC and clicks. Leave headroom for AAC overshoot. [Measure the decoded WAV](qa.md#sound-checks) and listen at matched levels, in mono and on a small speaker.

## Read loudness without changing it

- **Film buffer:** [analyze_audio](../../../src/audio/meter.blood) takes the buffer and `AudioGateConfig`. It returns `AudioReport` with BS.1770-4 integrated LUFS, true peak, clips and `passed`. The meter calls `audio.measure_lufs`. For clicks, quiet-window noise jumps and cut edges, [analyze_audio_qa](../../../src/verify/audio/audio_qa.blood) takes the same arguments plus `AudioQaConfig`.
- **Sections, stems, pitch and sync:** [audio_sections](../../../src/verify/audio/audio_sections.blood) adds `analyze_sections`, `analyze_stems` (share and masking), `chroma_profile`, `check_chord_fit`, `check_audio_loop_seam` and `find_onset_offset_ms` (positive means `got_mono` arrives later). [partial_tracker](../../../src/audio/partial_tracker.blood) adds `estimate_f0_hz` and `track_partials` (`PartialSpec`; `decay_s` is 1/e τ). Run the section, stem, chroma and loop checks from the CLI via [`qa`](qa.md#sound-checks).
- **Extract a clip's audio unchanged:** run `./scripts/bloodshot audio talk.mp4 --from 60s --to 120s --rate 16000 --mono --out talk.wav` (or `bloodshot audio` in the standalone CLI; accepts `--duration`, `--stereo`, `--channels 1..8`, `-o`/`--out`, `--replace`, and `--json`). It writes 16-bit PCM WAV with no gain change or loudness normalization (`gain_db: 0`), unity mono→stereo duplication and `0.5 * (L + R)` stereo→mono on both paths, strips input metadata (`-map_metadata -1`), refuses to overwrite the input, symlinks, or existing files without `--replace`, and prints JSON with `samples`, `total_samples`, `range_s`, `clamped` (based on actual decoded frames and delayed `source.start_s`), and `source`. Uncompressed mono/stereo RIFF/WAVE inputs (`8000..192000` Hz) whose preflighted peak memory fits in 256 MiB (and output fits in 4 GiB RIFF) read and decode only the selected slice directly in Blood on one fd (rejecting malformed or duplicate `fmt `/`data` chunks); movies, compressed audio, RF64, >2-channel, and larger extractions stream through local `ffprobe`/`ffmpeg` with `-protocol_whitelist file` and `-rf64 auto`.
- **Edited project:** [project loudness](../../../src/project/media/loudness.blood) measures the pre-encode mix and proposes a gain. After [verifying the relay](first-film.md#lesson-1-hear-the-contact) and [building the project CLI](footage.md#use-the-blood-project-cli), try it with the relay WAV:

```sh
./target/copper_relay --audio-out target/copper_relay.wav
./target/project init target/copper_relay.wav --rate 60 --size 1920x1080 -o target/listen.json
./target/project loudness target/listen.json --target -16.5 --ceiling -1.6 --json
```

Compare `integrated_lufs` to `predicted_lufs` and read `limited_by`. The relay measures about −21.54 LUFS and −2.60 dBTP. The peak ceiling leaves only about 1 dB of gain. Leave this sparse master alone.
