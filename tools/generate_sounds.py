#!/usr/bin/env python3
"""
Tạo toàn bộ âm thanh (.ogg) + sounds.json cho mod PunchySounds bằng tổng hợp âm.
Yêu cầu: python3, numpy, scipy, ffmpeg (có libvorbis).
Chạy:  python3 tools/generate_sounds.py
Chỉnh âm: sửa bảng ATTACK / các hàm place_* / các hàm env_* bên dưới rồi chạy lại.
"""
import json, os, subprocess, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSET = os.path.join(ROOT, "src/main/resources/assets/punchysounds")
SND_DIR = os.path.join(ASSET, "sounds")
MODID = "punchysounds"


# ------------------------------------------------------------ DSP helpers
def filt(x, band, order=4):
    lo, hi = band
    if lo and hi:
        sos = signal.butter(order, [lo, hi], "bandpass", fs=SR, output="sos")
    elif hi:
        sos = signal.butter(order, hi, "lowpass", fs=SR, output="sos")
    else:
        sos = signal.butter(order, lo, "highpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x)


def noise(rng, dur, tau, band=None, atk=0.0004):
    n = int(SR * dur)
    raw = rng.standard_normal(n)
    if band:
        raw = filt(raw, band)
    raw = raw / (2.0 * raw.std() + 1e-9)
    t = np.arange(n) / SR
    env = np.exp(-t / tau) * np.minimum(1.0, t / atk)
    return raw * env


def sweep(dur, f0, f1, tau, drop=0.18):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t / (dur * drop))
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t / tau) * np.minimum(1.0, t / 0.0008)


