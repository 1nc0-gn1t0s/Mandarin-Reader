const $ = (id) => document.getElementById(id);
const TONE_MARKS = ["", "¯", "ˊ", "ˇ", "ˋ", "·"];
let chars = [];

// ---------- text ----------
async function loadText() {
  const res = await fetch("/api/annotate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: $("input").value }),
  });
  chars = (await res.json()).chars;
  renderText();
}

function renderText() {
  const box = $("text-box");
  box.innerHTML = "";
  chars.forEach((c, i) => {
    if (!c.han) { box.append(document.createTextNode(c.ch)); return; }
    const el = document.createElement("span");
    el.className = "char";
    el.dataset.i = i;
    el.innerHTML = `<span class="py"></span><span class="hz">${c.ch}</span>`;
    box.append(el);
  });
  updatePinyin();
}

function updatePinyin() {
  const mode = $("mode").value;
  document.querySelectorAll(".char").forEach((el) => {
    const c = chars[el.dataset.i];
    el.querySelector(".py").textContent =
      mode === "full" ? c.pinyin : mode === "tones" ? TONE_MARKS[c.tone] : "";
  });
}

// score: 0..1 -> green / yellow / red
function setCharScore(index, score) {
  const el = document.querySelector(`.char[data-i="${index}"]`);
  if (!el) return;
  el.classList.remove("good", "mid", "bad");
  el.classList.add(score >= 0.8 ? "good" : score >= 0.5 ? "mid" : "bad");
}

// ---------- pitch ----------
function detectPitch(buf, sr) {
  let energy = 0;
  for (let i = 0; i < buf.length; i++) energy += buf[i] * buf[i];
  if (Math.sqrt(energy / buf.length) < 0.01) return null; // too quiet

  const minLag = Math.floor(sr / 500), maxLag = Math.floor(sr / 70);
  let best = 0, bestLag = -1;
  for (let lag = minLag; lag <= maxLag; lag++) {
    let sum = 0;
    for (let i = 0; i < buf.length - lag; i++) sum += buf[i] * buf[i + lag];
    if (sum > best) { best = sum; bestLag = lag; }
  }
  if (bestLag < 0 || best / energy < 0.5) return null; // unvoiced
  return sr / bestLag;
  // TODO: replace with YIN / pYIN (fewer octave errors)
}

const history = new Array(300).fill(null);
function drawPitch() {
  const cv = $("pitch"), g = cv.getContext("2d");
  g.clearRect(0, 0, cv.width, cv.height);
  g.strokeStyle = getComputedStyle(document.body).color;
  g.lineWidth = 2;
  g.beginPath();
  let pen = false;
  history.forEach((st, x) => {
    if (st === null) { pen = false; return; }
    const px = (x / (history.length - 1)) * cv.width;
    const py = cv.height - ((st + 6) / 30) * cv.height; // -6..+24 semitones
    pen ? g.lineTo(px, py) : g.moveTo(px, py);
    pen = true;
  });
  g.stroke();
}

// ---------- microphone + websocket ----------
let ctx, stream, ws, analyser, raf;

async function startMic() {
  stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
  });
  ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);

  analyser = ctx.createAnalyser();
  analyser.fftSize = 2048;
  src.connect(analyser);

  await ctx.audioWorklet.addModule("/static/worklet.js");
  const rec = new AudioWorkletNode(ctx, "recorder");
  const mute = ctx.createGain(); mute.gain.value = 0;
  src.connect(rec); rec.connect(mute); mute.connect(ctx.destination);

  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/audio`);
  ws.binaryType = "arraybuffer";
  ws.onopen = () => ws.send(JSON.stringify({ sampleRate: ctx.sampleRate }));
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.type === "score") setCharScore(m.index, m.score);
    if (m.type === "debug") $("status").textContent = `аудио на сервере: ${m.seconds} с`;
  };
  rec.port.onmessage = (e) => {
    if (ws.readyState === WebSocket.OPEN) ws.send(e.data.buffer);
  };

  const buf = new Float32Array(analyser.fftSize);
  const loop = () => {
    analyser.getFloatTimeDomainData(buf);
    const f0 = detectPitch(buf, ctx.sampleRate);
    history.push(f0 ? 12 * Math.log2(f0 / 100) : null);
    history.shift();
    drawPitch();
    raf = requestAnimationFrame(loop);
  };
  loop();
}

function stopMic() {
  cancelAnimationFrame(raf);
  stream?.getTracks().forEach((t) => t.stop());
  ws?.close();
  ctx?.close();
}

// ---------- wiring ----------
let running = false;
$("annotate").onclick = loadText;
$("mode").onchange = updatePinyin;
$("mic").onclick = async () => {
  running ? stopMic() : await startMic();
  running = !running;
  $("mic").textContent = running ? "⏹ Стоп" : "🎤 Начать чтение";
};
loadText();
