"use strict";

const byId = (id) => document.getElementById(id);
const storageKey = "studio3622.v1";
const blankState = () => ({ drafts: [], active: null, cues: {}, scenes: [], projectTitle: "" });
let state = blankState();
let trackKey = "";
let editingScene = null;

function showStatus(message) {
  byId("status").textContent = message;
}

try {
  const saved = JSON.parse(localStorage.getItem(storageKey));
  if (saved && Array.isArray(saved.drafts) && Array.isArray(saved.scenes) && saved.cues) {
    state = saved;
  }
} catch {
  showStatus("تعذّرت قراءة البيانات المحفوظة.");
}

function persist() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(state));
    return true;
  } catch {
    showStatus("مساحة الحفظ غير متاحة. صدّر شغلك قبل لا تسكّر التطبيق.");
    return false;
  }
}

const on = (id, event, handler) => byId(id).addEventListener(event, handler);
const newId = () => crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint32Array(4)), (value) => value.toString(16)).join("-");

const routes = { home: "", write: "kitabat", listen: "listen", shouf: "shouf" };

function pageFromHash() {
  return Object.keys(routes).find((page) => routes[page] === location.hash.slice(1)) ?? "home";
}

function openPage(name, navigate = true) {
  if (!Object.hasOwn(routes, name)) return;
  if (navigate && pageFromHash() !== name) history.pushState(null, "", "#" + routes[name]);
  document.body.dataset.view = name;
  document.querySelectorAll(".page").forEach((page) => { page.hidden = page.id !== name; });
  document.querySelectorAll(".studio-nav a").forEach((link) => {
    if (link.dataset.page === name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  if (name !== "shouf") {
    byId("videoPlayer").pause();
    if (byId("videoEditor").open) byId("videoEditor").close();
  }
  if (name !== "write" && byId("storyDialog").open) byId("storyDialog").close();
  showStatus("");
  window.scrollTo(0, 0);
  if (navigate) {
    const heading = byId(name).querySelector("h1");
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
}

document.querySelectorAll("a[data-page]").forEach((link) => {
  link.addEventListener("click", (event) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openPage(link.dataset.page);
  });
});
window.addEventListener("hashchange", () => openPage(pageFromHash(), false));
openPage(pageFromHash(), false);

function exportFile(name, type, contents) {
  if (window.StudioAndroid) {
    window.StudioAndroid.exportFile(name, type, contents);
    return;
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([contents], { type }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

function filename(title, fallback, extension) {
  const safe = title.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "_").trim().replace(/\.+$/, "");
  return (safe || fallback) + "." + extension;
}

function action(label, handler, disabled = false) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "button";
  button.textContent = label;
  button.disabled = disabled;
  button.addEventListener("click", handler);
  return button;
}

const currentDraft = () => state.drafts.find((draft) => draft.id === state.active);

function renderDrafts() {
  const list = byId("draftList");
  list.replaceChildren(...state.drafts.map((draft) => new Option(draft.title || "بلا عنوان", draft.id)));
  const draft = currentDraft();
  list.value = draft?.id ?? "";
  byId("draftTitle").value = draft?.title ?? "";
  byId("draftBody").value = draft?.text ?? "";
  for (const id of ["draftTitle", "draftBody", "draftToShouf", "exportDraft", "deleteDraft"]) {
    byId(id).disabled = !draft;
  }
  renderDraftShelf();
}

function focusDraft() {
  byId("draftEditor").scrollIntoView({ block: "start" });
  byId("draftTitle").focus({ preventScroll: true });
}

function renderDraftShelf() {
  const shelf = byId("draftShelf");
  shelf.replaceChildren(...[...state.drafts].reverse().map((draft) => {
    const row = document.createElement("li");
    const entry = action(draft.title || "مسودة بلا عنوان", () => {
      state.active = draft.id;
      persist();
      renderDrafts();
      focusDraft();
    });
    if (draft.id === state.active) entry.setAttribute("aria-current", "true");
    row.append(entry);
    return row;
  }));
  if (state.drafts.length === 0) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "أضف نص جديد عشان تبدأ.";
    shelf.append(empty);
  }
}

function createDraft() {
  const draft = { id: newId(), title: "", text: "" };
  state.drafts.push(draft);
  state.active = draft.id;
  persist();
  renderDrafts();
}

on("newDraft", "click", () => {
  createDraft();
  focusDraft();
});
on("openStory", "click", () => byId("storyDialog").showModal());
on("closeStory", "click", () => byId("storyDialog").close());
on("draftList", "change", (event) => {
  state.active = event.target.value;
  persist();
  renderDrafts();
});
on("draftTitle", "input", (event) => {
  const draft = currentDraft();
  draft.title = event.target.value;
  byId("draftList").selectedOptions[0].textContent = draft.title || "بلا عنوان";
  persist();
  renderDraftShelf();
});
on("draftBody", "input", (event) => {
  currentDraft().text = event.target.value;
  persist();
});
on("deleteDraft", "click", () => {
  if (!confirm("تحذف هالمسودة؟")) return;
  state.drafts = state.drafts.filter((draft) => draft.id !== state.active);
  state.active = state.drafts[0]?.id ?? null;
  persist();
  renderDrafts();
});
on("exportDraft", "click", () => {
  const draft = currentDraft();
  if (!draft.text.trim()) return showStatus("اكتب نص أول.");
  exportFile(filename(draft.title, "كتابات٣٦٢٢", "txt"), "text/plain", draft.text);
});
on("draftToShouf", "click", () => {
  const draft = currentDraft();
  openPage("shouf");
  byId("sceneTools").open = true;
  resetSceneForm();
  byId("sceneTitle").value = draft.title;
  byId("sceneCaption").value = draft.text.slice(0, 2000);
  if (draft.text.length > 2000) showStatus("نُقل أول ٢٠٠٠ حرف إلى المشهد.");
  byId("sceneTitle").focus();
});

const player = byId("player");
const activeCues = () => trackKey ? state.cues[trackKey] ?? [] : [];

function clock(seconds, precise = false) {
  const whole = Math.floor(seconds);
  const parts = [Math.floor(whole / 3600), Math.floor(whole / 60) % 60, whole % 60];
  const main = parts.map((number) => String(number).padStart(2, "0")).join(":");
  return precise ? main + "," + String(Math.floor((seconds - whole) * 1000 + 0.00001)).padStart(3, "0") : main;
}

function renderCues() {
  byId("cueList").replaceChildren(...activeCues().map((cue) => {
    const item = document.createElement("li");
    const note = document.createElement("p");
    note.textContent = cue.note;
    item.append(action(clock(cue.time), () => { player.currentTime = cue.time; }), note,
      action("حذف الملاحظة", () => {
        state.cues[trackKey] = activeCues().filter((entry) => entry.id !== cue.id);
        persist();
        renderCues();
      }));
    return item;
  }));
  byId("exportCues").disabled = !activeCues().length;
}

on("addCue", "click", () => {
  const note = byId("cueNote").value.trim();
  if (!trackKey || player.readyState < 1) return showStatus("اختَر ملف صوتي قابل للتشغيل أول.");
  if (!note) return showStatus("اكتب الملاحظة أول.");
  state.cues[trackKey] = [...activeCues(), { id: newId(), time: player.currentTime, note }]
    .sort((first, second) => first.time - second.time);
  byId("cueNote").value = "";
  if (persist()) showStatus("انحفظت الملاحظة.");
  renderCues();
});
on("exportCues", "click", () => {
  const contents = activeCues().map((cue) => clock(cue.time, true) + "  " + cue.note).join("\n");
  exportFile("Listen3622.txt", "text/plain", contents);
});

function resetSceneForm() {
  editingScene = null;
  byId("sceneForm").reset();
  byId("saveScene").textContent = "أضف المشهد";
  byId("cancelEdit").hidden = true;
}

function moveScene(index, offset) {
  const [scene] = state.scenes.splice(index, 1);
  state.scenes.splice(index + offset, 0, scene);
  persist();
  renderScenes();
}

function renderScenes() {
  let elapsed = 0;
  byId("sceneList").replaceChildren(...state.scenes.map((scene, index) => {
    const item = document.createElement("li");
    const title = document.createElement("strong");
    const timing = document.createElement("small");
    const buttons = document.createElement("div");
    title.textContent = scene.title;
    timing.textContent = clock(elapsed) + " — " + clock(elapsed + scene.seconds);
    timing.dir = "ltr";
    elapsed += scene.seconds;
    buttons.className = "actions";
    buttons.append(
      action("تعديل", () => {
        editingScene = scene.id;
        byId("sceneTitle").value = scene.title;
        byId("sceneDuration").value = scene.seconds;
        byId("sceneCaption").value = scene.caption;
        byId("saveScene").textContent = "احفظ التعديل";
        byId("cancelEdit").hidden = false;
        byId("sceneTitle").focus();
      }),
      action("فوق", () => moveScene(index, -1), index === 0),
      action("تحت", () => moveScene(index, 1), index === state.scenes.length - 1),
      action("حذف", () => {
        state.scenes.splice(index, 1);
        if (editingScene === scene.id) resetSceneForm();
        persist();
        renderScenes();
      })
    );
    item.append(title, timing, buttons);
    return item;
  }));
  byId("exportSrt").disabled = !state.scenes.some((scene) => scene.caption);
  byId("exportProject").disabled = !state.scenes.length;
}

byId("projectTitle").value = state.projectTitle;
on("projectTitle", "input", (event) => {
  state.projectTitle = event.target.value;
  persist();
});
on("cancelEdit", "click", resetSceneForm);
on("sceneForm", "submit", (event) => {
  event.preventDefault();
  const title = byId("sceneTitle").value.trim();
  const seconds = byId("sceneDuration").valueAsNumber;
  if (!title || !Number.isInteger(seconds) || seconds < 1 || seconds > 600) {
    return showStatus("أدخل اسم المشهد ومدة من ثانية إلى ٦٠٠ ثانية.");
  }
  const scene = { id: editingScene ?? newId(), title, seconds, caption: byId("sceneCaption").value.trim() };
  const index = state.scenes.findIndex((entry) => entry.id === editingScene);
  if (index === -1) state.scenes.push(scene);
  else state.scenes[index] = scene;
  if (persist()) showStatus("انحفظ المشهد.");
  resetSceneForm();
  renderScenes();
});
on("exportSrt", "click", () => {
  let elapsed = 0;
  const blocks = [];
  for (const scene of state.scenes) {
    const start = elapsed;
    elapsed += scene.seconds;
    if (!scene.caption) continue;
    const caption = scene.caption.replace(/\n\s*\n/g, "\n");
    blocks.push([blocks.length + 1, clock(start, true) + " --> " + clock(elapsed, true), caption].join("\n"));
  }
  exportFile(filename(state.projectTitle, "Shouf3622", "srt"), "application/x-subrip", blocks.join("\n\n") + "\n");
});
on("exportProject", "click", () => {
  exportFile(filename(state.projectTitle, "Shouf3622", "json"), "application/json",
    JSON.stringify({ title: state.projectTitle, scenes: state.scenes }, null, 2) + "\n");
});

if (!state.drafts.length) createDraft();
else {
  if (!currentDraft()) state.active = state.drafts[0].id;
  renderDrafts();
}
renderCues();
renderScenes();
