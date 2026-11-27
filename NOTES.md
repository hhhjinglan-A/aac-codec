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

## src/codec/constants.py — 全局常量

所有固定的数字（48000、2048、1024、16 bit、768 kb/s、4 bit 分配码、6 bit 比例因子）都放在这一个文件里。
其他模块都从这里读，这样不会出现两个地方写的数字不一样。
`__init__.py` 故意是空的：如果它导入了 PAM，解码器一导入 `codec` 就会间接加载 PAM，违反“解码器不能用 PAM”的规则。

---

## src/codec/mdct.py — MDCT 变换

MDCT 把 2048 个时间样本变成 1024 个频率系数，帧之间重叠一半（hop 1024）。
反变换后每帧都带有“时域混叠”，但正弦窗满足 Princen–Bradley 条件（w[n]² + w[n+1024]² = 1），相邻两帧的混叠正好抵消（TDAC），所以重叠相加就能完美还原。
信号开头补 1024 个零，结尾补到 1024 的倍数后再补 1024 个零，这样每个真实样本都落在两帧里；合成后按原始长度裁掉补的零，输出和输入逐样本对齐。
快速版本把余弦写成复指数的实部，用一次 2048 点 FFT 加前后两个“旋转因子”算出；慢速版本直接按公式做矩阵乘法，只用来在测试里核对快速版本。
不量化时的还原误差最大约 2e-13（报告在 `results/reconstruction.md`），远小于要求的 1e-10，说明变换和边界处理都是对的。

---

## src/codec/bands.py — 频带划分

把 1024 个 MDCT 系数分成 49 个频带，用的是 AAC 标准里 48 kHz 长窗的 scalefactor band 表（边界从 0 到 1024）。
同一个频带里的系数共用一个比例因子和一个比特数，这样附加信息（side info）很少。
低频带很窄（4 个 bin ≈ 94 Hz），高频带很宽（最宽 96 个 bin），这和人耳的临界频带大致一致：低频分辨率高，高频分辨率低。
模块还给出每个频带的中心频率（Hz）和 Bark 值（Zwicker–Terhardt 公式），PAM 和画图都会用到。
`band_sum / band_min / band_max` 用 `reduceat` 一次算完 49 个频带，编码器和 PAM 共用，保证两个 PAM 用的是同一套频带。

---

## src/codec/pam_baseline.py — 基础版心理声学模型

PAM 拿到和 MDCT 完全相同的 2048 个样本，加 Hann 窗做 FFT 得到功率谱，并校准成“满幅度正弦波 = 96 dB SPL”（常数 `SPL_OFFSET_DB ≈ 41.8 dB`，画图也用它）。
绝对听阈用 Terhardt 公式，因为公式在 0 Hz 会变成无穷大，所以 20 Hz 以下都用 20 Hz 的值；掩蔽者是高于听阈的功率谱局部最大值。
每个掩蔽者用 Schroeder 扩散函数在 Bark 域向两边扩散，基础版把所有掩蔽者都当成噪声类，偏移量用 MPEG-1 Model 1 的 −2.025 − 0.175z dB；所有掩蔽曲线和听阈在功率域相加，得到全局掩蔽曲线。
每个频带的 SMR = 带内信号能量 ÷（带内最低阈值 × 带宽），只把这个比值交给 MDCT 那边用，这样 FFT 和 MDCT 的绝对电平不一样也没关系。
在 harpsichord 上可以看到：因为偏移量只有约 −3～−6 dB，而且几十个掩蔽者的能量叠加在一起，全局掩蔽曲线几乎盖过了所有谱峰，大部分频带 SMR 是负数——这是基础版偏“乐观”的地方，也是改进版要解决的问题。

---

## src/codec/quantize.py — 比例因子和量化器

每个频带的比例因子取带内最大绝对值，再向上取到 1.5 dB 一级的表里（6 bit，64 级），向上取是为了保证量化器永远不会过载。
表的最高一级是 MDCT 系数可能的最大值（输入在 ±1 以内时 |X| ≤ 窗函数之和 ≈ 1304），往下 63 级共覆盖 94.5 dB。
量化器是中平（midtread）均匀量化：b 比特有 2^b − 1 个电平，0 是其中一个电平，所以很小的系数会直接变成 0。
步长 Δ = 2·sf/(2^b − 1)，量化误差最大 Δ/2，平均噪声约 Δ²/12，比特分配就是用这个公式来预测噪声的。
b 只能取 {0, 2, 3, …, 15}：b=1 只有一个电平（0），没有意义；b=0 表示整个频带置零，也不用传比例因子。

