# Local voice on Windows

Open [Museum Guide on this computer](http://127.0.0.1:8000/artifact/CMA-165154). Plain HTTP over the LAN IP cannot request a microphone or camera. For other devices use the bundle's HTTPS profile with a certificate trusted by that device. Keep browser security enabled.

If you opened an artwork through the LAN HTTP address on the museum PC, use the **Open this artwork on the museum PC to enable the microphone** link below the question box. The link keeps the current artwork open through localhost. Windows must also list a connected microphone under Settings → System → Sound → Input.

## Manual test in Brave

1. Open **Test voice** beside the question box. Check the permission line and local voice count.
2. Click **Record 3 seconds**, allow the microphone and say “Who owned it last?” Check that the meter moves and the transcript appears without sending a question.
3. Click **Play test sentence**. Listen for the entire sentence. If no voice is listed, install a Windows speech voice in Settings → Time & language → Speech and restart Brave.
4. In **Voice settings**, enable automatic sending and reading. Click the microphone, ask the same question and click again to stop. Confirm the guide names Cleveland and 2007, reads the answer without the page number, and that pause, resume, stop and replay work.
5. Open a different artifact during playback. Speech must stop and the new conversation must be empty. Check Windows input, output and site permissions if the test fails. Note the error code in the panel.

## Implementation

The UI uses MediaRecorder and same-origin POST /api/stt directly, including on Brave. No audio is routed to a browser recognition provider. A failing SpeechRecognition mock should see **zero calls**. The API accepts WebM/Opus, Ogg, MP4 and WAV, with a 2 MiB limit and a 15-second decoded limit. Recording stops at 13.5 seconds. Requests are capped at ten per minute per address. The test panel shares that quota. The browser releases tracks and cancels outstanding work on navigation. The model, codecs, headers and original failure paths are documented in [the diagnosis](isolation_diagnosis.md).

Only local synthesis voices are selected. A missing score permits reading, an explicit faithfulness below 72 suppresses automatic playback. Manual replay ignores scores. Playback uses short utterances with event-driven sequencing and waits briefly after interrupting speech. The message alone is read. No separate TTS server or model was added.

## Repeatable evidence

From the workspace root run `./tests/voice-fixtures.ps1`, then `node tests/voice-proof.cjs after`, `node tests/voice-proof.cjs after --brave` and `node tests/voice-wer.cjs after 8001` with Playwright on NODE_PATH and the preview stack running. These use generated SAPI audio, browser speech events and a mocked missing score. Computer speakers stay muted in the browser test. Physical input, sound quality, actual audibility and other devices require the manual test above.

## Measured on this PC

The [Edge](isolation/browser-edge-after.json) and [Brave](isolation/browser-brave-after.json) proofs used the served Docker preview, WebM/Opus and Microsoft David. Both produced start and end events for automatic and manual reading and selected the right QR. Both also passed with the scoring event marked unavailable and synthesis stubbed. There were zero browser-recognition calls. The test recording displayed its transcript without sending it. The [ten synthetic phrases](isolation/voice-after.json) on port 8000 had 0% word error rate and 263 / 476 ms median / p95 request time. The [baseline](isolation/voice-before.json) also had 0% WER with 255 / 560 ms. This verifies the local pathway, not performance on real voices. There is no native server installation in this workspace. Physical mic, audible output and HTTPS on another device remain unverified.
