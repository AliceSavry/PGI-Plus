export function requestText(label: string, initialValue = ""): Promise<string | null> {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = "pp-dialog pp-input-dialog";
    dialog.setAttribute("aria-label", label);

    const form = document.createElement("form");
    form.method = "dialog";
    const field = document.createElement("label");
    field.textContent = label;
    const input = document.createElement("input");
    input.value = initialValue;
    field.append(input);

    const actions = document.createElement("div");
    actions.className = "pp-dialog-actions";
    const cancel = document.createElement("button");
    cancel.type = "submit";
    cancel.value = "cancel";
    cancel.className = "ws-btn ws-btn--ghost";
    cancel.textContent = "Annuler";
    const confirm = document.createElement("button");
    confirm.type = "submit";
    confirm.value = "confirm";
    confirm.className = "ws-btn ws-btn--primary";
    confirm.textContent = "Valider";
    actions.append(confirm, cancel);
    form.append(field, actions);
    dialog.append(form);
    dialog.addEventListener("close", () => {
      const value = dialog.returnValue === "confirm" ? input.value : null;
      dialog.remove();
      resolve(value);
    }, { once: true });
    document.body.append(dialog);
    dialog.showModal();
    input.focus();
    input.select();
  });
}
