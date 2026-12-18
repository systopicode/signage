const pending = document.querySelector("#pending");
const playback = document.querySelector("#playback-state");
if (playback) {
  function showMetrics(values) {
    for (const id of ["uptime","memory","usb","temperature", "storage", "integrity"]) {
      const field = document.getElementById(id);
      if (field) field.textContent = values?.[id] || "Unavailable";
    }
  }
  async function refreshPlayback() {
    try {
      if (document.hidden || submitting) return;
      const response = await fetch("./playback-status", {cache: "no-store", signal: AbortSignal.timeout(5000)});
      if (response.status === 401) {
        window.location.reload();
        return;
      }
      if (!response.ok) throw new Error("Status unavailable");
      const status = await response.json();
      if (!["good", "warning", "error"].includes(status.style)) throw new Error("Invalid status");
      showMetrics(status);
      playback.className = "status-badge status-" + status.style;
      if (playback.textContent !== status.label) playback.textContent = status.label;
    } catch {
      showMetrics(null);
      playback.className = "status-badge status-warning";
      if (playback.textContent !== "Status unavailable") playback.textContent = "Status unavailable";
    }
  }
  const refresh = document.createElement("button");
  refresh.type = "button";
  refresh.textContent = "Refresh status";
  refresh.onclick = refreshPlayback;
  playback.after(refresh);
}
const loginForm = document.querySelector('form[action="./login"]');
function showConfigSection() {
  const hash = window.location.hash;
  const sectionId = ["#screenshot", "#maintenance", "#display", "#device-settings"].includes(hash) ? hash : "";
  loginForm?.setAttribute("action", "./login" + sectionId);
  if (!sectionId) return;
  const section = document.querySelector(sectionId);
  if (section instanceof HTMLDetailsElement) section.open = true;
  section?.scrollIntoView();
}
window.addEventListener("hashchange", showConfigSection);
showConfigSection();
if (/^\?notice=[a-zA-Z0-9_-]{22}$/.test(window.location.search)) {
  window.history.replaceState(null, "", window.location.pathname + window.location.hash);
}
const certForm = document.querySelector("#certificate-upload");
if (certForm) {
  const file = certForm.querySelector('input[type="file"]');
  const data = certForm.elements.namedItem("certificate");
  const status = certForm.querySelector('[role="status"]');
  file.addEventListener("change", () => {
    data.value = "";
    const selection = file.files[0];
    if (!selection || !selection.size || selection.size > 4096) {
      status.textContent = "Choose one public certificate up to 4 KiB.";
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (selection !== file.files[0]) return;
      data.value = btoa(String.fromCharCode(...new Uint8Array(reader.result)));
      status.textContent = "Ready to verify.";
    };
    reader.onerror = () => { status.textContent = "Cannot read this file."; };
    reader.readAsArrayBuffer(selection);
  });
  certForm.addEventListener("submit", event => {
    if (!data.value) {
      event.preventDefault();
      status.textContent = "Choose one readable public certificate up to 4 KiB.";
    }
  });
}
const buttons = [...document.querySelectorAll("form button:not(:disabled)")];
let submitting = false;
let disableButtons;

document.addEventListener("submit", (event) => {
  if (event.defaultPrevented) return;
  if (submitting) {
    event.preventDefault();
    return;
  }

  submitting = true;
  pending.hidden = false;
  document.body.classList.add("submitting");
  event.target.setAttribute("aria-busy", "true");
  // Let the browser include the submitter and its formaction in the request first.
  disableButtons = window.setTimeout(() => {
    buttons.forEach((button) => { button.disabled = true; });
  }, 0);
});

window.addEventListener("pageshow", () => {
  window.clearTimeout(disableButtons);
  submitting = false;
  pending.hidden = true;
  document.body.classList.remove("submitting");
  buttons.forEach((button) => { button.disabled = false; });
  document.querySelectorAll("form[aria-busy]").forEach((form) => form.removeAttribute("aria-busy"));
});

