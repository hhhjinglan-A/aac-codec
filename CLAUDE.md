# CLAUDE.md — 项目规则

本项目是课程作业 + 作品集：用 Python 从零实现一个 **AAC 风格的感知音频编解码器**，并比较两个心理声学模型（PAM）：基础版 `pam_baseline.py` 和改进版 `pam_improved.py`。

本文件中的规则优先于任何默认做法。“固定规格”一节的内容**不能修改**；如果某个需求和它冲突，先停下来问用户。

---

## 1. 固定规格（不能改）

### 信号与变换
- 编码器输入：**48 kHz、单声道**。
- MDCT：窗长 **2048**，每帧 **1024** 个系数，hop **1024**（50% 重叠）。
- 窗函数：**正弦窗** `w[n] = sin(π (n + 0.5) / 2048)`，满足 Princen–Bradley 条件，保证 **TDAC** 混叠抵消。
- 必须是正确的 TDAC 重叠相加：不量化时，编码 → 解码必须近乎完美重建（误差在浮点精度级别）。
- 只用长窗（规格固定 2048），不做窗切换（block switching）。

### 不能用现成编码器
- 编码时**不能调用任何现成的音频编码器**（ffmpeg、libfaac、fdk-aac、lame 等都不行，也不能用 subprocess 去调）。
- 只能用 **numpy / scipy / soundfile / matplotlib**。`soundfile` 只用来读写 WAV。
- 量化、比特分配、码流打包和解码**全部自己写**。
- `pytest` 只用于 `tests/`，不能进入编解码代码。
- **唯一的例外：对照组（anchor）。** `scripts/run_all.py` 可以调用 ffmpeg（原生 AAC、libopus）生成对照组，只用来比较，不属于我的编解码器。`src/codec/`、`encode.py`、`decode.py` 里绝不能出现 ffmpeg 或 subprocess（`tests/test_codec.py` 会检查）。

### 解码器独立性
- 解码器**只能读 `.bin` 文件**。
- 不能读原始音频，不能读编码器的任何变量、缓存、中间文件或 pickle。
- 必须能在**全新的 Python 进程**中运行（`python decode.py in.bin out.wav`）。
- 解码需要的所有信息（采样率、样本数、帧数、比例因子、量化值等）都必须写在 `.bin` 里。
- 编码器和解码器**可以共用代码**（如 `mdct.py`、`bands.py`、`bitstream.py`），但不能共用**数据或状态**。
- 解码输出的长度必须和输入完全一样，并且时间对齐（没有延迟），这样才能直接算误差。

### 码率计算
- 未压缩参考：48 kHz × 16 bit × 1 声道 = **768 kb/s**。
- 实际码率 = `.bin 文件总字节数 × 8 / 音频时长（秒）`，时长 = 样本数 / 48000。
- 必须包含**文件头、附加信息（side info）和填充（padding）**。不能只算“有效载荷”。
- 用 `os.path.getsize()` 读真实文件大小来算，不能用估算值。

### 公平比较两个 PAM
- 比较 `pam_baseline` 和 `pam_improved` 时，**除了 PAM 本身，其他所有部分必须完全一样**：
  频带划分（`bands.py`）、量化器（`quantize.py`）、比特分配（`allocation.py`）、码流格式（`bitstream.py`）、MDCT（`mdct.py`）。
- PAM 的唯一输出是“每个频带允许的噪声（掩蔽阈值）”，两个 PAM 的输出接口必须完全相同。
- 解码器不需要知道用的是哪个 PAM。如果在文件头记录 PAM 编号，两个版本都要有这个字段，长度相同。
- 比较时用相同的目标码率、相同的输入素材。

---

## 2. 测试素材

| 文件 | 用途 |
|---|---|
| `audio_in/speech.wav` | 开发素材：可以用来调 PAM |
| `audio_in/harpsichord.wav` | 开发素材：可以用来调 PAM |
| `audio_in/castanets.wav` | **留出的最终测试素材** |

