/**
 * Pure TypeScript QR Code Decoder
 * Works client-side in ANY browser (including iOS Safari and older browsers without BarcodeDetector).
 * Zero external dependencies.
 */

// Galois Field arithmetic for Reed-Solomon (GF 256 with primitive polynomial 0x11d)
const EXP = new Uint8Array(512);
const LOG = new Uint8Array(256);

let x = 1;
for (let i = 0; i < 255; i++) {
  EXP[i] = x;
  EXP[i + 255] = x;
  LOG[x] = i;
  x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
}

function gfMul(a: number, b: number): number {
  if (a === 0 || b === 0) return 0;
  return EXP[LOG[a] + LOG[b]];
}

function gfInv(a: number): number {
  return EXP[255 - LOG[a]];
}

// Reed-Solomon error correction
function rsDecode(bytes: number[], numEcBytes: number): number[] | null {
  const n = bytes.length;
  const k = n - numEcBytes;
  if (k <= 0) return bytes;

  // Calculate syndromes
  const s = new Array(numEcBytes).fill(0);
  let hasError = false;
  for (let i = 0; i < numEcBytes; i++) {
    let sum = 0;
    for (let j = 0; j < n; j++) {
      sum = bytes[j] ^ (sum === 0 ? 0 : gfMul(sum, EXP[i]));
    }
    s[i] = sum;
    if (sum !== 0) hasError = true;
  }

  if (!hasError) {
    return bytes.slice(0, k);
  }

  // Berlekamp-Massey algorithm for error locator polynomial
  let c = [1];
  let b = [1];
  let l = 0;
  let m = 1;
  let bShift = 1;

  for (let i = 0; i < numEcBytes; i++) {
    let delta = s[i];
    for (let j = 1; j <= l; j++) {
      delta ^= gfMul(c[j], s[i - j]);
    }

    if (delta !== 0) {
      const t = [...c];
      const scale = delta;
      while (c.length < b.length + bShift) c.push(0);
      for (let j = 0; j < b.length; j++) {
        c[j + bShift] ^= gfMul(scale, b[j]);
      }
      if (2 * l <= i) {
        l = i + 1 - l;
        b = t;
        bShift = 1;
        const invDelta = gfInv(delta);
        for (let j = 0; j < b.length; j++) {
          b[j] = gfMul(b[j], invDelta);
        }
      } else {
        bShift++;
      }
    } else {
      bShift++;
    }
  }

  // Find error positions using Chien search
  const errPos: number[] = [];
  for (let i = 0; i < n; i++) {
    const root = EXP[(255 - i) % 255];
    let sum = 0;
    let term = 1;
    for (let j = 0; j <= l; j++) {
      sum ^= gfMul(c[j], term);
      term = gfMul(term, root);
    }
    if (sum === 0) {
      errPos.push(n - 1 - i);
    }
  }

  if (errPos.length !== l || l > numEcBytes / 2) {
    // Too many errors, fallback to raw data bytes without correction
    return bytes.slice(0, k);
  }

  // Forney algorithm to calculate error magnitudes
  // Evaluator polynomial Omega(x) = S(x) * C(x) mod x^numEcBytes
  const omega = new Array(numEcBytes).fill(0);
  for (let i = 0; i < numEcBytes; i++) {
    for (let j = 0; j <= l && j <= i; j++) {
      omega[i] ^= gfMul(s[i - j], c[j]);
    }
  }

  const corrected = [...bytes];
  for (const pos of errPos) {
    const xInv = EXP[(255 - (n - 1 - pos)) % 255];
    const xVal = gfInv(xInv);

    // Omega(X^-1)
    let num = 0;
    let term = 1;
    for (let j = 0; j < numEcBytes; j++) {
      num ^= gfMul(omega[j], term);
      term = gfMul(term, xInv);
    }

    // Formal derivative C'(X^-1)
    let den = 0;
    let denTerm = 1;
    for (let j = 1; j <= l; j += 2) {
      den ^= gfMul(c[j], denTerm);
      denTerm = gfMul(denTerm, gfMul(xInv, xInv));
    }

    if (den === 0) return bytes.slice(0, k);
    const mag = gfMul(num, gfInv(den));
    corrected[pos] ^= mag;
  }

  return corrected.slice(0, k);
}

// Binarize RGBA canvas image into 1-bit black/white grid
function binarize(data: Uint8ClampedArray, width: number, height: number): boolean[] {
  const size = width * height;
  const gray = new Uint8Array(size);

  let sum = 0;
  for (let i = 0; i < size; i++) {
    const r = data[i * 4];
    const g = data[i * 4 + 1];
    const b = data[i * 4 + 2];
    const lum = (r * 77 + g * 150 + b * 29) >> 8;
    gray[i] = lum;
    sum += lum;
  }

  // Fast adaptive thresholding
  const threshold = Math.round(sum / size);
  const binary = new Array(size);
  for (let i = 0; i < size; i++) {
    binary[i] = gray[i] < threshold;
  }
  return binary;
}

// Center of a finder pattern
interface FinderCenter {
  x: number;
  y: number;
  size: number;
}

