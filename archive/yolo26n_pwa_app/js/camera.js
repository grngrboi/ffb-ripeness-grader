// Live camera with steadiness-based auto-capture.
//
// Every ~120 ms a 32x32 greyscale thumbnail of the centred square is compared
// with the previous one. When the mean pixel change stays under the motion
// tolerance for `steadyMs`, and the scene is neither too dark nor blown out,
// onAutoCapture() fires once. Call arm() to allow the next auto-capture.

const SAMPLE = 32;

export class Camera {
  constructor(video, { onState, onProgress, onAutoCapture }) {
    this.video = video;
    this.onState = onState;
    this.onProgress = onProgress;
    this.onAutoCapture = onAutoCapture;
    this.stream = null;
    this.facing = 'environment';
    this.auto = true;
    this.armed = true;
    this.steadyMs = 1200;
    this.motionTh = 10;
    this.prev = null;
    this.steadySince = 0;
    this.timer = null;
    this.c = document.createElement('canvas');
    this.c.width = this.c.height = SAMPLE;
    this.cx = this.c.getContext('2d', { willReadFrequently: true });
  }

  static supported() {
    return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  }

  async start() {
    this.stop();
    if (!Camera.supported()) {
      throw new Error(window.isSecureContext
        ? 'This browser has no camera access.'
        : 'Camera needs HTTPS (or http://localhost). Open the app over HTTPS.');
    }
    const constraints = {
      audio: false,
      video: { facingMode: { ideal: this.facing }, width: { ideal: 1280 }, height: { ideal: 1280 } },
    };
    this.stream = await navigator.mediaDevices.getUserMedia(constraints);
    this.video.srcObject = this.stream;
    this.video.setAttribute('playsinline', ''); // iOS: don't go fullscreen
    await this.video.play().catch(() => {});
    await new Promise(r => (this.video.readyState >= 2 ? r() : this.video.addEventListener('loadeddata', r, { once: true })));
    this.prev = null;
    this.steadySince = 0;
    this.timer = setInterval(() => this.tick(), 120);
  }

  stop() {
    clearInterval(this.timer);
    this.timer = null;
    this.stream?.getTracks().forEach(t => t.stop());
    this.stream = null;
  }

  async flip() {
    this.facing = this.facing === 'environment' ? 'user' : 'environment';
    await this.start();
  }

  get running() { return !!this.stream; }
  get width() { return this.video.videoWidth; }
  get height() { return this.video.videoHeight; }

  arm() { this.armed = true; this.prev = null; this.steadySince = 0; this.onProgress?.(0); }
  disarm() { this.armed = false; this.onProgress?.(0); }

  tick() {
    const v = this.video;
    if (!v.videoWidth || document.hidden) return;
    const side = Math.min(v.videoWidth, v.videoHeight);
    this.cx.drawImage(v, (v.videoWidth - side) / 2, (v.videoHeight - side) / 2, side, side, 0, 0, SAMPLE, SAMPLE);
    const d = this.cx.getImageData(0, 0, SAMPLE, SAMPLE).data;
    const g = new Uint8Array(SAMPLE * SAMPLE);
    let sum = 0;
    for (let i = 0, p = 0; p < g.length; i += 4, p++) {
      g[p] = (d[i] * 77 + d[i + 1] * 150 + d[i + 2] * 29) >> 8;
      sum += g[p];
    }
    const brightness = sum / g.length;
    let motion = 255;
    if (this.prev) {
      let diff = 0;
      for (let p = 0; p < g.length; p++) diff += Math.abs(g[p] - this.prev[p]);
      motion = diff / g.length;
    }
    this.prev = g;

    if (!this.auto || !this.armed) return;

    let state = 'steady';
    if (brightness < 35) state = 'dark';
    else if (brightness > 225) state = 'bright';
    else if (motion > this.motionTh) state = 'moving';

    const now = performance.now();
    if (state !== 'steady') {
      this.steadySince = 0;
      this.onProgress?.(0);
      this.onState?.(state);
      return;
    }
    if (!this.steadySince) this.steadySince = now;
    const prog = Math.min(1, (now - this.steadySince) / this.steadyMs);
    this.onProgress?.(prog);
    this.onState?.('holding');
    if (prog >= 1) {
      this.armed = false;
      this.onAutoCapture?.();
    }
  }
}
