# 🎲 True Random Number Generator (TRNG)

A multi-source entropy harvesting desktop application written in Python for experimental True Random Number Generation (TRNG) research and prototyping.

The application captures entropy from real-world physical phenomena using:
- live camera devices
- live microphone devices
- video streams
- audio streams
- timing jitter
- hardware ADC noise
- CMOS sensor noise

The collected entropy is continuously processed, whitened using cryptographic hashing, and used to generate random values within configurable ranges.

---

# 📌 Overview

Traditional pseudo-random number generators (PRNGs) are deterministic algorithms initialized from a seed value. Although suitable for many applications, PRNGs are not ideal for scenarios requiring entropy derived from nondeterministic physical processes.

This application implements a software-based entropy harvesting pipeline that extracts randomness from analog and environmental noise sources available on commodity hardware.

The project serves as:
- an experimental TRNG platform
- an educational entropy analysis framework
- a rapid prototyping environment for entropy extraction methodologies
- a research-oriented random number generation tool

---

# 🧠 Entropy Sources

## 📷 Camera Channels

Camera channels extract entropy from:
- CMOS sensor thermal noise
- shot noise
- amplifier noise
- frame timing jitter
- environmental motion
- analog signal instability

### Methodology

For each captured frame:

1. Frame converted to grayscale
2. Difference computed against previous frame
3. Least Significant Bits (LSB) extracted
4. Histogram statistics collected
5. Timing jitter injected
6. SHA-256 whitening applied

### Extraction Pipeline

```text
Frame
→ Grayscale conversion
→ Frame differencing
→ LSB extraction
→ Bit packing
→ Histogram extraction
→ SHA-256 whitening
→ Entropy pool
```

---

## 🎙️ Microphone Channels

Microphone channels extract entropy from:
- ADC quantization noise
- thermal noise
- electromagnetic interference
- ambient acoustic fluctuations
- hardware sampling instability

### Methodology

For each audio callback:

1. Audio samples converted to int16
2. Delta values computed between samples
3. Least Significant Bits extracted
4. Timing jitter added
5. SHA-256 whitening applied

### Extraction Pipeline

```text
Audio samples
→ int16 conversion
→ Delta calculation
→ LSB extraction
→ Bit packing
→ Timing jitter injection
→ SHA-256 whitening
→ Entropy pool
```

---

## 🎞️ Video File Channels

Video files are supported primarily for:
- testing
- benchmarking
- entropy pipeline validation

Although deterministic by nature, externally recorded analog/noisy footage may still contain measurable entropy components.

### Important

Video file channels should not be considered cryptographically secure entropy sources unless the source material itself originates from nondeterministic physical phenomena.

---

## 🎵 Audio File Channels

Audio file channels function similarly to video files and are mainly intended for:
- testing
- experimentation
- pipeline verification

Deterministic digital recordings are not considered strong entropy sources.

---

# 🔒 Entropy Pool Architecture

All entropy sources contribute to a shared global entropy pool.

Each contribution is mixed with:
- source metadata
- nanosecond timing jitter
- cryptographic hashing

### Pool Injection

```text
Raw entropy
+ timing jitter
+ source identifier
→ SHA-256
→ Shared entropy pool
```

### Pool Compression

To prevent entropy pool inflation and reduce structural bias:

```text
SHA-512(pool)
+ recent entropy tail
→ new entropy pool
```

---

# 🎲 Random Number Generation

When a TRNG value is requested:

1. Entropy pool sampled
2. Generation counter injected
3. Timing jitter injected
4. SHA-512 whitening performed
5. 64-bit output extracted
6. Value normalized
7. Range scaling applied
8. Output formatted

### Generation Pipeline

```text
Entropy pool
→ SHA-512 whitening
→ 64-bit extraction
→ normalization
→ range scaling
→ formatted output
```

---

# 📊 Supported Output Formats

The application supports:
- Decimal
- Hexadecimal
- Binary

Floating-point output is fully supported.

---

# 🧪 Entropy Whitening

Raw physical entropy sources often contain:
- bias
- correlation
- periodicity
- deterministic components

To mitigate these effects, the application uses:
- SHA-256 for source whitening
- SHA-512 for final pool extraction

This process improves:
- statistical uniformity
- unpredictability
- entropy diffusion

---

# 🖥️ Features

## Source Management

- Multiple simultaneous camera channels
- Multiple simultaneous microphone channels
- Video file playback channels
- Audio file playback channels
- Individual channel lifecycle management

## Channel Controls

Each channel supports:
- start
- stop
- delete
- gain/volume adjustment
- looping playback (files)

## UI Features

- dark modern interface
- stylized controls
- entropy statistics
- dynamic camera availability management
- clipboard integration
- scrollable channel management

---

# 📈 Entropy Monitoring

The application tracks:
- current entropy pool size
- total entropy collected

Displayed values provide approximate internal entropy activity metrics.

---

# ⚠️ Security Notice

This project is intended for:
- research
- experimentation
- education
- prototyping

Although the application uses legitimate entropy harvesting techniques and cryptographic whitening, it has not undergone:
- formal cryptographic validation
- NIST certification
- entropy estimation certification
- independent security auditing

The generated values should not currently be considered suitable for:
- production cryptography
- key generation
- secure token generation
- military/security-critical systems

without additional validation and testing.

---

# 🚀 Recommended Physical Configurations

## Strong Entropy Configuration

### Camera
- covered webcam
- high gain
- low light environment
- high frame rate

### Microphone
- maximum gain
- quiet room
- no DSP/noise suppression

### Combined Sources
- multiple cameras
- multiple microphones
- environmental analog noise

---

# 🧰 Technologies Used

- Python
- PySide6
- OpenCV
- NumPy
- sounddevice
- VLC
- hashlib

---

# 📦 Installation

## Create virtual environment

```bash
python -m venv venv
```

## Activate environment

### Windows

```bash
venv\Scripts\activate
```

### Linux/macOS

```bash
source venv/bin/activate
```

## Install dependencies

```bash
pip install PySide6 opencv-python numpy sounddevice python-vlc
```

---

# ▶️ Running

```bash
python -u trng.py
```

---

# 🔬 Future Research Directions

Potential future extensions include:
- NIST SP800-22 statistical testing
- entropy estimation metrics
- hardware RNG integration
- GPU-accelerated entropy analysis
- spectral noise analysis
- FFT-based entropy extraction
- entropy quality visualization
- distributed entropy pooling
- live randomness test suite
- cryptographic key derivation module

---

# 📄 License

This project is intended for research and educational purposes.