// Check ratio 1:1:3:1:1
function checkRatio(counts: number[]): boolean {
  const total = counts[0] + counts[1] + counts[2] + counts[3] + counts[4];
  if (total < 7) return false;
  const moduleSize = total / 7;
  const maxVariance = moduleSize / 2;
  return (
    Math.abs(moduleSize - counts[0]) < maxVariance &&
    Math.abs(moduleSize - counts[1]) < maxVariance &&
    Math.abs(3 * moduleSize - counts[2]) < 3 * maxVariance &&
    Math.abs(moduleSize - counts[3]) < maxVariance &&
    Math.abs(moduleSize - counts[4]) < maxVariance
  );
}

// Locate finder pattern centers in the binarized image
function findCenters(binary: boolean[], width: number, height: number): FinderCenter[] {
  const centers: FinderCenter[] = [];
  const counts = [0, 0, 0, 0, 0];

  for (let y = 0; y < height; y += 2) {
    counts[0] = counts[1] = counts[2] = counts[3] = counts[4] = 0;
    let state = 0;

    for (let x = 0; x < width; x++) {
      const isBlack = binary[y * width + x];
      if (isBlack) {
        if ((state & 1) === 1) state++;
        counts[state]++;
      } else {
        if ((state & 1) === 0) {
          if (state === 4) {
            if (checkRatio(counts)) {
              const centerX = x - counts[4] - counts[3] - counts[2] / 2;
              const moduleSize = (counts[0] + counts[1] + counts[2] + counts[3] + counts[4]) / 7;
              centers.push({ x: centerX, y, size: moduleSize });
            }
            counts[0] = counts[2];
            counts[1] = counts[3];
            counts[2] = counts[4];
            counts[3] = 1;
            counts[4] = 0;
            state = 3;
          } else {
            state++;
            counts[state]++;
          }
        } else {
          counts[state]++;
        }
      }
    }
  }

  // Cluster nearby centers
  const clustered: FinderCenter[] = [];
  for (const c of centers) {
    let matched = false;
    for (const cl of clustered) {
      const dist = Math.hypot(cl.x - c.x, cl.y - c.y);
      if (dist < cl.size * 3) {
        cl.x = (cl.x + c.x) / 2;
        cl.y = (cl.y + c.y) / 2;
        cl.size = (cl.size + c.size) / 2;
        matched = true;
        break;
      }
    }
    if (!matched) clustered.push({ ...c });
  }

  return clustered;
}

// Read QR bit from grid
function getBit(grid: boolean[][], N: number, r: number, c: number, mask: number): boolean {
  if (r < 0 || r >= N || c < 0 || c >= N) return false;
  let val = grid[r][c];

  let invert = false;
  switch (mask) {
    case 0: invert = (r + c) % 2 === 0; break;
    case 1: invert = r % 2 === 0; break;
    case 2: invert = c % 3 === 0; break;
    case 3: invert = (r + c) % 3 === 0; break;
    case 4: invert = ((r >> 1) + Math.floor(c / 3)) % 2 === 0; break;
    case 5: invert = ((r * c) % 2 + (r * c) % 3) === 0; break;
    case 6: invert = (((r * c) % 2 + (r * c) % 3) % 2) === 0; break;
    case 7: invert = (((r + c) % 2 + (r * c) % 3) % 2) === 0; break;
  }

  return invert ? !val : val;
}

// Reserved areas (finders, timing, alignment)
function isReserved(N: number, r: number, c: number): boolean {
  // Finders + separators
  if (r < 9 && c < 9) return true;
  if (r < 9 && c >= N - 8) return true;
  if (r >= N - 8 && c < 9) return true;
  // Timing
  if (r === 6 || c === 6) return true;
  // Alignment pattern for V2 (N=25) at (18, 18)
  if (N === 25) {
    if (r >= 16 && r <= 20 && c >= 16 && c <= 20) return true;
  }
  return false;
}

