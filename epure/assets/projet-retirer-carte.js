
/* Confirmation partagée par les listes et l’éditeur, sans fermer la saisie en cours. */
const ROUTE="projet/retirer-tache";
let opening=false;
export function actionRetirerTache(esc,card,command,editor=false) {
  if(!card?.id) return "";
  const count=Array.isArray(card.attachments)?card.attachments.length:Number(Boolean(card.attachments));
  let hint="";
  if(count) hint="Carte protégée · "+count+(count===1?" pièce jointe":" pièces jointes");
  else if(card.deps?.length||card.clientId||card.productId||card.quoteId) hint="Carte protégée · liens associés";
  return '<div class="row-actions"><button type="button" data-action="'+esc(command)+'" data-key="'+esc(card.id)+'">'+
    (editor?"Supprimer la carte…":"Supprimer…")+'</button>'+
    (hint?'<small class="caption">'+esc(hint)+'</small>':"")+'</div>';
}

export async function confirmerRetraitTache({esc,date,call,refresh,statuses},projet,carte) {
  if(opening||document.getElementById("confirmer-retrait-tache")) return;
  const route=location.hash;
  const origin=document.activeElement;
  const editor=document.querySelector("#formulaire[open]");
  const mark=editor?.querySelector("#champs")?.firstElementChild;
  opening=true;
  let found;
  try {
    found=await call(ROUTE+"?"+new URLSearchParams({projet,carte}));
  } finally {opening=false;}
  if(route!==location.hash||(editor&&(!editor.open||!mark?.isConnected))) return;
  const {revision,tache}=found;
  const state=statuses.find(([id])=>id===tache.statut)?.[1]||tache.statut;
  const recap=[state,tache.responsable,tache.fin?"Échéance "+date(tache.fin):""].filter(Boolean).map(esc).join(" · ");
  const blocked=tache.blocages.length>0;
  let message='<strong>'+esc(tache.titre)+'</strong><p class="caption">'+recap+'</p>';
  if(blocked) {
    message+='<ul>'+tache.blocages.map(m=>'<li>'+esc(m)+'</li>').join("")+'</ul><p>Aucune carte n’a été supprimée.</p>';
  } else {
    if(tache.nombre_dependantes) {
      message+='<p>'+tache.nombre_dependantes+' carte(s) dépendent de celle-ci : '+tache.dependantes.map(esc).join(", ")+
        (tache.nombre_dependantes>tache.dependantes.length?"…":"")+'. Leurs liens seront reportés, sans toucher à leurs autres informations.</p>'+
        '<label class="gestion-field">Carte de remplacement dans ce projet<select name="remplacement" aria-label="Carte de remplacement dans ce projet" required>'+
        '<option value="">Choisir la carte à conserver</option>'+
        tache.remplacements.map(c=>{
          const dates=[c.debut,c.fin].filter(Boolean).map(date).join(" → ");
          const details=[c.titre,dates,c.pieces?(c.pieces===1?"1 pièce jointe":c.pieces+" pièces jointes"):"Sans pièce jointe"].filter(Boolean);
          return '<option value="'+esc(c.id)+'">'+esc(details.join(" · "))+'</option>';
        }).join("")+'</select></label>';
    }
    message+='<p>Seule cette carte sera supprimée. Les autres cartes et leurs documents sont conservés.</p>'+
      (tache.notes?'<p>Les notes saisies dans cette carte seront également supprimées.</p>':"")+
      (editor?'<p>Si vous annulez, les modifications saisies dans la carte restent affichées.</p>':"")+
      '<label class="check"><input type="checkbox" name="confirm" required>Je confirme la suppression de cette carte</label>';
  }
  const dialog=document.createElement("dialog");
  dialog.id="confirmer-retrait-tache";
  dialog.setAttribute("aria-labelledby","titre-retrait-tache");
  dialog.innerHTML='<div class="dialog-head"><h2 id="titre-retrait-tache">'+(blocked?"Suppression bloquée":"Supprimer cette carte ?")+
    '</h2><button type="button" aria-label="Fermer" data-retour-carte>×</button></div><form>'+message+
    '<p role="alert" data-retrait-erreur></p><div class="row-actions">'+
    (blocked?'<button type="button" data-retour-carte>Fermer</button>':
      '<button type="button" data-retour-carte>Annuler</button><button type="submit" class="primary">Supprimer la carte</button>')+
    '</div></form>';
  let saving=false;
  for(const button of dialog.querySelectorAll("[data-retour-carte]")) button.onclick=()=>{if(!saving) dialog.close();};
  dialog.addEventListener("cancel",evt=>{evt.stopPropagation(); if(saving) evt.preventDefault();});
  dialog.addEventListener("close",()=>{dialog.remove();if(origin?.isConnected) origin.focus({preventScroll:true});},{once:true});
  const form=dialog.querySelector("form");
  const error=form.querySelector("[data-retrait-erreur]");
  form.onsubmit=async ev=>{
    ev.preventDefault();
    if(blocked||saving) return;
    const bouton=form.querySelector('[type="submit"]');
    saving=true;
    bouton.disabled=true;
    error.textContent="";
    try {
      const fields=new FormData(form);
      const result=await call(ROUTE,{projet,carte,revision,remplacement:fields.get("remplacement")||"",confirm:fields.get("confirm")==="on"});
      if(editor?.open) editor.close();
      dialog.close();
      try { await refresh(result.message); } catch { 
        const status=document.getElementById("statut");
        if(status) status.textContent=result.message+" Rechargez le projet pour actualiser la liste.";
      }
    } catch (e) { error.textContent=e.message; }
    finally {saving=false;bouton.disabled=false;}
  };
  document.body.append(dialog);
  dialog.showModal();
  dialog.querySelector("[data-retour-carte]").focus();
}
