import json
import math
import re
import statistics
from pathlib import Path
from typing import Any

from movietrans.infra.ffmpeg import FFmpegAdapter


def _num(text: str) -> float:
    try:
        val = float(text)
        return -120.0 if math.isinf(val) and val < 0 else 0.0 if math.isnan(val) or math.isinf(val) else val
    except ValueError:
        return -120.0


def _last_value(text: str, label: str, default: float = 0.0) -> float:
    matches = re.findall(rf"{re.escape(label)}:\s*([-\w.]+)", text)
    return _num(matches[-1]) if matches else default


def _overall(stderr: str) -> str:
    return stderr[stderr.rfind("] Overall") :]


def measure_metrics(ffmpeg: FFmpegAdapter, audio_path: Path, duration: float = 0.0) -> dict[str, float]:
    af = "ebur128=peak=true,astats,aspectralstats=measure=centroid+rolloff:win_size=4096,ametadata=mode=print:file=-"
    proc = ffmpeg.run(["-nostats", "-i", str(audio_path), "-map", "0:a:0", "-af", af, "-f", "null", "-"])
    summary = proc.stderr[proc.stderr.rfind("Summary:") :]
    overall = _overall(proc.stderr)
    centroids = [float(v) for v in re.findall(r"\.centroid=([-\d.e]+)", proc.stdout)]
    rolloffs = [float(v) for v in re.findall(r"\.rolloff=([-\d.e]+)", proc.stdout)]
    metrics = {
        "integrated_lufs": _last_value(summary, "I", -120.0),
        "loudness_range_lu": _last_value(summary, "LRA"),
        "true_peak_db": _last_value(summary, "Peak", -120.0),
        "dc_offset": _last_value(overall, "DC offset"),
        "peak_level_db": _last_value(overall, "Peak level dB"),
        "rms_level_db": _last_value(overall, "RMS level dB"),
        "flat_factor": _last_value(overall, "Flat factor"),
        "noise_floor_db": _last_value(overall, "Noise floor dB"),
    }
    if centroids:
        metrics["spectral_centroid_hz"] = round(statistics.median(centroids), 1)
    if rolloffs:
        metrics["rolloff_hz"] = round(statistics.median(rolloffs), 1)

    if duration > 0:
        def band_power(band_af: str) -> float:
            powers = []
            for pos in (0.2, 0.5, 0.8):
                start = max(0.0, duration * pos - 10)
                chain = f"{band_af},astats" if band_af else "astats"
                out = ffmpeg.run(["-ss", f"{start:.1f}", "-t", "20", "-i", str(audio_path), "-map", "0:a:0", "-af", chain, "-f", "null", "-"]).stderr
                powers.append(10 ** (_last_value(_overall(out), "RMS level dB", -120.0) / 10))
            return sum(powers) / len(powers)

        base = band_power("") or 1e-20
        metrics["sub_80hz_ratio"] = round(band_power("lowpass=f=80:p=2") / base, 4)
        h50 = band_power("bandpass=f=50:w=8:t=h") / base
        h60 = band_power("bandpass=f=60:w=8:t=h") / base
        metrics["hum_ratio"] = round(max(h50, h60), 4)
        metrics["hum_freq_hz"] = 50.0 if h50 >= h60 else 60.0
    return metrics


