"use strict";

const audioItems = [
  { key: "sample:baseline", title: "عينة قراءة عربية", detail: "Chatterbox · قبل التدريب", src: "media/narration-baseline.wav" },
  { key: "sample:narration", title: "عينة القراءة بعد التدريب", detail: "Chatterbox · تجربة القراءة", src: "media/narration-probe.wav" }
];
let audioIndex = 0;
let audioObjectUrl = "";

function mediaRow(title, detail, imageFile, selected, select) {
  const item = document.createElement("li");
  const button = action("", select);
  if (selected) button.setAttribute("aria-current", "true");
  const thumbnail = document.createElement("img");
  thumbnail.src = imageFile;
  thumbnail.alt = "";
  const text = document.createElement("span");
  text.dir = "auto";
  text.textContent = title;
  const subtitle = document.createElement("small");
  subtitle.textContent = detail;
  text.append(subtitle);
  button.append(thumbnail, text);
  item.append(button);
  return item;
}

function playbackTime(seconds) {
  if (!Number.isFinite(seconds)) return "0:00";
  const total = Math.floor(seconds);
  const mins = Math.floor(total / 60);
  const secs = String(total % 60).padStart(2, "0");
  return mins + ":" + secs;
}

function updateAudioControls() {
  const loaded = Number.isFinite(player.duration) && player.duration > 0;
  const seek = byId("seekAudio");
  seek.disabled = !loaded;
  seek.max = loaded ? player.duration : 1;
  seek.value = loaded ? player.currentTime : 0;
  byId("audioElapsed").textContent = playbackTime(player.currentTime);
  byId("audioDuration").textContent = playbackTime(player.duration);
  const toggle = byId("toggleAudio");
  toggle.disabled = !loaded;
  toggle.setAttribute("aria-label", player.paused ? "تشغيل الصوت" : "إيقاف الصوت مؤقتًا");
  toggle.querySelector("use").setAttribute("href", player.paused ? "#i-play" : "#i-pause");
}

function playAudio() {
  player.play().catch(() => showStatus("تعذّر تشغيل الصوت. اختَر ملف صوتي مدعوم."));
}

function selectTrack(index, play = false) {
  audioIndex = index;
  const entry = audioItems[index];
  const previous = audioObjectUrl;
  audioObjectUrl = entry.file ? URL.createObjectURL(entry.file) : "";
  trackKey = entry.key;
  player.src = audioObjectUrl || entry.src;
  if (previous) URL.revokeObjectURL(previous);
  byId("trackName").textContent = entry.title;
  byId("trackDetail").textContent = entry.detail;
  byId("cueNote").value = "";
  byId("playlist").replaceChildren(...audioItems.map((track, position) => mediaRow(
    track.title, track.detail, "art/listen-glass.webp", position === index, () => selectTrack(position, true)
  )));
  showStatus("");
  updateAudioControls();
  renderCues();
  if (play) playAudio();
}

on("audioFile", "change", (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const key = JSON.stringify([file.name, file.size, file.lastModified]);
  const existing = audioItems.findIndex((item) => item.key === key);
  if (existing >= 0) selectTrack(existing);
  else {
    audioItems.push({ key, title: file.name, detail: "ملف من جهازك", file });
    selectTrack(audioItems.length - 1);
  }
  event.target.value = "";
});

on("toggleAudio", "click", () => {
  if (player.paused) playAudio();
  else player.pause();
});
on("previousTrack", "click", () => selectTrack((audioIndex + audioItems.length - 1) % audioItems.length, true));
on("nextTrack", "click", () => selectTrack((audioIndex + 1) % audioItems.length, true));
on("seekAudio", "input", (event) => { player.currentTime = event.target.valueAsNumber; });
for (const event of ["loadedmetadata", "durationchange", "timeupdate", "play", "pause", "ended", "emptied"]) {
  on("player", event, updateAudioControls);
}
on("player", "error", () => showStatus("تعذّر تشغيل الملف. جرّب MP3 أو WAV."));
on("player", "ended", () => {
  if (audioIndex + 1 < audioItems.length && document.body.dataset.view === "listen") selectTrack(audioIndex + 1, false);
});
selectTrack(0);

const showcase = { id: "after-hours", title: "After Hours", src: "media/after-hours.mp4", start: 0 };
const video = byId("videoPlayer");
const videoEditor = byId("videoEditor");
const trimPreview = byId("trimPreview");
let library = [];
let activeVideo = showcase;
let videoObjectUrl = "";
let previewEnd = null;
let videoDatabase;