---

## src/codec/allocation.py — 贪心比特分配和比特储备池

每个频带的允许噪声 = MDCT 频带能量 ÷ SMR，预测量化噪声 = Δ²/12 × 系数个数（但不超过频带能量，因为中平量化器的噪声不会比整带置零还大），两者之比就是 NMR。
贪心循环每次把比特给 NMR 最大的频带：0→2 比特时还要付 6 bit 比例因子，之后每加 1 比特付“带宽”个比特；所有 NMR 都低于 0 dB 后也不停，继续用剩下的比特降低 NMR，直到哪一步都付不起为止。
每帧预算 = (目标码率 × 时长 − 文件头比特) ÷ 帧数，这一帧没用完的比特存进储备池，下一帧可以多用，所以总比特数不会超过目标，也不会浪费。
但完全静音的帧（MDCT 全是 0）只能用 196 bit 分配码；harpsichord 结尾有一段静音，第一版里储备池攒下的 3.4 万比特到文件结束都没用掉，实际码率只有 60.6 kb/s（−5.3%）。所以现在静音帧固定只给 196 bit，它们省下的预算平均分给有声音的帧；没有静音帧时和原公式完全一样，改完后误差 < 0.01%。
这个模块只给编码器用，解码器不能导入它：解码器从码流里直接读出每个频带的比特数，不需要知道比特是怎么分出来的。

---

## src/codec/bitstream.py — 码流读写

BitWriter 把整数按指定比特数一位一位写进去（高位在前），BitReader 按同样顺序读出来；内部用 numpy 一次处理一整组数，所以很快。
文件头 20 字节：magic “JHAC”、版本号、采样率、原始样本数（32 bit）、帧数、目标 kbps、PAM 编号；PAM 编号两个模型都有、长度一样，所以两个 PAM 的码流格式完全相同。
每帧先写 49 个 4 bit 分配码，再写有比特的频带的 6 bit 比例因子，最后写量化值；量化值 q 在 [−L, L]，存成 q + L，这样都是非负整数。
文件末尾补零到整字节；这些填充、文件头和附加信息都在 .bin 里，所以用文件大小算出来的码率包含了所有开销。
测试里检查了“分配模块算的比特数 = 实际写进去的比特数”，保证比特储备池的账是对的。

---

## src/codec/pam_improved.py — 改进版心理声学模型

改进版只改“掩蔽者”这一步，FFT、校准、听阈、Schroeder 扩散函数、全局相加和 SMR 都直接调用基础版的函数（`PamResult` 也是同一个类型），这样两个模型的差别只来自掩蔽者。
音调识别参考 MPEG-1 Model 1：局部最大值要比距离 2…dk 的 bin 都高 7 dB 以上；dk 随频率变大，我们保持和 Model 1 相同的赫兹距离（3 kHz 以下 94 Hz、3–6 kHz 141 Hz、6–12 kHz 281 Hz、12 kHz 以上 563 Hz），换成我们 2048 点 FFT 的 bin 就是 4/6/12/24；从距离 2 开始比较是因为 ±1 在 Hann 窗主瓣里面。
音调掩蔽者的电平是 k−1、k、k+1 三个 bin 的功率之和（主瓣里装着正弦波的能量），偏移量 −6.025 − 0.275z dB，比噪声类低约 4–6 dB，因为音调的掩蔽能力比同电平的噪声弱。
去掉音调峰和它周围 ±dk 个 bin 后，每个临界频带（1 Bark）里剩下的能量合并成一个噪声掩蔽者，放在该频带的几何平均 bin 上，偏移量和基础版一样；最后和基础版一样只保留高于听阈的掩蔽者。
在开发素材上观察到：清楚孤立的音调附近阈值确实降低了，但很多谐波（比如两个音靠得很近时）通不过 7 dB 检验，被并入噪声掩蔽者；噪声掩蔽者用的是整个临界频带的总能量，所以很多频带的阈值反而比基础版高（这一点写进了假设文件，没有为此调参）。

