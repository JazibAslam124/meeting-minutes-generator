# Deploying the public demo

There are two demo pages in this project:

- **`app.py` (recommended)** — a real drag-and-drop upload: visitors upload a short
  clip and get a live transcript + minutes back. It actually calls Whisper and an LLM,
  so it costs API quota and needs safety limits, all built in: a duration cap (default
  8 min), a file-size cap (default 15 MB), per-visitor and per-day rate limits
  (`throttle.py`), generic error messages, and no permanent storage of uploads.
- **`demo_app.py` (fallback)** — a static page showing one pre-made example. Makes
  zero API calls, needs no `.env` at all. Useful if you'd rather not expose a public
  upload endpoint, or as a backup if `app.py` ever needs to come down.

Either way, this reuses your Knowledge Worker VM, Caddy install and overall pattern —
most of this will feel familiar.

## 1. For app.py: decide your limits
Transcription + an LLM call both cost real quota on your Groq account, shared with
Knowledge Worker if it's the same key. Conservative defaults are already set
(`LIMIT_PER_IP_HOUR=3`, `LIMIT_PER_DAY=15`, `MAX_AUDIO_SECONDS=480`,
`MAX_AUDIO_MB=15`) — tune them in `.env` if you want, but don't raise `LIMIT_PER_DAY`
carelessly, since Groq's free tier is a shared daily cap across every call you make
(including Knowledge Worker, if using the same key).

## 2. For demo_app.py only: prepare a real example first
Skip this if deploying app.py.
```bash
python minutes.py your_meeting.mp3 --context "whatever context helps"
```
Copy the two files it writes into `sample/` as `transcript.txt` and `minutes.md`, and
write one line in `sample/source.txt` about the recording's source and licence. See
`sample/README.md`.

## 3. Push to GitHub, same as before
```bash
git init && git add . && git commit -m "Meeting minutes generator"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/meeting-minutes-generator.git
git push -u origin main
```
Check `.env` is not in the list before pushing (it's in `.gitignore`).

## 4. On the same Oracle VM as Knowledge Worker
```bash
ssh -i path\to\key ubuntu@YOUR-IP
git clone https://github.com/YOUR-USERNAME/meeting-minutes-generator.git meeting_minutes
cd meeting_minutes
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env   # add your Groq key if deploying app.py
chmod 600 .env
sudo apt install -y ffmpeg          # app.py needs both ffmpeg and ffprobe server-side
```
`demo_app.py` alone needs no `.env` and no ffmpeg (it never processes audio).

## 5. Open the port
Same two-firewall pattern as before: Oracle Security List ingress rule for TCP port
`7880`, plus on the VM:
```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 7880 -j ACCEPT
sudo netfilter-persistent save
```
(Skip if reaching it only through Caddy on 443, see step 7.)

## 6. Run as a service
`deploy/meetingminutes.service` runs `app.py` by default. Edit `ExecStart` in that
file first if you'd rather run `demo_app.py` instead.
```bash
sudo cp deploy/meetingminutes.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now meetingminutes
sudo systemctl status meetingminutes --no-pager
```

## 7. HTTPS, reusing your existing Caddy install
1. Create a second free domain on duckdns.org, e.g. `jazibmeetingminutes.duckdns.org`,
   pointed at the same server IP.
2. `sudo nano /etc/caddy/Caddyfile` and append the block from
   `deploy/Caddyfile.snippet` **below** your existing Knowledge Worker block (one
   Caddyfile serves multiple sites — don't replace the existing block).
3. `sudo systemctl restart caddy`
4. Visit `https://jazibmeetingminutes.duckdns.org`.

## Updating later
```bash
cd ~/meeting_minutes && git pull && sudo systemctl restart meetingminutes
```