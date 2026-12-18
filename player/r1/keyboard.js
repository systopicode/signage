// Only the built-in PLAYER screen needs a keyboard. The login has its own PIN pad.
(() => {
  if (!document.body.hasAttribute("data-local")) return;
  const panel = document.createElement("div");
  panel.id = "keyboard";
  panel.hidden = true;
  panel.setAttribute("role","group");
  panel.setAttribute("aria-label","On-screen keyboard");
  document.body.append(panel);
  const fields = document.querySelectorAll("#admin-password,#label,#url,#pin,#width,#height,#hz");
  const letters = ["qwertyuiop","asdfghjkl","zxcvbnm"];
  const symbols = ["!@#$%^&*()","-_=+[]{}|~",":;'\"<>?/.,","\\`"];
  let field, original, upper, special;

  function row(keys) {
    const line = document.createElement("div");
    for (const key of keys) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = key;
      if (key === "Done") button.className = "primary";
      if (key === "⌫") button.setAttribute("aria-label","Backspace");
      if (key === "⇧") {
        button.setAttribute("aria-label","Shift");
        button.setAttribute("aria-pressed",String(upper));
      }
      button.onclick = () => press(key);
      line.append(button);
    }
    panel.append(line);
  }

  function draw() {
    panel.replaceChildren();
    const numeric = original === "number" || field.id === "pin";
    panel.classList.toggle("numeric",numeric);
    if (numeric) {
      for (const digits of ["123","456","789"]) row(digits);
      row(field.id === "hz" ? ["Clear",".","0","⌫","Done"] : ["Clear","0","⌫","Done"]);
    } else {
      row("1234567890");
      if (special) {
        for (const group of symbols.slice(0,3)) row(group);
        row(["ABC",...symbols[3],"⌫","Done"]);
      } else {
        const [first,second,third] = upper ? letters.map(line => line.toUpperCase()) : letters;
        row(first);
        row(second);
        row(["⇧",...third,"⌫"]);
        row(["#+=",field.id === "label" ? "Space" : ".",field.id === "url" ? "/" : "-","Done"]);
      }
    }
  }

  function press(key) {
    if (!field) return;
    if (key === "Done") return field.blur();
    if (key === "⇧") { upper = !upper; return draw(); }
    if (key === "#+=" || key === "ABC") { special = !special; return draw(); }
    let start = field.selectionStart, end = field.selectionEnd;
    if (key === "Clear") { start = 0; end = field.value.length; key = ""; }
    if (key === "⌫") {
      if (start === end && start) start -= 1;
      key = "";
    }
    if (key === "Space") key = " ";
    const value = field.value.slice(0,start) + key + field.value.slice(end);
    if (field.maxLength >= 0 && value.length > field.maxLength) return;
    if (original === "number" && !/^\d{0,4}(\.\d{0,3})?$/.test(value)) return;
    field.setRangeText(key,start,end,"end");
    field.scrollLeft = field.scrollWidth;
    field.dispatchEvent(new Event("input",{bubbles:true}));
  }

  // Keep the caret and the password mask in the original input.
  panel.addEventListener("mousedown", e => e.preventDefault());
  panel.addEventListener("contextmenu", e => e.preventDefault());
  for (const input of fields) {
    input.inputMode = "none";
    input.addEventListener("focus", () => {
      if (input.readOnly || input.disabled) return;
      const container = input.closest("dialog") || document.body;
      if (panel.parentElement !== container) container.append(panel);
      field = input;
      original = field.type;
      if (original === "number") field.type = "text";
      special = upper = false;
      panel.hidden = false;
      draw();
      field.scrollIntoView({block:"center"});
    });
    input.addEventListener("blur", () => {
      if (field !== input) return;
      field = null;
      panel.hidden = true;
      if (original === "number") input.type = original;
    });
  }
})();