### Hypothesis (simple English, written before the full comparison)

The baseline treats tonal parts of the sound as noise, so it overestimates how much a tone can mask. For tonal material like harpsichord it therefore gives too few bits near the tones. The improved model should reduce audible noise at low bit rates, help speech a little, and have only a small effect on castanets. Full text, test plan and the rules for castanets: `results/hypothesis.md`.

---

## encode.py / decode.py — 命令行编码器和解码器

`encode.py` 对每一帧做：MDCT → 同一段 2048 样本送进 PAM 得到 SMR → 贪心分配（带储备池）→ 比例因子和量化 → 写进码流；`--model` 选 baseline 或 improved，其他部分完全一样。
`decode.py` 只读 .bin：先读文件头拿到采样率、样本数和帧数，再逐帧读出比特数、比例因子和量化值，反量化后做 IMDCT 重叠相加，按原始长度裁好，存成 16-bit WAV。
解码器不导入 PAM 和分配模块（测试会在新进程里检查 `sys.modules`，还会检查源代码的 import），因为解码只需要“每个频带用了几比特”，而这已经写在码流里了。
测试里先编码一段临时 WAV（随机文件名、改过音量），然后删掉它，再在全新进程里解码，证明解码器完全不依赖原始音频；真正的 audio_in 文件不会被动。
注意：全频带 SNR 会被 17 kHz 以上的频带“卡住”——那里的听阈超过 100 dB SPL，PAM 认为听不到，所以即使 320 kb/s 也不给比特；看 16 kHz 以下的 SNR 才能看出高码率的提升。

---

## scripts/ — 报告和画图脚本

`report_reconstruction.py`：不量化时跑 MDCT → IMDCT，把各种测试信号的最大误差、RMS 误差、SNR 写进 `results/reconstruction.md`。
`plot_masking.py`：画某一帧的输入频谱、听阈和全局掩蔽曲线（对数频率轴，dB SPL），标题写帧号和帧中心时间，图存到 `figures/`。
`run_rates.py`：在新进程里调用 encode.py 和 decode.py 跑几个码率，打印实际码率、文件大小、压缩比、全频带 SNR 和 16 kHz 以下 SNR，并从 .bin 里读出每个频带的平均比特数画图。
画图和批处理脚本遇到 castanets 会打印警告，提醒它是留出的测试素材。
`plot_pam_compare.py`：同一帧上画两个 PAM 的掩蔽曲线和每频带比特数；两个模型用同样的比特预算，所以差别只来自 PAM（它拒绝用 castanets）。

---

## PAM 冻结记录

PAM 在 2026-11-15 冻结于 commit `3804525`（git 标签 `pam-freeze`），之后才第一次在 castanets 上运行。
冻结前没有调任何参数：7 dB、两个偏移量和邻域距离都直接取自 MPEG-1 Model 1。

---

## scripts/run_all.py 和 scripts/metrics.py — 全部对比

`run_all.py` 跑 2 个模型 × 3 段音频 × 6 个码率，每次编码和解码都是独立进程；没有 `pam-freeze` 标签就拒绝运行（因为里面有 castanets）。
对照组（ffmpeg 原生 AAC、libopus，64/96/128 kb/s）只用来比较，不属于我的编解码器；解码后用互相关找延迟并去掉（实测 ffmpeg 已经处理了编码器延迟，找到的延迟都是 0），音量不动。
检查三件事：长度一致、对齐（互相关延迟 = 0）、没有加增益；“增益”用 ⟨x,y⟩/⟨y,y⟩ 估计，因为低码率时编码器把一些系数置零，RMS 电平本来就会下降 0.5–1 dB，那不是增益，不能用 RMS 来判断有没有归一化。
指标：SNR、分段 SNR（1024 样本一段，限制在 [−10, 35] dB）、对数谱距离（2048 点 Hann，低于 16-bit 噪声电平的部分截掉）、16 kHz 以下 SNR；ViSQOL 由 `visqol_eval.m` 在 MATLAB 里算。
castanets 在 128/160 kb/s 有 1 个样本削波（原始峰值 −0.33 dBFS，量化噪声叠在最强的一下敲击上），按规则不做归一化，只在表里报告。

