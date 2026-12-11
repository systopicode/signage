const pending = document.querySelector("#pending");
if (/^\?notice=[a-zA-Z0-9_-]{22}$/.test(window.location.search)) {
  window.history.replaceState(null, "", window.location.pathname);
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

const displayMode = document.querySelector("#display-mode");
if (displayMode) {
  const resolution = document.querySelector("#display-resolution");
  const rate = document.querySelector("#display-rate");
  const groups = new Map([...displayMode.querySelectorAll("optgroup")].map((group) => [group.label, group]));
  resolution.add(new Option("Automatisch", "auto"));
  groups.forEach((_, label) => resolution.add(new Option(label, label)));

  function updateRates(preferredRate) {
    const group = groups.get(resolution.value);
    rate.replaceChildren();
    rate.disabled = !group;
    if (group) {
      for (const option of group.children) rate.add(new Option(option.textContent, option.value));
      const match = [...rate.options].find((item) => item.textContent === preferredRate);
      if (match) rate.value = match.value;
    } else {
      rate.add(new Option("Automatisch", "auto"));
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
