const POS = 0.0001;

export const DISTRIBUTIONS = [
  {
    code: "Normal",
    label: "Chuẩn (Normal)",
    support: "Số thực",
    params: [
      { name: "mu", label: "Trung bình (mu)", min: null, max: null, default: 0 },
      { name: "sigma", label: "Độ lệch chuẩn (sigma)", min: POS, max: 100, default: 1 },
    ],
  },
  {
    code: "HalfNormal",
    label: "Nửa chuẩn (HalfNormal)",
    support: "Số dương",
    params: [{ name: "sigma", label: "Độ lệch chuẩn (sigma)", min: POS, max: 100, default: 1 }],
  },
  {
    code: "LogNormal",
    label: "Log-chuẩn (LogNormal)",
    support: "Số dương",
    params: [
      { name: "mu", label: "Trung bình của log (mu)", min: -10, max: 10, default: 0 },
      { name: "sigma", label: "Độ lệch chuẩn của log (sigma)", min: POS, max: 5, default: 1 },
    ],
  },
  {
    code: "Beta",
    label: "Beta",
    support: "Khoảng (0, 1)",
    params: [
      { name: "alpha", label: "alpha", min: POS, max: 1000, default: 2 },
      { name: "beta", label: "beta", min: POS, max: 1000, default: 2 },
    ],
  },
  {
    code: "Gamma",
    label: "Gamma",
    support: "Số dương",
    params: [
      { name: "alpha", label: "alpha (hình dạng)", min: POS, max: 1000, default: 2 },
      { name: "beta", label: "beta (tốc độ)", min: POS, max: 1000, default: 1 },
    ],
  },
];

const LANCZOS = [
  676.5203681218851, -1259.1392167224028, 771.3234287776531, -176.6150291621406,
  12.507343278686905, -0.13857109526572012, 9.984369578019572e-6, 1.5056327351493116e-7,
];

function lgamma(z) {
  if (z < 0.5) return Math.log(Math.PI / Math.abs(Math.sin(Math.PI * z))) - lgamma(1 - z);
  const zz = z - 1;
  let a = 0.9999999999998099;
  const t = zz + 7.5;
  LANCZOS.forEach((c, i) => { a += c / (zz + i + 1); });
  return 0.5 * Math.log(2 * Math.PI) + (zz + 0.5) * Math.log(t) - t + Math.log(a);
}

const LOG_SQRT_2PI = 0.5 * Math.log(2 * Math.PI);

const SPEC = {
  Normal: {
    logpdf: (x, { mu, sigma }) => -LOG_SQRT_2PI - Math.log(sigma) - ((x - mu) ** 2) / (2 * sigma ** 2),
    range: ({ mu, sigma }) => [mu - 4 * sigma, mu + 4 * sigma],
    mean: ({ mu }) => mu,
  },
  HalfNormal: {
    logpdf: (x, { sigma }) => (x < 0 ? -Infinity : Math.log(2) - LOG_SQRT_2PI - Math.log(sigma) - (x ** 2) / (2 * sigma ** 2)),
    range: ({ sigma }) => [0, 4 * sigma],
    mean: ({ sigma }) => sigma * Math.sqrt(2 / Math.PI),
  },
  LogNormal: {
    logpdf: (x, { mu, sigma }) => (x <= 0 ? -Infinity : -LOG_SQRT_2PI - Math.log(sigma * x) - ((Math.log(x) - mu) ** 2) / (2 * sigma ** 2)),
    range: ({ mu, sigma }) => [0, Math.exp(mu + 2.8 * sigma)],
    mean: ({ mu, sigma }) => Math.exp(mu + sigma ** 2 / 2),
  },
  Beta: {
    logpdf: (x, { alpha, beta }) => (x <= 0 || x >= 1 ? -Infinity
      : (alpha - 1) * Math.log(x) + (beta - 1) * Math.log(1 - x) + lgamma(alpha + beta) - lgamma(alpha) - lgamma(beta)),
    range: () => [0, 1],
    mean: ({ alpha, beta }) => alpha / (alpha + beta),
  },
  Gamma: {
    logpdf: (x, { alpha, beta }) => (x <= 0 ? -Infinity : alpha * Math.log(beta) - lgamma(alpha) + (alpha - 1) * Math.log(x) - beta * x),
    range: ({ alpha, beta }) => [0, alpha / beta + 5 * Math.sqrt(alpha) / beta],
    mean: ({ alpha, beta }) => alpha / beta,
  },
};

const GRID = 241;
const HDI_PROB = 0.94;

export function paramsError(distribution, params) {
  const dist = DISTRIBUTIONS.find((d) => d.code === distribution);
  if (!dist) return `Phân phối "${distribution}" không được hỗ trợ.`;
  for (const p of dist.params) {
    const v = params?.[p.name];
    if (typeof v !== "number" || !Number.isFinite(v)) return `Thiếu tham số ${p.name}.`;
    if (p.min != null && v < p.min) return `Tham số ${p.name} phải từ ${p.min} trở lên.`;
    if (p.max != null && v > p.max) return `Tham số ${p.name} không được lớn hơn ${p.max}.`;
  }
  return "";
}

function hdi(xs, cdf) {
  let best = [xs[0], xs[xs.length - 1]];
  let j = 0;
  for (let i = 0; i < xs.length; i += 1) {
    while (j < xs.length - 1 && cdf[j] - cdf[i] < HDI_PROB) j += 1;
    if (cdf[j] - cdf[i] < HDI_PROB) break;
    if (xs[j] - xs[i] < best[1] - best[0]) best = [xs[i], xs[j]];
  }
  return best;
}

export function densityOf(distribution, params) {
  const spec = SPEC[distribution];
  const [lo, hi] = spec.range(params);
  const xs = Array.from({ length: GRID }, (_, i) => lo + ((hi - lo) * i) / (GRID - 1));
  const dens = xs.map((x) => {
    const v = Math.exp(spec.logpdf(x, params));
    return Number.isFinite(v) ? v : 0;
  });
  const cdf = [0];
  for (let i = 1; i < xs.length; i += 1) cdf.push(cdf[i - 1] + ((dens[i] + dens[i - 1]) / 2) * (xs[i] - xs[i - 1]));
  const total = cdf[cdf.length - 1] || 1;
  const norm = cdf.map((c) => c / total);
  const median = xs[norm.findIndex((c) => c >= 0.5)] ?? xs[xs.length >> 1];
  const [hdiLow, hdiHigh] = hdi(xs, norm);
  const round = (v) => Math.round(v * 1e4) / 1e4;
  return {
    x: xs.map(round),
    density: dens.map(round),
    summary: { mean: round(spec.mean(params)), median: round(median), hdi_low: round(hdiLow), hdi_high: round(hdiHigh) },
  };
}