---

## scripts/add_visqol.py 和 scripts/compare_pams.py — 加入 ViSQOL，比较两个 PAM

`add_visqol.py` 把 MATLAB 算出的 `results/visqol.csv` 合并进 `results.csv` 和 `results.md`（多一列 ViSQOL），然后调用 `compare_pams.py` 和 `plot_rate_quality.py`。
合并前先检查：两个表的文件一一对应、每个分数都在 1–5 之间、`visqol.csv` 比所有解码 WAV 都新（防止用到旧结果）。
`compare_pams.py` 计算“改进版 − 基础版”的各项差值；ViSQOL 差距小于 0.1 标为“差别很小，可能不明显”；并用代码按 `hypothesis.md` 里事先写好的规则逐条判断。
它还从 `.bin` 的分配码里统计比特去了哪个频段，并按频段算 LSD、按安静/响亮两半算分段 SNR，用来解释 SNR 和 ViSQOL 为什么不一致。
这些脚本只读结果，只调用 PAM 读出 SMR，不修改 PAM；`run_all.py` 现在把冻结 commit 和 ffmpeg 版本写进 `results/run_info.json`。

---

## ViSQOL 结果和结论（2026-11-15，PAM 冻结之后）

结论：改进版 PAM **没有**让编解码器变好；按 ViSQOL，低码率（32–64 kb/s）变差，96–160 kb/s 基本一样。`hypothesis.md` 里的三条规则（第 2、3、4 点）都不成立；第 4 点很接近（castanets 6 个码率里 5 个差别 < 0.1，只有 48 kb/s 是 −0.193）。
- speech：32 kb/s 变差（−0.144），其余码率差别很小（< 0.1）。SNR 在每个码率都高约 1 dB，所以 32 kb/s 是“方向相反”。
- harpsichord：32/48/64 kb/s 都变差（−0.111 / −0.320 / −0.143），96 kb/s 以上没有变化。SNR 几乎不变，分段 SNR 和 LSD 与 ViSQOL 一致（都变差）。
- castanets（留出素材）：48 kb/s 变差（−0.193），其余差别很小。
原因（有数据支持，但没有经过听音测试）：总比特数相同，改进版只是把比特往低频挪（speech 挪到 0–2 kHz，另外两段挪到 2–5 kHz），代价是 10–16 kHz 的比特变少、频带变窄（harpsichord 48 kb/s：11.2 → 9.0 kHz），那里的 LSD 变差 1.8–2.5 dB；harpsichord 的安静段落也明显变差（分段 SNR −3.8 到 −4.4 dB）。
SNR 按能量加权，而 89–91% 的能量在 2 kHz 以下，所以看不到高频和安静部分的损失；ViSQOL 比较的是时频图案，LSD 对每个频率一视同仁，所以它们俩一致。详见 `results/conclusion.md` 和 `results/pam_comparison.md`。

---

## abx/index.html、scripts/make_abx.py 和 scripts/abx_summary.py — ABX 听音测试（2026-11-15）

ABX 测试：每题听 A、B、X，A 和 B 是基础版和改进版（不显示哪个是哪个），X 随机等于其中一个，判断 X = A 还是 X = B。
测试三组 ViSQOL 差别最明显的情况：speech 32 kb/s、harpsichord 48 kb/s、castanets 48 kb/s，每组 10 题；三组顺序随机，每组内 A/B 随机分配后不变，X 每题随机（用浏览器的 `crypto` 随机数）。
`make_abx.py` 从 `results.csv` 的 test_wav 列找到 ViSQOL 打过分的同一批 WAV，把原始 16-bit 样本用 base64 写进 `abx/audio.js`（约 8 MB，不进 git），因为直接从硬盘打开的网页不能用 JavaScript 读别的文件，但可以加载 `<script>`；文件的 SHA-256 也写进去，之后能检查文件有没有变。
页面做完后显示每组正确数和单侧精确二项检验 p 值，并能下载 JSON；JSON 放到 `results/abx/`，再运行 `abx_summary.py`：它重新数一遍正确数、用 scipy 重新算 p 值、检查 WAV 有没有变，写出 `results/abx.md`。
**判断规则（测试前写好）：** p < 0.05 认为“能听出差别”，每组 10 题至少答对 9 题；用 Bonferroni 校正（0.05/3）也还是 9 题，所以结论不变。“没有证据”不等于“没有差别”。注意：speech 32 kb/s 改进版比基础版响 0.32 dB（输出不做归一化），这可能成为听辨线索，报告里要写明。