def partials(dur, base, ratios, amps, taus):
    n = int(SR * dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for r, a, tau in zip(ratios, amps, taus):
        if base * r < SR / 2 - 500:
            out += a * np.sin(2 * np.pi * base * r * t) * np.exp(-t / tau)
    return out * np.minimum(1.0, t / 0.0006)


def mix(length, *layers):
    out = np.zeros(int(SR * length))
    for sig, delay, gain in layers:
        d = int(SR * delay)
        m = min(len(sig), len(out) - d)
        if m > 0:
            out[d:d + m] += sig[:m] * gain
    return out


def drive(x, amount):
    return np.tanh(x * amount) / np.tanh(amount)


def finish(x, peak=0.9):
    x = filt(x, (25, None), 2)
    thr = 10 ** (-60 / 20) * np.max(np.abs(x))
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx):
        x = x[: idx[-1] + 1]
    fade = min(len(x) // 2, int(0.02 * SR))
    if fade > 0:
        x[-fade:] *= np.linspace(1, 0, fade)
    return x / (np.max(np.abs(x)) + 1e-9) * peak


# ------------------------------------------------------------ vũ khí
METAL = (1.0, 2.76, 5.4, 8.93)
# b=thân (f0,f1,tau,amp) | s=sub (f0,f1,tau,amp) | c=crack (band,tau,amp)
# t=thud noise (lowpass,tau,amp) | r=ring kim loại (base,amp,tau) | dur | dr=drive
ATTACK = {
    "fist":    dict(b=(170, 60, .07, 1.0), s=(90, 40, .10, .70), c=((900, 4200), .018, .8),   t=(1200, .05, .5),  r=(0, 0, .1),       dur=.35, dr=2.2),
    "sword":   dict(b=(150, 70, .05, .70), s=(100, 55, .08, .50), c=((2500, 9000), .02, .9),  t=(2500, .03, .3),  r=(1350, .35, .16), dur=.50, dr=2.0),
    "axe":     dict(b=(125, 48, .11, 1.0), s=(80, 36, .16, .90),  c=((300, 3000), .045, .9),  t=(900, .07, .7),   r=(640, .22, .12),  dur=.60, dr=2.6),
    "mace":    dict(b=(90, 34, .20, 1.1),  s=(62, 28, .30, 1.1),  c=((200, 2500), .06, .9),   t=(700, .12, .9),   r=(310, .35, .28),  dur=.90, dr=3.0),
    "trident": dict(b=(140, 75, .06, .70), s=(95, 50, .09, .50),  c=((3000, 11000), .014, 1.0), t=(2000, .03, .25), r=(920, .30, .20), dur=.55, dr=2.0, pierce=True),
    "spear":   dict(b=(170, 85, .045, .65), s=(110, 60, .06, .40), c=((1800, 8000), .012, 1.0), t=(1800, .025, .25), r=(1900, .20, .10), dur=.40, dr=2.0, pierce=True),
    "tool":    dict(b=(160, 72, .06, .90), s=(95, 50, .09, .50),  c=((500, 3000), .03, .8),   t=(1500, .045, .4), r=(720, .12, .06),  dur=.40, dr=2.2),
}


def impact(rng, p, crit=False):
    dur = p["dur"] + (0.35 if crit else 0)
    k_s, k_c, k_r = (1.5, 1.3, 1.8) if crit else (1, 1, 1)
    b, s, c, t, r = p["b"], p["s"], p["c"], p["t"], p["r"]
    layers = [
        (sweep(.5, b[0], b[1], b[2]), 0, b[3] * (1.25 if crit else 1)),
        (sweep(.9, s[0], s[1], s[2] * (1.3 if crit else 1)), 0, s[3] * k_s),
        (noise(rng, .25, c[1], c[0]), 0, c[2] * k_c),
        (noise(rng, .4, t[1], (None, t[0])), 0, t[2]),
    ]
    if r[0]:
        layers.append((partials(dur, r[0], METAL, (1, .6, .35, .2),
                                (r[2] * k_r, r[2] * .6 * k_r, r[2] * .35 * k_r, r[2] * .2 * k_r)),
                       0.002, r[1] * (1.6 if crit else 1)))
    if p.get("pierce"):
        layers.append((sweep(.08, 3400, 900, .03, .3), 0, .30))
    if crit:
        layers.append((partials(.6, 3200, (1, 1.47, 2.16), (1, .7, .5), (.22, .17, .12)), 0.004, .20))
        layers.append((noise(rng, .08, .02, (4000, 12000)), 0, .45))
    return drive(mix(dur, *layers), p["dr"] + (0.6 if crit else 0))


def make_sweep(rng):
    n = int(SR * .35)
    t = np.arange(n) / SR

    def g(c, w):
        return np.exp(-((t - c) ** 2) / (2 * w * w))

    low = noise(rng, .35, 10, (500, 1300), 0.0001) * g(.06, .035)
    mid = noise(rng, .35, 10, (1300, 3200), 0.0001) * g(.10, .04)
    hi = noise(rng, .35, 10, (3200, 9000), 0.0001) * g(.15, .05)
    x = mix(.35, (low, 0, 1.1), (mid, 0, 1.0), (hi, 0, .9),
            (partials(.3, 1500, METAL, (1, .5, .3, .2), (.12, .08, .05, .03)), .05, .25),
            (sweep(.25, 130, 70, .06), 0, .5))
    return drive(x, 1.8)


def make_knock(rng):
    x = mix(.55, (sweep(.55, 80, 30, .22, .15), 0, 1.2),
            (noise(rng, .3, .1, (None, 500)), 0, .8),
            (noise(rng, .05, .012, (300, 2000)), 0, .5))
    return drive(x, 2.8)


def make_mace_smash(rng):
    debris = np.zeros(int(SR * .9))
    for _ in range(26):
        pos = int(rng.uniform(0.02, 0.6) * SR)
        click = noise(rng, .03, .006, (800, 5000))
        m = min(len(click), len(debris) - pos)
        debris[pos:pos + m] += click[:m] * rng.uniform(.2, .7)
    x = mix(1.4,
            (sweep(1.2, 58, 22, .55, .12), 0, 1.4),
            (sweep(.8, 95, 30, .30), 0, 1.0),
            (noise(rng, .8, .4, (None, 900)), 0, 1.0),
            (noise(rng, .3, .08, (200, 3000)), 0, 1.1),
            (debris, .03, .8),
            (partials(1.2, 240, METAL, (1, .6, .35, .2), (.5, .3, .18, .1)), 0.003, .35))
    return drive(x, 3.2)


# ------------------------------------------------------------ đặt block (3 biến thể/loại, nốt ngũ cung)
def place_stone(rng, k):
    f = (1, 1.122, 1.335)[k]
    n = int(SR * .3)
    t = np.arange(n) / SR
    ping = np.sin(2 * np.pi * 392 * f * t) * np.exp(-t / .09)
    return drive(mix(.35, (sweep(.2, 300 * f, 110 * f, .05), 0, 1.0), (ping, 0.002, .30),
                     (noise(rng, .15, .035, (None, 900)), 0, .6),
                     (noise(rng, .03, .005, (1500, 6000)), 0, .5)), 1.6)


def place_wood(rng, k):
    f = (329.6, 392.0, 440.0)[k]
    n = int(SR * .4)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * f * t) * np.exp(-t / .10) + .3 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / .025)
    return drive(mix(.4, (tone, 0, .8), (sweep(.15, 190, 120, .04), 0, .55),
                     (noise(rng, .05, .008, (800, 4000)), 0, .6)), 1.5)


def place_soft(rng, k):
    f = (1, 1.12, .92)[k]
    return drive(mix(.3, (sweep(.25, 130 * f, 65 * f, .06), 0, 1.0),
                     (noise(rng, .2, .05, (None, 600), 0.004), 0, .7),
                     (sweep(.1, 650 * f, 380 * f, .03), 0.005, .22)), 1.3)


def place_glass(rng, k):
    base = (1318.5, 1480.0, 1568.0)[k]
    return drive(mix(.8, (partials(.8, base, (1, 2.32, 4.25, 6.63), (1, .5, .3, .15), (.28, .14, .07, .04)), 0, .7),
                     (noise(rng, .02, .004, (5000, None)), 0, .5),
                     (sweep(.1, 300, 200, .02), 0, .3)), 1.4)


def place_metal(rng, k):
    base = (520.0, 587.3, 660.0)[k]
    return drive(mix(.8, (partials(.8, base, METAL, (.7, .5, .3, .2), (.35, .2, .1, .05)), 0, 1.0),
                     (sweep(.15, 160, 90, .05), 0, .8),
                     (noise(rng, .03, .006, (2000, 9000)), 0, .6)), 1.7)


