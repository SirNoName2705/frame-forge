"use strict";

const byId = id => document.getElementById(id);
const clip = byId("clip"), profile = byId("profile"), stage = byId("stage");
const split = byId("split"), play = byId("play"), seek = byId("seek");
const modeButtons = [...document.querySelectorAll("[data-mode]")];
let records = [];
let mode = "canvas";
let dispose = () => {};
let redraw = () => {};

function options(select, values) {
  const previous = select.value;
  select.replaceChildren(...values.map(value => new Option(value, value)));
  if (values.includes(previous)) select.value = previous;
  select.disabled = !values.length;
}

function rows(id, entries) {
  byId(id).replaceChildren(...entries.map(([key, value]) => {
    const row = document.createElement("div");
    const term = document.createElement("dt"), data = document.createElement("dd");
    term.textContent = key;
    data.textContent = value;
    row.append(term, data);
    return row;
  }));
}

function details(record) {
  const format = number => Number.isFinite(number) ? Number(number.toFixed(2)) : "—";
  rows("metrics", [
    ["Resolution", record.width + " × " + record.height], ["FPS", format(record.fps)],
    ["Mean ms/frame", format(record.mean_ms_per_frame)],
    ["Median ms/frame", format(record.median_ms_per_frame)],
  ]);
  const providers = Object.entries(record.active_providers).map(([effect, provider]) =>
    effect + " · " + provider);
  if (!providers.length) providers.push("No active providers");
  if (record.image_tune_fallback) providers.push("Image Tune fallback");
  byId("providers").replaceChildren(...providers.map(label => {
    const pill = document.createElement("span");
    pill.textContent = label;
    return pill;
  }));
  rows("settings", Object.entries(record.effective_settings));
}

function clock(seconds) {
  const n = Math.floor(seconds || 0);
  return Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
}