---

## ABX 听音测试结果（2026-11-15）

一个听者（我自己），戴 Audio-Technica ATH-M50X 耳机，按事先写好的规则做了 30 题，结果文件是 `results/abx/abx_20261115-2313.json`。
speech 32 kb/s 答对 2/10（p = 0.989），castanets 48 kb/s 5/10（p = 0.623），harpsichord 48 kb/s 7/10（p = 0.172），三组都没有达到 9/10，所以结论都是“没有证据表明能听出差别”。
也就是说，ViSQOL 显示的下降（0.14–0.32）在这次测试里听不出来；这不说明 ViSQOL 错了，只说明差别不大，而且 10 题只能发现很容易听出的差别。
测试后看到的几点（不属于事先的规则，只作为观察）：harpsichord 的 ViSQOL 下降最大，答对也最多；speech 只对 2 题，主要是习惯选 A，像是在猜；speech 的 0.32 dB 音量差没有帮上忙；我每题都听完整 10 秒，没有用循环。
`abx_summary.py` 重新数了正确数、用 scipy 重算了 p 值，并确认测试用的 WAV 没有变；结果写进了 `results/abx.md` 和 `results/conclusion.md`。

---

## docs/index.html 和 scripts/make_demo.py — 交互演示网页（2026-11-15）

演示网页可以选音源和码率，在原始、基础版、改进版、AAC 对照组之间无缝切换播放（同一位置接着播，5 ms 淡入淡出），拖动时间轴时显示当前帧的输入频谱、两条掩蔽曲线和每个频带的比特数。
`make_demo.py` 用和编码器完全相同的帧跑两个 PAM，得到每帧的频谱和掩蔽曲线；比特分配不是重新算的，而是直接从 `out/` 里真实的 `.bin` 文件读出分配码，所以网页显示的就是码流里的真实数字（我用 Python 核对过每帧总比特数）。
为了控制大小，1024 个 bin 在对数频率轴上合并成约 170 个点（频谱取最大值保留峰值，曲线取平均功率），dB 值按 0.5 dB 一级存成 1 个字节；每个音源的数据约 0.7 MB，放在 `docs/data/`，进 git，GitHub Pages 上也能看图。
音频（约 60 MB）写在 `docs/audio/`，不进 git，因为它来自 EBU SQAM 录音，不公开上传；没有音频时网页会提示，图仍然可以用。数据文件里不写时间戳，所以重新运行得到完全相同的文件。

---

## scripts/reproduce.py — 一条命令复现全部结果（2026-11-15）

`reproduce.py` 按顺序运行所有步骤：准备音频 → 测试 → MDCT 检查 → 单文件码率实验 → 掩蔽曲线图 → `run_all.py`（两个 PAM、3 个文件、6 个码率加对照组）→ MATLAB 里的 ViSQOL → `add_visqol.py` → ABX 汇总 → ABX 页面音频 → 演示网页数据 → submission 文件夹。
每一步都在单独的 Python 进程里运行，和手动运行一样；某一步失败就停下，并提示用 `--from 步骤名` 从这里继续。
ViSQOL 只能在 MATLAB 里算，脚本会在 `$MATLAB`、PATH 和 `/Applications` 里找 MATLAB，用 `-batch` 模式运行 `visqol_eval.m`；找不到就在这一步前停下，告诉用户手动运行后用 `--from add_visqol` 继续。
ABX 听音结果不能用命令“复现”，脚本只是从 `results/abx/*.json` 重新生成 `results/abx.md`。

---

## scripts/make_submission.py — 作业提交文件夹（2026-11-15）