const screenshotForm = document.querySelector("#take-screenshot");
if (screenshotForm) {
  const image = document.querySelector("#screenshot-image");
  const status = document.querySelector("#screenshot-status");
  const button = screenshotForm.querySelector("button");
  let previewUrl;
  let request;

  function clearPreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = undefined;
    image.removeAttribute("src");
    image.hidden = true;
  }

  window.addEventListener("pagehide", () => {
    request?.abort();
    clearPreview();
    status.hidden = true;
  });

  screenshotForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitting || request) return;
    request = new AbortController();
    const timeout = setTimeout(() => request.abort(), 12_000);
    clearPreview();
    button.disabled = true;
    status.hidden = false;
    status.className = "status-warning";
    status.textContent = "Taking screenshot …";
    try {
      const response = await fetch(screenshotForm.action, {
        method: "POST",
        body: new URLSearchParams(new FormData(screenshotForm)),
        cache: "no-store",
        redirect: "error",
        signal: request.signal,
      });
      if (response.status === 401) {
        window.location.reload();
        return;
      }
      if (!response.ok || response.headers.get("Content-Type") !== "image/jpeg") {
        throw new Error("No playback image is available.");
      }
      const frame = await response.blob();
      if (!frame.size || frame.size > 768 * 1024) throw new Error("Invalid screenshot.");
      previewUrl = URL.createObjectURL(frame);
      image.src = previewUrl;
      image.hidden = false;
      status.className = "status-good";
      status.textContent = "Screenshot captured.";
    } catch {
      if (!status.hidden) {
        status.className = "status-error";
        status.textContent = "No playback image is available. Try again.";
      }
    } finally {
      clearTimeout(timeout);
      request = undefined;
      if (!submitting) button.disabled = false;
    }
  });
}

function resolutionLabel(size) {
  const [w,h]=size.split(/\s*[x×]\s*/).map(Number);
  if (!(w>0 && h>0)) return size;
  let ratio=(w/h).toFixed(2)+":1";
  for (let [a,b] of [[16,9],[16,10],[4,3],[5,4],[3,2],[5,3],[21,9],[32,9],[1,1]]) {
    if (w<h) [a,b]=[b,a];
    if (Math.abs(w*b/(h*a)-1)<0.005) {ratio=a+":"+b;break;}
  }
  return w+" × "+h+" px ("+ratio+")";
}
const displayMode = document.querySelector("#display-mode");
if (displayMode) {
  const resolution = document.querySelector("#display-resolution");
  const rate = document.querySelector("#display-rate");
  const groups = new Map([...displayMode.querySelectorAll("optgroup")].map((group) => [group.label, group]));
  resolution.add(new Option("Automatic", "auto"));
  groups.forEach((_, label) => resolution.add(new Option(resolutionLabel(label), label)));

  resolution.add(new Option("Custom…", "custom"));
  const manual = document.querySelector("#manual-signal");
  const [width, height, hz] = manual.querySelectorAll("input");
  function matchMode() {
    const key = width.valueAsNumber + "x" + height.valueAsNumber + ":";
    const option = [...displayMode.options].find(item => item.value.startsWith(key)
      && Number(item.dataset.mhz) === Math.round(hz.valueAsNumber * 1000));
    displayMode.value = option?.value ?? "";
    hz.setCustomValidity(option ? "" : "Android does not report this resolution and refresh rate.");
  }
  manual.addEventListener("input", matchMode);
  function updateRates(preferredRate) {
    const custom = resolution.value === "custom";
    manual.hidden = manual.disabled = !custom;
    rate.closest("label").hidden = custom;
    if (custom) {
      const current = displayMode.selectedOptions[0];
      if (!width.value && current?.dataset.mhz) {
        [width.value, height.value] = current.value.split(":")[0].split("x");
        hz.value = Number(current.dataset.mhz) / 1000;
      }
      matchMode();
      return;
    }
    const group = groups.get(resolution.value);
    rate.replaceChildren();
    rate.disabled = !group;
    if (group) {
      for (const option of group.children) rate.add(new Option(option.textContent, option.value));
      const match = [...rate.options].find((item) => item.textContent === preferredRate);
      if (match) rate.value = match.value;
    } else {
      rate.add(new Option("Automatic", "auto"));
    }
    displayMode.value = rate.value;
  }

  const selectedMode = displayMode.selectedOptions[0];
  resolution.value = selectedMode.parentElement.label ?? selectedMode.value;
  updateRates(selectedMode.textContent);
  resolution.addEventListener("change", () => updateRates(rate.selectedOptions[0].textContent));
  rate.addEventListener("change", () => { displayMode.value = rate.value; });
  displayMode.closest("label").hidden = true;
  document.querySelector("#display-mode-fields").hidden = false;
}

const adminDialog = document.getElementById("admin-access");
if (adminDialog) {
  const password = adminDialog.querySelector("input[name=admin]");
  document.getElementById("admin-toggle").onclick = () => {
    adminDialog.showModal();
    password.focus();
  };
  adminDialog.querySelector("button[type=button]").onclick = () => adminDialog.close();
  adminDialog.onclose = () => { password.value = ""; };
}
