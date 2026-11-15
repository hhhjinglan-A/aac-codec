# NOTES — 模块说明（简单中文）

每完成一个模块就在这里补一段，每段 3–5 句：它在做什么、为什么这样做。

---

## scripts/prepare_audio.py — 准备测试音频

这个脚本把 `audio_raw/` 里的原始音频变成编解码器需要的格式：48 kHz、单声道、16-bit，每段正好 10 秒（480000 个样本）。
它先取前 10 秒，再把左右声道用浮点数求平均变成单声道，这样不会因为整数相加而溢出。
原始文件是 44.1 kHz，所以用 `resample_poly` 做 160/147 倍的重采样，因为 44100 × 160 / 147 = 48000，正好是整数比，不需要近似。
重采样可能让峰值变大，所以保存前会检查是否削波（超过 16-bit 能表示的范围）；如果会削波，就把整段音量统一调小，并打印出调了多少 dB。
castanets 是留出的最终测试素材，调 PAM 时不能用它来做决定，只能在最后测试时使用。

---

## 待完成的模块

- `src/codec/mdct.py`
- `src/codec/bands.py`
- `src/codec/pam_baseline.py`
- `src/codec/pam_improved.py`
- `src/codec/quantize.py`
- `src/codec/allocation.py`
- `src/codec/bitstream.py`
- `encode.py` / `decode.py`