按作业的四项要求整理 `submission/`：1 音频输出（输入、两个 PAM 所有码率的 `.bin` 和解码 WAV、对照组，附表格写明实际码率和 ViSQOL）、2 掩蔽曲线图、3 评估报告（`report.md` 和它引用的图和表）、4 可复现代码。
每次运行都先删掉旧文件夹再重新复制，所以内容总是和项目一致；它只复制已有文件，不重新计算任何结果。
`submission/` 不进 git，因为里面有 EBU 音频，而且其他内容在仓库里都已经有了。
castanets 是留出素材，`plot_pam_compare.py` 不允许用它画 PAM 对比图，所以掩蔽曲线图只用 harpsichord 和 speech（都取第 94 帧，t = 2.0 s）；castanets 的曲线可以在演示网页里看。

---

## report.md 和 README.md — 报告和项目说明（2026-11-15）

`report.md` 是短论文格式的最终报告（简单英文）：引言、编解码器设计、基础版 PAM（包括全局掩蔽曲线怎么变成每个频带允许的噪声：频带内曲线最低点 × 频带宽度，再和信号功率相除得到 SMR）、改进和假设、实验、结果、听感记录、码率偏差、局限、未来工作和结论。
报告里的数字都来自 `results/` 里的表格；主要发现（改进版没有达到假设，低码率按 ViSQOL 变差）放在摘要和第 6.2 节，没有淡化；原因用 `pam_comparison.md` 的“比特去了哪里”和 `pam_difference.png` 解释，并注明哪些只是“可能的原因”。
“听感记录”一节留了 18 行空表（3 个音源 × 64/96/128 × 2 个模型），由我之后填写。
新算的一个事实：附加信息（文件头、分配码、比例因子）在 32 kb/s 时约占文件的 44%，这也是两个 PAM 都远低于对照组的一个原因，写进了“码率偏差”和“未来工作”。
README 重新整理成：项目介绍、mermaid 系统框图、安装、一条命令复现、结果图、演示网页和音频说明（EBU SQAM 第 27、40、49 轨，原始音频和由它生成的音频都不进 git）。

---

## scripts/plot_report_figures.py — 报告和作品集用的三张图（2026-11-15）

`reconstruction_proof.png`：harpsichord 不量化时 MDCT → IMDCT 的还原。完整文件开头 0.57 秒和 9.37 秒以后都是纯静音，那里误差正好是 0，看不出边界处理，所以截取 1.0–8.5 秒（长度 359999，不是 1024 的倍数，结尾补零也被测到）；最大误差 7.0e-15，比 16-bit 的一个台阶小约 10 个数量级。
`spectrogram_compare.png`：harpsichord 48 kb/s 的原始 / 基础版 / 改进版频谱图，同一色标、0–24 kHz，用虚线框标出 10–16 kHz；框里 0 比特的“频带-帧”比例是从 `.bin` 的分配码直接数出来的（基础版 90.8%，改进版 95.3%），箭头指向改进版比基础版多出最多 0 比特频带的那一帧。
`system_diagram.png`：编码器和解码器的框图，PAM 用橙色框标出“唯一不同的部分”，并写明解码器只读 `.bin`。报告里用它代替 mermaid 图（打印时 mermaid 显示不出来），README 保留 mermaid 作为文字版。
颜色、字体和其他图一致（蓝 = 原始/基础版，橙 = 还原/改进版），频谱图只用一个色相（浅 = 安静，深 = 响），200 dpi 适合打印；`reproduce.py` 新增 `report_figs` 一步。

---

## 公开发布（2026-11-15）

决定公开解码后的音频：演示网页用的 `docs/audio/<音源>_<码率>k.js`（我的编解码器两个 PAM 的输出和 AAC 对照组）进 git；原始录音和由它截出来的片段（`audio_raw/`、`audio_in/`、`docs/audio/*_original.js`）都不公开，`.gitignore` 里分开写清楚。
公开的网页上“Original”按钮会自动变灰并写“not published (EBU recording)”，其他三个版本照常无缝切换；本地运行 `make_demo.py` 后原始片段也能听。
网页页脚和 README 加了音频出处说明：“Audio excerpts from EBU SQAM (Tech 3253), used for non-commercial research and evaluation only. If you are the rights holder and want these removed, please contact me.”
推送前检查：被跟踪的文件里没有 wav/bin/m4a/opus 等音频，没有原始片段，最大的文件约 3.8 MB；全部历史里没有电脑路径和邮箱字符串。
2026-11-16 推送到公开仓库 https://github.com/hhhjinglan-A/aac-codec（main 和 `pam-freeze` 标签），GitHub Pages 从 `main` 的 `docs/` 发布：https://hhhjinglan-a.github.io/aac-codec/ ；我在浏览器里打开线上网页检查过：数据能加载，三个解码版本能播放和无缝切换，Original 按钮变灰，页脚有出处说明。