// Decode pure bit matrix
export function decodeQrMatrix(grid: boolean[][], N: number): string | null {
  // 1. Read format info
  // Format string around top-left
  const formatMask = 0b101010000010010;
  let rawFormat = 0;
  // row 8, cols 0..5, 7, 8
  const formatCoords = [
    [8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5],
    [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]
  ];
  for (let i = 0; i < 15; i++) {
    const [r, c] = formatCoords[i];
    if (grid[r] && grid[r][c]) {
      rawFormat |= (1 << (14 - i));
    }
  }

  const format = rawFormat ^ formatMask;
  const mask = (format >> 10) & 7;

  // 2. Read codewords in zigzag
  const bits: number[] = [];
  let up = true;
  let c = N - 1;

  while (c > 0) {
    if (c === 6) c--;
    const cols = [c, c - 1];
    const rows = up ? Array.from({ length: N }, (_, i) => N - 1 - i) : Array.from({ length: N }, (_, i) => i);

    for (const r of rows) {
      for (const col of cols) {
        if (!isReserved(N, r, col)) {
          bits.push(getBit(grid, N, r, col, mask) ? 1 : 0);
        }
      }
    }
    up = !up;
    c -= 2;
  }

  // Pack into bytes
  const codewords: number[] = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) {
    let b = 0;
    for (let j = 0; j < 8; j++) {
      b = (b << 1) | bits[i + j];
    }
    codewords.push(b);
  }

  // Reed-Solomon Error Correction
  const ecBytes = N === 21 ? 7 : N === 25 ? 10 : 15;
  const dataBytes = rsDecode(codewords, ecBytes);
  if (!dataBytes || dataBytes.length === 0) return null;

  // Read mode and unpack string
  let bitPos = 0;
  function readBits(len: number): number {
    let val = 0;
    for (let i = 0; i < len; i++) {
      const byteIdx = (bitPos + i) >> 3;
      const bitIdx = 7 - ((bitPos + i) & 7);
      if (byteIdx < dataBytes.length) {
        const bit = (dataBytes[byteIdx] >> bitIdx) & 1;
        val = (val << 1) | bit;
      }
    }
    bitPos += len;
    return val;
  }

  let result = '';
  while (bitPos + 4 <= dataBytes.length * 8) {
    const mode = readBits(4);
    if (mode === 0) break; // Terminator

    if (mode === 0b0100) {
      // 8-bit Byte mode
      const len = readBits(8);
      for (let i = 0; i < len; i++) {
        result += String.fromCharCode(readBits(8));
      }
    } else if (mode === 0b0010) {
      // Alphanumeric mode
      const ALPHANUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:";
      const len = readBits(9);
      for (let i = 0; i < len; i += 2) {
        if (i + 1 < len) {
          const val = readBits(11);
          result += ALPHANUM[Math.floor(val / 45)] + ALPHANUM[val % 45];
        } else {
          const val = readBits(6);
          result += ALPHANUM[val];
        }
      }
    } else if (mode === 0b0001) {
      // Numeric mode
      const len = readBits(10);
      let remaining = len;
      while (remaining >= 3) {
        result += String(readBits(10)).padStart(3, '0');
        remaining -= 3;
      }
      if (remaining === 2) result += String(readBits(7)).padStart(2, '0');
      else if (remaining === 1) result += String(readBits(4));
    } else {
      break;
    }
  }

  return result.trim() ? result : null;
}

// Master function: decode from Canvas ImageData
export function decodeQrFromImageData(imgData: ImageData): string | null {
  const { data, width, height } = imgData;
  if (width < 20 || height < 20) return null;

  const binary = binarize(data, width, height);
  const centers = findCenters(binary, width, height);
  if (centers.length < 3) return null;

  // Try all triplets of centers
  for (let i = 0; i < centers.length; i++) {
    for (let j = 0; j < centers.length; j++) {
      if (i === j) continue;
      for (let k = 0; k < centers.length; k++) {
        if (i === k || j === k) continue;

        const cTL = centers[i];
        const cTR = centers[j];
        const cBL = centers[k];

        const dTR = Math.hypot(cTR.x - cTL.x, cTR.y - cTL.y);
        const dBL = Math.hypot(cBL.x - cTL.x, cBL.y - cTL.y);
        const dDiag = Math.hypot(cTR.x - cBL.x, cTR.y - cBL.y);

        // Check if roughly right triangle: dTR^2 + dBL^2 ~ dDiag^2
        if (Math.abs(dTR - dBL) > Math.min(dTR, dBL) * 0.4) continue;
        const diff = Math.abs(dTR * dTR + dBL * dBL - dDiag * dDiag);
        if (diff > dDiag * dDiag * 0.35) continue;

        const avgModule = (cTL.size + cTR.size + cBL.size) / 3;
        const estN = Math.round(dTR / avgModule) + 7;
        const candidateNs = [21, 25, 29, 33];
        const N = candidateNs.reduce((prev, curr) => (Math.abs(curr - estN) < Math.abs(prev - estN) ? curr : prev));

        // Sample grid
        const uX = (cTR.x - cTL.x) / (N - 7);
        const uY = (cTR.y - cTL.y) / (N - 7);
        const vX = (cBL.x - cTL.x) / (N - 7);
        const vY = (cBL.y - cTL.y) / (N - 7);

        const startX = cTL.x - 3.5 * uX - 3.5 * vX;
        const startY = cTL.y - 3.5 * uY - 3.5 * vY;

        const grid: boolean[][] = [];
        for (let r = 0; r < N; r++) {
          grid[r] = [];
          for (let c = 0; c < N; c++) {
            const px = Math.round(startX + (c + 0.5) * uX + (r + 0.5) * vX);
            const py = Math.round(startY + (c + 0.5) * uY + (r + 0.5) * vY);
            if (px >= 0 && px < width && py >= 0 && py < height) {
              grid[r][c] = binary[py * width + px];
            } else {
              grid[r][c] = false;
            }
          }
        }

        const decoded = decodeQrMatrix(grid, N);
        if (decoded && (decoded.includes("BG-") || decoded.length >= 2)) {
          return decoded;
        }
      }
    }
  }

  return null;
}
