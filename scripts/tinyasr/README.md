# Second speech check: instructions for the computer doing the work

Written for the person or AI agent who continues this job on another computer. No other context is needed.

## The job

Each recording behind the site already has, or is getting, a transcript from GigaAM. This job makes a second, independent transcript with TinyASR. The two are compared later, on the main computer, to find misheard names, numbers and negations.

- **Input:** `queue.txt`, 578 YouTube video ids. The recordings already finished are not in it.
- **Output:** two small files per recording in `.cache_whisper/tinyasr/`, and one zip of them all.
- **Done when:** `run.py` ends with `done, 0 failed`, or the only failures left are recordings that failed on three separate runs.

## Rules

- Do not change any digest, transcript, template or other file of the project. This job only creates files in `.cache_whisper/`, which git ignores.
- Do not commit, push or deploy anything, including the results.
- Do not replace TinyASR with another model, and do not edit the output by hand.
- Do not work around a refused download with accounts, cookies or proxies. Leave it and report the id.

## Steps

1. Install git, curl, ffmpeg, yt-dlp, Python 3.9 or newer, and Rust 1.85 or newer. On a Mac with Homebrew: `brew install rust ffmpeg yt-dlp`. yt-dlp must be version 2026.10.26 or newer: YouTube refuses older ones with "HTTP Error 403". If Homebrew's is older, use `python3 -m pip install -U yt-dlp`.

2. From the top folder of the repository, set up once. This fetches the TinyASR code and a 33 MB model, checks them and builds the runner. It ends with `ready`.

   ```bash
   python3 scripts/tinyasr/setup.py
   ```

3. Test one short recording (4 minutes).

   ```bash
   python3 scripts/tinyasr/run.py NrBRb9CswMs
   ```

   It should print `4 min` and `344 words`. If it does, go on.

4. Start the whole queue, and keep the computer awake. On a Mac, put `caffeinate -i` in front.

   ```bash
   python3 scripts/tinyasr/run.py
   ```

   It prints one line per recording. Expect a day or more in all, depending on the processor. Each recording is downloaded, transcribed and then deleted, so little disk space is needed. `--threads N` sets how many processor cores it uses (4 by default); use fewer if the computer becomes slow.

5. If it stops for any reason, run step 4 again. Finished recordings are skipped, and failed ones are tried again.

If the main computer's `.cache_whisper/audio` folder (about 34 GB) can be copied over first, nothing needs downloading. Copied audio is used and kept.

## Handing back

Give the owner `.cache_whisper/tinyasr-results.zip` and tell them how many recordings finished and which ids failed, with the reason shown. The zip is unpacked into `.cache_whisper/tinyasr/` on the main computer, where the comparison is made.