---

## 改提交邮箱和新旧提交编号对照（2026-11-16）

公开仓库之前，把全部 22 个提交的作者和提交者邮箱从 163 邮箱改成了 GitHub 的 noreply 邮箱（`git filter-branch --env-filter`，只改邮箱）；以后的提交只在本项目里用这个邮箱（`git config --local`），电脑的全局设置没有改。
提交编号是根据内容、时间、作者等算出来的，邮箱一变，编号就全部变了；但我逐个核对过：每个提交的文件（tree）、作者时间、提交时间、名字和提交说明都和原来完全一样。
`pam-freeze` 是带注释的标签，也重新建在新的冻结提交 `3804525` 上，标签时间保留原来的 2026-11-15 03:38:35（-0500）；新冻结提交里的 `pam_baseline.py`、`pam_improved.py` 和 `hypothesis.md` 与原来逐字节相同，时间比第一个结果提交早 6 分钟，假设提交更早。
改写前的完整历史打包备份在本机（git bundle），没有推送。文件里引用旧编号 `eb4d7c6` 的地方都改成了新编号。

| # | 旧编号 | 新编号 | 作者时间（未变） | 提交说明 |
|---|---|---|---|---|
| 1 | `82e6bb1` | `c22d1be` | 2026-11-15 03:10 (-0500) | Add project rules, requirements and gitignore |
| 2 | `3179240` | `2044ad5` | 2026-11-15 03:12 (-0500) | Add prepare_audio script, README and NOTES |
| 3 | `3687760` | `9df9697` | 2026-11-15 03:20 (-0500) | Add MDCT with sine window and TDAC, tests and reconstruction report |
| 4 | `d0ce50c` | `bc8686c` | 2026-11-15 03:20 (-0500) | Add AAC 48 kHz scalefactor band table with Bark values |
| 5 | `3e71d2d` | `79af26b` | 2026-11-15 03:22 (-0500) | Add baseline PAM (Terhardt ATH, Schroeder spreading, noise offset) and masking plot |
| 6 | `8098ede` | `f05599d` | 2026-11-15 03:23 (-0500) | Add 1.5 dB scalefactors and midtread uniform quantizer |
| 7 | `6ea92fb` | `f2fe368` | 2026-11-15 03:24 (-0500) | Add greedy NMR bit allocation and bit reservoir |
| 8 | `e9920b9` | `0592862` | 2026-11-15 03:25 (-0500) | Add BitWriter/BitReader, file header and frame format |
| 9 | `4606a13` | `41e565d` | 2026-11-15 03:28 (-0500) | Add encode.py and decode.py with end-to-end tests |
| 10 | `9d011a5` | `f37a152` | 2026-11-15 03:30 (-0500) | Add run_rates script, harpsichord rate results and bits-per-band plot |
| 11 | `5b7259e` | `46b2a71` | 2026-11-15 03:37 (-0500) | Add improved PAM (Model 1 tonal/noise maskers) and write the hypothesis（假设） |
| 12 | `eb4d7c6` | `3804525` | 2026-11-15 03:38 (-0500) | Add PAM comparison plot (harpsichord frame 94)（pam-freeze） |
| 13 | `53b1010` | `ed35463` | 2026-11-15 03:44 (-0500) | Add quality metrics: SNR, segmental SNR, LSD, alignment and gain check |
| 14 | `b444807` | `730a33c` | 2026-11-15 03:44 (-0500) | Add run_all comparison with AAC/Opus anchors, ViSQOL script and rate-quality plots |
| 15 | `4b732a8` | `8989f79` | 2026-11-15 13:21 (-0500) | Add ViSQOL results and compare the two PAMs against the hypothesis rules |
| 16 | `d5336a8` | `5ae043e` | 2026-11-15 14:52 (-0500) | Add ABX listening test page and scripts to summarize its results |
| 17 | `5f19d6b` | `cbc0315` | 2026-11-15 23:17 (-0500) | Add ABX listening test result and merge it into the conclusion |
| 18 | `4d04eb8` | `73536c1` | 2026-11-15 23:32 (-0500) | Add demo page, one-command reproduce script and submission builder |
| 19 | `22a6fe4` | `154b734` | 2026-11-15 23:37 (-0500) | Add report.md and rewrite README with diagram, reproduce command and audio notes |
| 20 | `f7d5880` | `b086295` | 2026-11-15 23:39 (-0500) | Explain why audio_raw is ignored and fix a figure description |
| 21 | `37f9c33` | `f03777e` | 2026-11-15 23:48 (-0500) | Add reconstruction, spectrogram and system diagram figures to report and README |
| 22 | `dee4df8` | `dfa3e73` | 2026-11-15 23:50 (-0500) | Publish decoded demo audio with EBU SQAM attribution; keep originals local |

