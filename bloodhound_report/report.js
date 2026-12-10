const form = document.querySelector("#investigation");
const liveRegion = document.createElement("div");
liveRegion.setAttribute("role", "status");
liveRegion.className = "visually-hidden";
form.append(liveRegion);

const controls = [...form.querySelectorAll(".field input, .field select, .field textarea")];
const errors = new Map();
const edited = new WeakSet();
const nativeFeedback = CSS.supports("selector(:user-invalid)");
let announcementTimer;

for (const control of controls) {
  const message = document.createElement("span");
  message.id = `${control.id}-error`;
  message.className = "field-error";
  message.hidden = true;
  control.after(message);
  errors.set(control, { message, hint: control.getAttribute("aria-describedby") });
  control.setAttribute("aria-invalid", "false");
}

function showError(control, invalid, announce = false) {
  const { message, hint } = errors.get(control);
  const wasInvalid = control.getAttribute("aria-invalid") === "true";
  control.setAttribute("aria-invalid", String(invalid));
  message.hidden = !invalid;
  message.textContent = invalid ? `請修正此欄位。 ${control.validationMessage}` : "";
  const description = [hint, invalid ? message.id : ""].filter(Boolean).join(" ");
  if (description) control.setAttribute("aria-describedby", description);
  else control.removeAttribute("aria-describedby");
  if (invalid && !wasInvalid && announce) {
    const label = control.labels[0].textContent.trim();
    clearTimeout(announcementTimer);
    liveRegion.textContent = "";
    announcementTimer = setTimeout(() => {
      if (!message.hidden) liveRegion.textContent = `${label}。${message.textContent}`;
    }, 180);
  }
}

function setSection(id, active, required) {
  const section = document.getElementById(id);
  section.hidden = !active;
  for (const control of section.querySelectorAll("input, select, textarea")) {
    control.disabled = !active;
    control.required = active && required.includes(control.name);
    if (!active) showError(control, false);
  }
}

function updateFields() {
  const kind = form.elements.namedItem("kind").value;
  const deployment = form.elements.namedItem("scope").value === "deployment";
  setSection("field-change", kind !== "retire", ["field"]);
  setSection("type-change", kind === "type_change", ["new_type"]);
  setSection("enum-change", kind === "add_enum_value", ["enum_value"]);
  setSection("snapshot-scope", !deployment, ["snapshots"]);
  setSection("deployment-scope", deployment, ["environment", "at"]);
}

form.addEventListener("change", updateFields);
form.addEventListener("invalid", (event) => {
  if (errors.has(event.target)) showError(event.target, true);
}, true);
form.addEventListener("input", (event) => {
  const control = event.target;
  if (!errors.has(control)) return;
  edited.add(control);
  if (control.validity.valid) showError(control, false);
});
form.addEventListener("focusout", (event) => {
  const control = event.target;
  if (!errors.has(control) || control.disabled) return;
  const invalid = nativeFeedback ? control.matches(":user-invalid") : edited.has(control) && !control.validity.valid;
  showError(control, invalid, true);
});
updateFields();

for (const current of document.forms) {
  current.addEventListener("submit", ({ submitter }) => {
    if (!submitter) return;
    // Keep the activated button's name and value in the form submission.
    setTimeout(() => {
      submitter.disabled = true;
      submitter.dataset.pending = "";
      submitter.setAttribute("aria-busy", "true");
    }, 0);
  });
}

window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("[data-pending]")) {
    button.disabled = false;
    button.removeAttribute("aria-busy");
    delete button.dataset.pending;
  }
});
document.querySelector("[data-focus]")?.focus();
