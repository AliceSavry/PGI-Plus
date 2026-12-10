const backupDialog = document.querySelector("#file-backup-dialog");
const backupStatus = document.querySelector("#file-backup-status");
const downloadCopy = document.querySelector("#file-backup-download");
const shareCopy = document.querySelector("#file-backup-share");
const restoreInput = document.querySelector("#file-restore-input");
const fileStatus = document.querySelector("#file-restore-status");
let downloadUrl;
let preparing = false;

async function saveCopy() {
  if (preparing || backupDialog.open) return;
  preparing = true;
  backupStatus.textContent = "Préparation de la copie…";
  downloadCopy.hidden = true;
  shareCopy.hidden = true;
  backupDialog.showModal();
  try {
    const response = await fetch("./api/dossier/sauvegarde");
    if (!response.ok) throw new Error((await response.json()).error);
    const date = new Date().toISOString().replaceAll(":", "-").slice(0, 19);
    const copy = new File([await response.blob()], `Gestion-Plus-${date}.zip`, { type: "application/zip" });
    if (!backupDialog.open) return;
    downloadUrl = URL.createObjectURL(copy);
    downloadCopy.href = downloadUrl;
    downloadCopy.download = copy.name;
    downloadCopy.hidden = false;
    const shareData = { files: [copy] };
    if (navigator.canShare?.(shareData)) {
      shareCopy.hidden = false;
      shareCopy.onclick = async () => {
        try {
          await navigator.share(shareData);
        } catch (error) {
          if (error.name !== "AbortError") backupStatus.textContent = "Utilisez le bouton Télécharger la copie.";
        }
      };
    }
    backupStatus.textContent = "La copie contient les données du dossier et ses pièces jointes.";
  } catch (error) {
    backupStatus.textContent = error.message || "La sauvegarde n’a pas pu être créée.";
  } finally {
    preparing = false;
  }
}

backupDialog.addEventListener("close", () => {
  if (downloadUrl) URL.revokeObjectURL(downloadUrl);
  downloadUrl = undefined;
  shareCopy.onclick = null;
});

restoreInput.addEventListener("change", async () => {
  const file = restoreInput.files?.[0];
  restoreInput.value = "";
  if (!file) return;
  const confirmOpen = window.confirm(`Ouvrir « ${file.name} » et remplacer le dossier actif ? Enregistrez une copie du dossier actuel si vous souhaitez le conserver.`);
  if (!confirmOpen) return;
  document.querySelector("#file-open").disabled = true;
  fileStatus.textContent = "Ouverture de la copie…";
  try {
    const response = await fetch("./api/dossier/restauration", { method: "POST", body: file });
    if (!response.ok) throw new Error((await response.json()).error);
    window.location.reload();
  } catch (error) {
    fileStatus.textContent = error.message || "Impossible d’ouvrir cette copie.";
    document.querySelector("#file-open").disabled = false;
  }
});

window.gestionPlusFiles = {
  saveCopy,
  openCopy: () => restoreInput.click(),
};
document.querySelector("#file-open").onclick = window.gestionPlusFiles.openCopy;
