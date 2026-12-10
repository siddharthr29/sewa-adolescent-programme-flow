"""Make the narration audio with Sarvam TTS (bulbul).
Run:  SARVAM_API_KEY=... python3 voice/gen_voice.py        (from the site folder)
Optional: SARVAM_MODEL (default bulbul:v3), SARVAM_SPEAKER_EN / SARVAM_SPEAKER_GU (default priya).
Calls are sequential and paced (one at a time, ~1 s apart). Writes audio/<lang>/sN.m4a + audio/manifest.json.
Request shape follows Sarvam's text-to-speech docs; not verified against a live key from this machine yet.
"""
import base64, io, json, os, re, subprocess, sys, time, urllib.error, urllib.request, wave
KEY = os.environ.get('SARVAM_API_KEY') or sys.exit('Set SARVAM_API_KEY')
MODEL = os.environ.get('SARVAM_MODEL', 'bulbul:v3')
LANGS = os.environ.get('LANGS', 'gu,hi').split(',')  # voice only for these (user: Gujarati + Hindi, no English)
SPK = {l: os.environ.get(f'SARVAM_SPEAKER_{l.upper()}', 'kavya') for l in LANGS}
CODE = {'en': 'en-IN', 'gu': 'gu-IN', 'hi': 'hi-IN'}
MAXC = 450  # keep each request under the per-call text limit

def chunks(text):
    parts, cur = [], ''
    for s in re.split(r'(?<=[.?!।:])\s+', text):
        if cur and len(cur) + len(s) + 1 > MAXC:
            parts.append(cur); cur = s
        else:
            cur = f'{cur} {s}'.strip()
    return parts + [cur] if cur else parts

def tts(text, lang):
    body = json.dumps({'text': text, 'target_language_code': CODE[lang], 'speaker': SPK[lang], 'model': MODEL,
                       'pace': float(os.environ.get('SARVAM_PACE', '1.0')), 'temperature': float(os.environ.get('SARVAM_TEMP', '0.7')), 'speech_sample_rate': 24000}).encode()
    req = urllib.request.Request('https://api.sarvam.ai/text-to-speech', body,
                                 {'api-subscription-key': KEY, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return base64.b64decode(json.load(r)['audios'][0])
    except urllib.error.HTTPError as e:
        sys.exit(f'Sarvam {e.code}: {e.read().decode()[:600]}')

def join_wavs(blobs, out):
    with wave.open(out, 'wb') as w:
        for i, b in enumerate(blobs):
            with wave.open(io.BytesIO(b)) as r:
                if i == 0: w.setparams(r.getparams())
                w.writeframes(r.readframes(r.getnframes()))

N = json.load(open('voice/narration.json'))
assert all(len(N[l]) == 10 for l in LANGS)
assert all(len(c) <= MAXC for l in LANGS for t in N[l] for c in chunks(t)), 'a sentence is longer than the limit'
manifest = {}
for lang in LANGS:
    texts = N[lang]
    os.makedirs(f'audio/{lang}', exist_ok=True)
    for i, text in enumerate(texts, 1):
        blobs = []
        for c in chunks(text):
            blobs.append(tts(c, lang)); time.sleep(1.0)
        wav = f'audio/{lang}/s{i}.wav'; m4a = f'audio/{lang}/s{i}.m4a'
        join_wavs(blobs, wav)
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-af', 'volume=-1.5dB', '-c:a', 'aac', '-b:a', '80k', m4a], check=True)
        os.remove(wav)
        manifest.setdefault(lang, []).append(f's{i}.m4a'); print(lang, i, 'ok', flush=True)
json.dump({'model': MODEL, 'speakers': SPK, 'files': manifest}, open('audio/manifest.json', 'w'), indent=1)
print('done')