- **castanets 是留出的最终测试素材。调 PAM 时不能用它来做任何决定**：不能用它调参数、选阈值、选版本，也不能“看一眼结果再改”。
- 只有在 PAM 设计**冻结**之后才在 castanets 上运行。冻结时在 git 里打标签（如 `pam-freeze`），并在 NOTES.md 里写下冻结的 commit。
- 冻结后如果因为 castanets 的结果又改了 PAM，必须在报告里明确写出来。

### 文件夹
- `audio_raw/`：原始文件（44.1 kHz、立体声、16-bit）。**只读，永远不要修改。**
- `audio_in/`：由 `scripts/prepare_audio.py` 生成。48 kHz、单声道、16-bit PCM，每段**正好 480000 个样本**（10 秒）。
- `audio_out/`：单独实验的编解码输出（`.bin` 和解码后的 `.wav`）。
- `out/`：`scripts/run_all.py` 的全部输出（我的编解码器 + 对照组），文件名 `{source}_{model}_{target}k_actual{actual:.1f}k.*`。
- PAM 已冻结：git 标签 `pam-freeze` = commit `3804525`（2026-11-16 改提交邮箱前是 `eb4d7c6`，内容和时间都没变，对照表见 NOTES.md）。之后如果再改 `pam_*.py`，`run_all.py` 会警告，报告里必须写明。
- 音频和 `.bin` 文件不提交到 git（见 `.gitignore`），都可以用脚本重新生成。

---

## 3. 代码结构

```
src/codec/
    constants.py       # 全局常量（48000、2048、1024、比特数等）
    __init__.py        # 必须保持为空：不能间接导入 PAM 或 allocation
    mdct.py            # MDCT / IMDCT，正弦窗，TDAC
    bands.py           # 频带划分（类似 scale factor bands）
    pam_baseline.py    # 基础版心理声学模型
    pam_improved.py    # 改进版心理声学模型
    quantize.py        # 量化和反量化
    allocation.py      # 比特分配
    bitstream.py       # 码流读写（文件头、附加信息、数据）
encode.py              # 命令行：wav -> .bin
decode.py              # 命令行：.bin -> wav（只读 .bin）
scripts/               # 批处理和画图脚本
tests/                 # pytest 测试
results/               # 报告用的表格（.md，提交到 git）
figures/               # 报告用的图（.png，提交到 git）
pyproject.toml         # 只放 pytest 设置（pythonpath = src 和 .）
```

- 两个 PAM 模块都要提供 `MODEL_ID`、`analyze(frame) -> PamResult`（`PamResult` 定义在 `pam_baseline.py`，改进版必须返回同一个类型）。
- 编码器只用 `PamResult.smr_db`（49 个频带）。

---

## 4. 代码规范

- **代码注释和 README 用简单英文（IELTS 5 水平）**：短句子、常用词、一句话说一件事；专业词第一次出现时用一句话解释。
- **NOTES.md 用简单中文**：每个模块写 3–5 句，说明“它在做什么”和“为什么这样做”。
- **每完成一个模块都要更新 NOTES.md。**
- 函数要有简短的 docstring，说明输入、输出的形状和单位。
- 不写“魔法数字”：48000、2048、1024 等常量集中定义，统一引用。
- 每个 `src/codec/` 模块都要有对应的 pytest 测试（至少：形状正确、可逆的部分能重建）。

---

## 5. 环境

- 使用虚拟环境 `.venv`（Python 3.13）。所有命令都用 `.venv/bin/python` 运行。
- 依赖写在 `requirements.txt`，版本固定。新加依赖前先确认它在允许的列表里。

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest
```

---

## 6. Git 与工作流程

- 用 git 管理，**每完成一步就 commit 一次**。commit 信息用简单英文，说明做了什么。
- 每个模块的顺序：写代码 → 写测试 → 跑测试通过 → 更新 NOTES.md（和需要时的 README）→ commit。
- 不要提交 `.venv/`、音频文件、`.bin` 文件。