function show() {
  dispose();
  const record = records.find(r => r.input === clip.value && r.profile === profile.value);
  const files = record.files;
  const pair = Boolean(files.before && files.after);
  const available = {canvas: !!files.hstack, dual: pair, side: !!files.hstack || pair};
  if (!available[mode]) mode = Object.keys(available).find(key => available[key]);
  for (const button of modeButtons) {
    button.hidden = !available[button.dataset.mode];
    button.setAttribute("aria-pressed", String(mode === button.dataset.mode));
  }
  details(record);
  const side = mode === "side";
  const twoVideos = mode === "dual" || (side && !files.hstack);
  stage.classList.toggle("pair", side && twoVideos);
  stage.style.aspectRatio = (record.width * (side ? 2 : 1)) + " / " + record.height;
  split.hidden = byId("handle").hidden = !mode || side;
  play.disabled = seek.disabled = true;
  play.textContent = "Play";
  seek.value = 0;
  byId("time").value = "0:00 / 0:00";
  byId("status").textContent = mode ? "" : "This render has no comparison videos.";
  if (!mode) return;

  const media = byId("media");
  const videos = (twoVideos ? [files.before, files.after] : [files.hstack]).map(file => {
    const video = document.createElement("video");
    video.muted = video.playsInline = true;
    video.preload = "auto";
    video.src = encodeURIComponent(file);
    media.append(video);
    return video;
  });
  const [master, follower] = videos;
  let active = true;
  let callback;
  const frameAPI = typeof master.requestVideoFrameCallback === "function";
  if (mode === "dual") follower.className = "overlay";
  if (mode === "canvas") {
    master.hidden = true;
    const canvas = document.createElement("canvas");
    media.append(canvas);
    const ctx = canvas.getContext("2d");
    redraw = () => {
      if (master.readyState < 2) return;
      const w = master.videoWidth / 2, h = master.videoHeight;
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      const x = Math.round(w * split.valueAsNumber / 100);
      if (x) ctx.drawImage(master, 0, 0, x, h, 0, 0, x, h);
      if (x < w) ctx.drawImage(master, w + x, 0, w - x, h, x, 0, w - x, h);
    };
  }
  function align(force = false) {
    if (!follower || follower.readyState < 1 || follower.seeking) return;
    if (force || Math.abs(master.currentTime - follower.currentTime) > 1 / record.fps) {
      follower.currentTime = master.currentTime;
    }
  }
  function updateTime() {
    if (!Number.isFinite(master.duration)) return;
    seek.max = master.duration;
    seek.value = master.currentTime;
    byId("time").value = clock(master.currentTime) + " / " + clock(master.duration);
  }
  function tick() {
    if (!active) return;
    redraw();
    if (!master.paused && !master.seeking) align();
    callback = frameAPI ? master.requestVideoFrameCallback(tick) : requestAnimationFrame(tick);
  }
  function pause() {
    videos.forEach(v => v.pause());
    play.textContent = "Play";
  }
  function fail(message) {
    if (!active) return;
    pause();
    byId("status").textContent = message;
  }
  play.onclick = async () => {
    if (videos.some(v => !v.paused)) return pause();
    if (master.ended) videos.forEach(v => { v.currentTime = 0; });
    align();
    try {
      await Promise.all(videos.map(v => v.play()));
      if (active && !master.paused) play.textContent = "Pause";
    } catch (error) {
      if (error.name !== "AbortError") fail("Playback failed: " + error.message);
    }
  };
  seek.oninput = () => {
    videos.forEach(v => { v.currentTime = seek.valueAsNumber; });
    updateTime();
  };
  function ready() {
    if (videos.every(v => v.readyState >= 2)) play.disabled = seek.disabled = false;
    updateTime();
    redraw();
  }
  for (const video of videos) {
    video.onloadeddata = video.oncanplay = ready;
    video.onerror = () => {
      fail("Could not load " + decodeURIComponent(video.src.split("/").pop()));
      play.disabled = seek.disabled = true;
    };
  }
  master.onended = () => { pause(); align(true); };
  master.onseeked = () => { align(); redraw(); updateTime(); };
  master.ontimeupdate = updateTime;
  tick();
  dispose = () => {
    active = false;
    if (frameAPI) master.cancelVideoFrameCallback(callback);
    else cancelAnimationFrame(callback);
    redraw = () => {};
    for (const video of videos) {
      video.onerror = video.onloadeddata = video.oncanplay = video.ontimeupdate = null;
      video.onseeked = video.onended = null;
      video.pause();
      video.removeAttribute("src");
      video.load();
    }
    media.replaceChildren();
    play.onclick = seek.oninput = null;
  };
}

split.oninput = () => {
  stage.style.setProperty("--split", split.value + "%");
  redraw();
};
function moveDivider(event) {
  const box = stage.getBoundingClientRect();
  split.value = Math.round(100 * (event.clientX - box.left) / box.width);
  split.oninput();
}
split.onpointerdown = event => {
  if (event.button !== 0) return;
  event.preventDefault();
  split.focus();
  split.setPointerCapture(event.pointerId);
  moveDivider(event);
};
split.onpointermove = event => {
  if (split.hasPointerCapture(event.pointerId)) moveDivider(event);
};
modeButtons.forEach(button => button.onclick = () => { mode = button.dataset.mode; show(); });
profile.onchange = show;
clip.onchange = () => {
  options(profile, records.filter(r => r.input === clip.value).map(r => r.profile));
  show();
};

async function loadManifest() {
  try {
    const response = await fetch("manifest.json");
    if (!response.ok) throw new Error("HTTP " + response.status);
    records = (await response.json()).renders;
    if (!Array.isArray(records) || !records.length) throw new Error("No renders available");
    options(clip, [...new Set(records.map(r => r.input))]);
    clip.onchange();
    byId("workspace").hidden = false;
  } catch (error) {
    byId("status").textContent = "Could not open manifest.json: " + error.message;
  }
}
loadManifest();
