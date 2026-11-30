import { FEATURE } from "./features";

function fft(re: Float64Array, im: Float64Array): void {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let length = 2; length <= n; length <<= 1) {
    const angle = (-2 * Math.PI) / length;
    const wr = Math.cos(angle);
    const wi = Math.sin(angle);
    for (let offset = 0; offset < n; offset += length) {
      let cr = 1;
      let ci = 0;
      for (let k = 0; k < length / 2; k++) {
        const a = offset + k;
        const b = a + length / 2;
        const tr = cr * re[b] - ci * im[b];
        const ti = cr * im[b] + ci * re[b];
        re[b] = re[a] - tr;
        im[b] = im[a] - ti;
        re[a] += tr;
        im[a] += ti;
        const next = cr * wr - ci * wi;
        ci = cr * wi + ci * wr;
        cr = next;
      }
    }
  }
}

export function computeFeatures(
  audio: Float32Array,
  sampleRate: number,
  mel: Float32Array,
  window: Float32Array,
): Float32Array {
  const { nFft, hopLength, nMels, eps, localMeanRadius, groupFrames, groupHop } = FEATURE;
  const signal =
    sampleRate === FEATURE.sampleRate
      ? audio
      : resample(audio, sampleRate, FEATURE.sampleRate);
  const pad = Math.floor(nFft / 2);
  const padded = new Float64Array(signal.length + 2 * pad);
  padded.set(signal, pad);
  const frames = Math.max(
    0,
    1 + Math.floor((padded.length - nFft) / hopLength),
  );
  const re = new Float64Array(nFft);
  const im = new Float64Array(nFft);
  const bins = nFft / 2 + 1;
  const power = new Float64Array(bins);
  const logMel: Float64Array[] = Array.from({ length: nMels }, () => new Float64Array(frames));

  for (let frame = 0; frame < frames; frame++) {
    const start = frame * hopLength;
    for (let i = 0; i < nFft; i++) {
      re[i] = (padded[start + i] ?? 0) * (window[i] ?? 0);
      im[i] = 0;
    }
    fft(re, im);
    for (let bin = 0; bin < bins; bin++) power[bin] = re[bin] ** 2 + im[bin] ** 2;
    for (let band = 0; band < nMels; band++) {
      let value = 0;
      const offset = band * bins;
      for (let bin = 0; bin < bins; bin++) value += mel[offset + bin] * power[bin];
      logMel[band][frame] = Math.log1p(value / eps);
    }
  }

  const normalized: Float64Array[] = logMel.map((band) => {
    const out = new Float64Array(band.length);
    const width = 2 * localMeanRadius + 1;
    for (let frame = 0; frame < band.length; frame++) {
      let sum = 0;
      for (let offset = -localMeanRadius; offset <= localMeanRadius; offset++) {
        const index = Math.min(band.length - 1, Math.max(0, frame + offset));
        sum += band[index];
      }
      out[frame] = band[frame] - sum / width;
    }
    return out;
  });

  const usable = Math.max(frames, groupFrames);
  const steps = Math.max(0, 1 + Math.floor((usable - groupFrames) / groupHop));
  const groups = new Float32Array(steps * 1 * nMels * groupFrames);
  for (let step = 0; step < steps; step++) {
    for (let band = 0; band < nMels; band++) {
      for (let frame = 0; frame < groupFrames; frame++) {
        const source = step * groupHop + frame;
        groups[((step * nMels + band) * groupFrames) + frame] =
          source < frames ? normalized[band][source] : 0;
      }
    }
  }
  return groups;
}

function resample(audio: Float32Array, from: number, to: number): Float32Array {
  if (audio.length === 0) return audio;
  const ratio = from / to;
  const length = Math.floor(audio.length / ratio);
  const out = new Float32Array(length);
  for (let i = 0; i < length; i++) {
    const position = i * ratio;
    const left = Math.floor(position);
    const right = Math.min(audio.length - 1, left + 1);
    const fraction = position - left;
    out[i] = audio[left] * (1 - fraction) + audio[right] * fraction;
  }
  return out;
}

/** Minimal multi-channel audio shape (subset of WebAudio AudioBuffer). */
export interface MultiChannelAudio {
  numberOfChannels: number;
  length: number;
  getChannelData(channel: number): Float32Array;
}

/**
 * Downmix all channels to mono by averaging per frame, matching
 * `make_browser_golden.py`'s `audio.mean(axis=1)`.
 */
export function downmixToMono(audio: MultiChannelAudio): Float32Array {
  const first = audio.getChannelData(0);
  const length = audio.length ?? first.length;
  const channels = Math.max(1, audio.numberOfChannels ?? 1);
  const mono = new Float32Array(length);
  for (let channel = 0; channel < channels; channel++) {
    const data = audio.getChannelData(channel);
    for (let index = 0; index < length; index++) mono[index] += data[index] ?? 0;
  }
  if (channels > 1) {
    for (let index = 0; index < length; index++) mono[index] /= channels;
  }
  return mono;
}