function openVideoDatabase() {
  if (!videoDatabase) {
    videoDatabase = new Promise((resolve, reject) => {
      const request = indexedDB.open("studio3622.media", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("videos", { keyPath: "id" });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
      request.onblocked = () => reject(new Error("Video library upgrade is blocked"));
    });
  }
  return videoDatabase;
}

async function readVideos() {
  const db = await openVideoDatabase();
  return new Promise((resolve, reject) => {
    const request = db.transaction("videos").objectStore("videos").getAll();
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function saveVideo(entry) {
  const db = await openVideoDatabase();
  await new Promise((resolve, reject) => {
    const transaction = db.transaction("videos", "readwrite");
    transaction.objectStore("videos").put(entry);
    transaction.oncomplete = resolve;
    transaction.onabort = () => reject(transaction.error);
  });
}

function renderVideoShelf() {
  byId("videoList").replaceChildren(...[showcase, ...library].map((entry) => mediaRow(
    entry.title,
    entry === showcase ? "معاينة بصرية" : "محفوظ على هالجهاز",
    entry === showcase || entry.src ? "art/shouf-stage.webp" : "art/shouf-singer.webp",
    entry.id === activeVideo.id,
    () => selectVideo(entry)
  )));
}

function selectVideo(entry) {
  const previous = videoObjectUrl;
  activeVideo = entry;
  videoObjectUrl = entry.file ? URL.createObjectURL(entry.file) : "";
  video.pause();
  video.controls = false;
  video.poster = entry.file ? "" : "art/shouf-stage.webp";
  video.src = videoObjectUrl || entry.src;
  if (previous) URL.revokeObjectURL(previous);
  byId("videoName").textContent = entry.title;
  byId("videoDetail").textContent = entry.id === showcase.id ? "معاينة بصرية" :
    entry.pending ? "مقطع من جهازك" : "محفوظ على هالجهاز";
  byId("playVideo").hidden = false;
  byId("playVideo").disabled = true;
  byId("editVideo").disabled = true;
  renderVideoShelf();
}

on("videoPlayer", "loadedmetadata", () => {
  const playable = Number.isFinite(video.duration) && video.duration > 0;
  byId("playVideo").disabled = !playable;
  byId("editVideo").disabled = !playable;
  if (playable && activeVideo.start > 0) video.currentTime = activeVideo.start;
});
on("videoPlayer", "error", () => {
  if (document.body.dataset.view === "shouf") showStatus("تعذّر تشغيل الفيديو. جرّب MP4 مدعوم على جهازك.");
});
on("videoPlayer", "timeupdate", () => {
  if (activeVideo.end != null && video.currentTime >= activeVideo.end && !video.paused) {
    video.pause();
    if (video.currentTime > activeVideo.end) video.currentTime = activeVideo.end;
  }
});
on("videoPlayer", "play", () => {
  if (video.currentTime < activeVideo.start || (activeVideo.end != null && video.currentTime >= activeVideo.end)) {
    video.currentTime = activeVideo.start;
  }
});

on("playVideo", "click", () => {
  video.controls = true;
  byId("playVideo").hidden = true;
  video.play().catch(() => {
    byId("playVideo").hidden = false;
    showStatus("تعذّر تشغيل هذا المقطع.");
  });
});

on("videoFile", "change", (event) => {
  const file = event.target.files[0];
  if (!file) return;
  selectVideo({ id: newId(), title: file.name.replace(/\.[^./]+$/, ""), file, start: 0, pending: true });
  showStatus("انضاف الفيديو للمعاينة. افتح تعديل المقطع عشان تحفظه بالمكتبة.");
  event.target.value = "";
});

on("editVideo", "click", () => {
  if (!Number.isFinite(video.duration)) return;
  video.pause();
  trimPreview.src = video.currentSrc;
  byId("clipTitle").value = activeVideo.title;
  byId("clipStart").value = activeVideo.start.toFixed(2);
  byId("clipEnd").value = (activeVideo.end ?? video.duration).toFixed(2);
  byId("trimStatus").textContent = "يُحفظ نطاق التشغيل في مكتبتك على هالجهاز.";
  videoEditor.showModal();
});
on("closeVideoEditor", "click", () => videoEditor.close());
on("videoEditor", "close", () => {
  previewEnd = null;
  trimPreview.pause();
  trimPreview.removeAttribute("src");
  trimPreview.load();
});

function trimRange() {
  const start = byId("clipStart").valueAsNumber;
  const end = byId("clipEnd").valueAsNumber;
  if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start || end > video.duration + .008) {
    byId("trimStatus").textContent = "أدخل بداية ونهاية داخل مدة الفيديو.";
    return null;
  }
  return { start, end: Math.min(end, video.duration) };
}

on("previewRange", "click", () => {
  if (trimPreview.readyState < 1) {
    byId("trimStatus").textContent = "الفيديو قاعد يجهز للمعاينة.";
    return;
  }
  const range = trimRange();
  if (!range) return;
  trimPreview.currentTime = range.start;
  previewEnd = range.end;
  trimPreview.play().catch(() => { byId("trimStatus").textContent = "تعذّرت معاينة هالنطاق."; });
});
on("trimPreview", "timeupdate", () => {
  if (previewEnd !== null && trimPreview.currentTime >= previewEnd) {
    trimPreview.pause();
    previewEnd = null;
  }
});
on("trimForm", "submit", async (event) => {
  event.preventDefault();
  const range = trimRange();
  const title = byId("clipTitle").value.trim();
  const save = byId("saveVideo");
  if (!range || !title || save.disabled) return;
  const { pending, ...source } = activeVideo;
  const entry = { ...source, ...range, id: source.id === showcase.id ? newId() : source.id, title };
  save.disabled = true;
  try {
    await saveVideo(entry);
    library = [entry, ...library.filter((item) => item.id !== entry.id)];
    videoEditor.close();
    selectVideo(entry);
    showStatus("انحفظ المقطع بمكتبة Shouf3622 على هالجهاز.");
  } catch {
    byId("trimStatus").textContent = "تعذّر حفظ الفيديو في مساحة المتصفح.";
  } finally {
    save.disabled = false;
  }
});
selectVideo(showcase);
readVideos().then((entries) => {
  library = entries;
  renderVideoShelf();
}).catch(() => { /* Sample playback remains available when device storage is unavailable. */ });

const voiceJobs = new Map();
const voiceUrls = new Map();

async function renderVoice(text, profile, outputId, triggerId) {
  if (!text) return showStatus("اكتب مقطع أول.");
  if (Array.from(text).length > 220) return showStatus("اختَر مقطع من النص حتى ٢٢٠ حرف.");
  if (voiceJobs.size) return showStatus("خلّ Chatterbox يخلص المقطع الحالي.");
  const output = byId(outputId);
  const trigger = byId(triggerId);
  const controller = new AbortController();
  const job = { controller, endpoint: null };
  voiceJobs.set(outputId, job);
  trigger.disabled = true;
  output.pause();
  if (outputId === "draftVoice") byId("stopReading").hidden = false;
  showStatus("Chatterbox قاعد يولّد الصوت. ممكن ياخذ دقيقة أو أكثر.");
  try {
    let response = await fetch("/api/voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, profile }),
      signal: controller.signal
    });
    if (response.status === 202) {
      const { id } = await response.json();
      if (!/^[0-9a-f]{32}$/.test(id)) throw new Error("Invalid voice job");
      job.endpoint = "/api/voice/" + id;
      do {
        await new Promise((resolve) => setTimeout(resolve, 1400));
        response = await fetch(job.endpoint, { signal: controller.signal, cache: "no-store" });
      } while (response.status === 202);
    }
    const type = response.headers.get("Content-Type") || "";
    if (response.status === 429) return showStatus("محرك Chatterbox مشغول. جرّب بعد ما يخلص المقطع الحالي.");
    if (!response.ok || !type.startsWith("audio/")) {
      if (response.status >= 500 && response.status !== 501 && response.status !== 503) {
        return showStatus("تعذّر توليد المقطع. جرّب نص أقصر.");
      }
      return showStatus("شغّل خدمة Chatterbox مع واجهة الاستوديو عشان تولّد الصوت.");
    }
    const recorded = await response.blob();
    if (voiceUrls.has(outputId)) URL.revokeObjectURL(voiceUrls.get(outputId));
    const url = URL.createObjectURL(recorded);
    voiceUrls.set(outputId, url);
    output.src = url;
    output.hidden = false;
    showStatus("المقطع جاهز. اضغط تشغيل عشان تسمعه.");
  } catch (error) {
    if (error.name !== "AbortError") showStatus("تعذّر الاتصال بمحرك Chatterbox.");
  } finally {
    voiceJobs.delete(outputId);
    trigger.disabled = false;
    if (outputId === "draftVoice") byId("stopReading").hidden = output.hidden;
  }
}

on("readDraft", "click", () => {
  const body = byId("draftBody");
  const selected = body.value.slice(body.selectionStart, body.selectionEnd).trim();
  renderVoice(selected || body.value.trim(), "narration", "draftVoice", "readDraft");
});
on("stopReading", "click", () => {
  const job = voiceJobs.get("draftVoice");
  if (job?.endpoint) fetch(job.endpoint, { method: "DELETE", keepalive: true }).catch(() => {});
  job?.controller.abort();
  byId("draftVoice").pause();
  showStatus("");
});
on("renderLyrics", "click", () => renderVoice(byId("lyricInput").value.trim(), "lyrics", "lyricVoice", "renderLyrics"));

const mediaIds = ["player", "videoPlayer", "trimPreview", "draftVoice", "lyricVoice"];
for (const active of mediaIds) {
  on(active, "play", () => {
    for (const other of mediaIds) {
      if (other !== active) byId(other).pause();
    }
  });
}
