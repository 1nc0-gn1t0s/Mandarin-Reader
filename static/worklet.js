// Collects 128-sample frames into 4096-sample chunks and posts them to the main thread.
class Recorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = new Float32Array(4096);
    this.pos = 0;
  }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        this.buf[this.pos++] = ch[i];
        if (this.pos === this.buf.length) {
          this.port.postMessage(this.buf.slice());
          this.pos = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("recorder", Recorder);