PLACE = {"stone": place_stone, "wood": place_wood, "soft": place_soft,
         "glass": place_glass, "metal": place_metal}


# ------------------------------------------------------------ môi trường
def make_ir(rng, rt60, pre, lp, hp=None):
    n = int(SR * rt60 * 1.1)
    t = np.arange(n) / SR
    ir = rng.standard_normal(n) * np.exp(-6.9 * t / rt60)
    ir = filt(ir, (None, lp))
    if hp:
        ir = filt(ir, (hp, None))
    sd = ir.std()
    for _ in range(8):  # phản xạ sớm
        p = int(rng.uniform(.008, .06) * SR)
        ir[p] += rng.uniform(.5, 1.2) * (1 if rng.random() > .5 else -1) * sd * 8
    return np.concatenate([np.zeros(int(pre * SR)), ir])


def reverb(x, ir, wet, dry=1.0):
    y = signal.fftconvolve(x, ir)
    y *= np.sqrt(np.sum(x ** 2) / (np.sum(y ** 2) + 1e-12))
    out = y * wet
    out[:len(x)] += x * dry
    return out


def env_default(x, rng):
    return x


def env_cave(x, rng):
    return reverb(x, make_ir(rng, 1.8, .018, 4500), .55)


def env_water(x, rng):
    y = filt(x, (None, 600))
    y = reverb(y, make_ir(rng, .35, .004, 800), .4)
    t = np.arange(len(y)) / SR
    return y * (1 + .12 * np.sin(2 * np.pi * 6.5 * t))


def env_nether(x, rng):
    y = x + .35 * filt(x, (None, 250))
    y = reverb(y, make_ir(rng, 1.3, .01, 7000), .45)
    e = filt(y, (None, 3000))
    for d, g in ((.11, .30), (.23, .15)):
        pad = int(d * SR)
        y = np.concatenate([y, np.zeros(pad)])
        y[pad:pad + len(e)] += e * g
    return drive(y, 1.4)


def env_end(x, rng):
    y = reverb(x, make_ir(rng, 2.6, .03, 9000, 300), .6)
    up = filt(signal.resample_poly(x, 1, 2), (400, None), 2)
    up = reverb(up, make_ir(rng, 1.5, .01, 10000, 500), .5)
    off = int(.03 * SR)
    y = np.concatenate([y, np.zeros(max(0, off + len(up) - len(y)))])
    y[off:off + len(up)] += up * .22
    return y


ENVS = {"default": env_default, "cave": env_cave, "underwater": env_water,
        "nether": env_nether, "end": env_end}


# ------------------------------------------------------------ build
def rng_for(name):
    return np.random.default_rng(zlib.crc32(name.encode()))


def render_jobs():
    jobs = []
    for w, p in ATTACK.items():
        jobs.append((f"{w}_hit", lambda r, p=p: impact(r, p, False)))
        jobs.append((f"{w}_crit", lambda r, p=p: impact(r, p, True)))
    jobs += [("sweep", make_sweep), ("knock", make_knock), ("mace_smash", make_mace_smash)]
    for m, fn in PLACE.items():
        for k in range(3):
            jobs.append((f"place_{m}_{k + 1}", lambda r, fn=fn, k=k: fn(r, k)))
    return jobs


def write_ogg(args):
    name, data = args
    with tempfile.TemporaryDirectory() as td:
        wav = os.path.join(td, "a.wav")
        wavfile.write(wav, SR, (np.clip(data, -1, 1) * 32767).astype(np.int16))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-ac", "1",
                        "-c:a", "libvorbis", "-q:a", "5",
                        os.path.join(SND_DIR, name + ".ogg")], check=True)


def main():
    os.makedirs(SND_DIR, exist_ok=True)
    for f in os.listdir(SND_DIR):
        if f.endswith(".ogg"):
            os.remove(os.path.join(SND_DIR, f))
    outputs = []
    for base, factory in render_jobs():
        dry = factory(rng_for(base))
        for env, fx in ENVS.items():
            name = f"{base}_{env}"
            outputs.append((name, finish(fx(dry.copy(), rng_for(name)))))
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(write_ogg, outputs))

    events = {}
    for w in ATTACK:
        for env in ENVS:
            for kind in ("hit", "crit"):
                events[f"{w}_{kind}_{env}"] = {"sounds": [f"{MODID}:{w}_{kind}_{env}"]}
    for single in ("sweep", "knock", "mace_smash"):
        for env in ENVS:
            events[f"{single}_{env}"] = {"sounds": [f"{MODID}:{single}_{env}"]}
    for m in PLACE:
        for env in ENVS:
            events[f"place_{m}_{env}"] = {"sounds": [f"{MODID}:place_{m}_{k}_{env}" for k in (1, 2, 3)]}
    with open(os.path.join(ASSET, "sounds.json"), "w", encoding="utf-8") as f:
        json.dump(events, f, indent=1)
    print(f"OK: {len(outputs)} file .ogg, {len(events)} sound events")


if __name__ == "__main__":
    main()