def diagnose_quality(metrics: dict[str, float], options: dict[str, Any]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    def add(kind: str, value: float, detail: str, action: str, **extra: Any) -> None:
        issues.append({"type": kind, "value": value, "detail": detail, "action": action, **extra})

    target_i = float(options.get("target_lufs", -16.0))
    lufs = metrics.get("integrated_lufs", -120.0)
    if lufs < float(options.get("min_lufs", -27.0)):
        add("low_loudness", lufs, f"整体响度 {lufs:.1f} LUFS 偏低，不利于语音识别", f"loudnorm I={target_i} LUFS")
    elif lufs > float(options.get("max_lufs", -14.0)):
        add("high_loudness", lufs, f"整体响度 {lufs:.1f} LUFS 过高，存在过载风险", f"loudnorm I={target_i} LUFS")

    lra = metrics.get("loudness_range_lu", 0.0)
    if lra > float(options.get("max_lra", 18.0)):
        add("wide_dynamic_range", lra, f"响度动态范围 {lra:.1f} LU 过大，轻声对白易听不清", "动态响度归一化")

    dc = metrics.get("dc_offset", 0.0)
    if abs(dc) > 0.005:
        add("dc_offset", dc, f"存在直流偏移 {dc:.4f}", "25Hz 高通滤波去除直流与次声波")

    sub80 = metrics.get("sub_80hz_ratio", 0.0)
    if sub80 > float(options.get("rumble_ratio_threshold", 0.22)):
        add("low_frequency_rumble", sub80, f"80Hz 以下低频能量占比 {sub80:.1%} 偏高（轰鸣/震动噪声）", "45Hz 高通滤波")

    hum_ratio = metrics.get("hum_ratio", 0.0)
    if hum_ratio > float(options.get("hum_ratio_threshold", 0.08)):
        freq = metrics.get("hum_freq_hz", 50.0)
        add("mains_hum", hum_ratio, f"检测到 {freq:.0f}Hz 工频哼声及其谐波", "工频及二次谐波窄带衰减", frequency_hz=freq)

    centroid, rolloff = metrics.get("spectral_centroid_hz"), metrics.get("rolloff_hz")
    if centroid is not None and rolloff is not None and centroid < float(options.get("muffled_centroid_hz", 1100)) and rolloff < float(options.get("muffled_rolloff_hz", 2000)):
        add("muffled_speech", centroid, f"频谱质心 {centroid:.0f}Hz、滚降点 {rolloff:.0f}Hz 偏低，声音发闷、清晰度不足", "3kHz 临场度提升 + 高频架式提亮（类锐化补偿）")

    flat, tp = metrics.get("flat_factor", 0.0), metrics.get("true_peak_db", -120.0)
    if flat > 0 and tp > -0.5:
        add("clipping", flat, f"检测到削波/削顶迹象（平顶因子 {flat:.2f}，真峰值 {tp:.2f} dBTP）", "限幅并归一化防止过载")
    elif tp > -0.5:
        add("high_true_peak", tp, f"真峰值 {tp:.2f} dBTP 超过 -0.5 dBTP，存在样本间过载风险", "前瞻限幅限制峰值至约 -1.0 dBFS")

    noise, limit = metrics.get("noise_floor_db"), options.get("max_noise_floor_db")
    if noise is not None and limit is not None and noise > float(limit):
        add("elevated_noise_floor", noise, f"底噪电平约 {noise:.1f} dBFS 偏高", "轻度 FFT 降噪（8dB）")
    return issues


def build_pre_filters(issues: list[dict[str, Any]]) -> list[str]:
    kinds = {i["type"] for i in issues}
    filters = ["highpass=f=45:p=2" if "low_frequency_rumble" in kinds else "highpass=f=25:p=2"] if kinds & {"low_frequency_rumble", "dc_offset"} else []
    if "mains_hum" in kinds:
        freq = float(next(i for i in issues if i["type"] == "mains_hum").get("frequency_hz", 50))
        filters += [f"equalizer=f={freq:.0f}:t=q:w=3:g=-15", f"equalizer=f={freq * 2:.0f}:t=q:w=3:g=-10"]
    if "elevated_noise_floor" in kinds:
        filters.append("afftdn=nr=8:nf=-40")
    if "muffled_speech" in kinds:
        filters += ["equalizer=f=3000:t=q:w=1.0:g=2.5", "treble=g=2:f=6000"]
    if kinds & {"high_true_peak", "clipping"}:
        filters.append("alimiter=limit=0.891:level=false")
    return filters


def loudnorm_first_pass(ffmpeg: FFmpegAdapter, input_path: Path, pre_filters: list[str], options: dict[str, Any]) -> dict[str, str]:
    ti, tp, tlra = float(options.get("target_lufs", -16.0)), float(options.get("target_true_peak_db", -1.5)), float(options.get("target_lra", 11.0))
    chain = ",".join([*pre_filters, f"loudnorm=I={ti}:TP={tp}:LRA={tlra}:print_format=json"])
    proc = ffmpeg.run(["-i", str(input_path), "-vn", "-af", chain, "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.S)
    if not m:
        raise RuntimeError("failed to parse loudnorm first-pass measurements")
    data = json.loads(m.group(0))
    keys = {"I": "input_i", "TP": "input_tp", "LRA": "input_lra", "thresh": "input_thresh", "offset": "target_offset"}
    out = {k: str(data[v]) for k, v in keys.items()}
    return {**out, "target_I": str(ti), "target_TP": str(tp), "target_LRA": str(tlra)}


def loudnorm_second_filter(pre_filters: list[str], measured: dict[str, str], linear: bool) -> str:
    ln = (
        f"loudnorm=I={measured['target_I']}:TP={measured['target_TP']}:LRA={measured['target_LRA']}"
        f":measured_I={measured['I']}:measured_TP={measured['TP']}"
        f":measured_LRA={measured['LRA']}:measured_thresh={measured['thresh']}"
        f":offset={measured['offset']}:linear={'true' if linear else 'false'}"
    )
    return ",".join([*pre_filters, ln]) if pre_filters else ln