---

## 听感记录、AI 使用说明、Release 和提交压缩包（2026-11-26）

报告第 7 节扩展成 18 行的完整表：每个条件（3 个音源 × 64/96/128 kb/s × 2 个模型）都有文件字节数、实际码率、压缩比、ViSQOL、改进版相对基础版“变好/变差/没变”（按 ViSQOL 差 0.1 为界）、我的听感和局限（中位编码带宽、附加信息占比）；数字全部由脚本从结果文件生成，听感是我自己的记录（非盲听、一位听者、Audio-Technica ATH-M50X 耳机）。
表下的总结说明：64–128 kb/s 我听不出和原始的区别，也听不出两个模型的区别，和 ViSQOL（64 kb/s 差别 < 0.15，96/128 kb/s < 0.05）以及 ABX（30 题对 14 题）一致；32 kb/s 能听出沙沙声和发闷，是因为高频频带没有比特（32 kb/s 只编码到 6.2–8.2 kHz，64 kb/s 到 10.5–12.0 kHz），估计增益在所有码率都在 ±0.5 dB 以内，所以“变响”的感觉来自高频回来，不是音量变了。
报告新增第 12 节“Use of AI”，写明 AI 做了什么、我做了和检查了什么。
`scripts/make_release.py` 把 64/96/128 kb/s 两个模型的 `.bin` 和解码 WAV（36 个文件）加一个说明表打成 zip，不含 EBU 原始音频和对照组，上传到 GitHub Release v1.0，README 里有下载链接；`make_submission.py --zip` 可以把 submission/ 打成一个压缩包。

---

## scripts/make_pdf.py — 给老师的 PDF 报告（2026-11-26）

交给老师的版本是“PDF + zip”：PDF 第一页是封面，写明三个在线链接（代码、演示网页、Release）、三句话总结，以及一张“作业要求 → 在报告哪一节 / 哪张图表 / zip 哪个文件夹”的对照表，老师一眼就能看到每项要求在哪里；后面是完整的 report.md。
做法：用 GitHub 的 Markdown 渲染（README 模式，表格正常、段落不乱断行）把封面和报告转成网页，加上打印样式（A4、页码、10 列以上的宽表自动缩小字号），再用本机 Chrome 无头模式打印成 PDF（用临时的浏览器配置，不影响平时用的 Chrome）。
图片外面的本地链接会被去掉、相对链接改成 GitHub 地址，所以 PDF 里没有电脑路径；脚本还会检查封面里提到的每个“Section / Figure / Table 编号”在报告里真的存在。
PDF 只给老师，不进 git（`pdf/` 在 `.gitignore` 里）；`make_submission.py` 只放一份 PDF，在 zip 的最上层（`report.pdf`，老师一打开就能看到），`3_evaluation_report/` 里放图和完整表格，Markdown 原文在 `4_code/` 里；zip 不含 macOS 的 `.DS_Store` 和 `__MACOSX`，最上层文件夹名和 zip 文件名一致。GitHub 仓库是给以后找工作展示用的版本。

---

## 待完成

- 如果以后再改 PAM，那是看过 castanets 结果之后的修改，需要在报告里写明，并且最好换一段新的留出素材。
