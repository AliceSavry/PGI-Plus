export function microUI({esc,euro,date,action,link,table,form,notify,opts,input,cell,money,refresh,api}) {
  let month="", result=null;
  const sourceData="https://entreprendre.service-public.gouv.fr/vosdroits/F23257";
  const sourceRates="https://www.legifrance.gouv.fr/eli/decret/2025/9/8/ECOS2512248D/jo/texte";
  const url="https://www.autoentrepreneur.urssaf.fr/";
  const dash=n=>n==null?cell("—"):money(n);
  const grid=(...fields)=>'<div class="gestion-fields">'+fields.join("")+'</div>';
  const pct=v=>v==null?"":v/100;
  const num=(name,label,value,extra="")=>input(name,label,value,"number",'step="0.01" '+extra);
  const read=s=>s===""||s==null?null:Math.round(Number(s)*100);
  const catOpts=r=>Object.entries(r.categories);
  const section=(title,body)=>'<section class="card gestion-card"><h2>'+esc(title)+'</h2>'+body+'</section>';
  const period=r=>date(r.resultat.debut)+" → "+date(r.resultat.fin);
  async function load(){
    try{return await api("micro-urssaf?"+new URLSearchParams(month?{mois:month}:{}));}
    catch(e){return {erreur:e.message};}
  }
  function render(r){
    if(!r)return "";
    if(r.erreur)return section("Aide à la déclaration micro-entrepreneur",'<p class="plan-warning">'+esc(r.erreur)+'</p>');
    const p=r.profil,t=r.resultat;
    const valid=result?.mois===r.mois&&result?.signature===JSON.stringify(t)?result:null;
    return section("Aide à la déclaration micro-entrepreneur",
      '<p><strong>Période :</strong> '+esc(period(r))+' · '+esc(p.frequence||"périodicité non confirmée (aperçu mensuel)")+'</p>'+
      '<p><strong>Versement libératoire (VFL/PFL) :</strong> '+esc(p.vfl==="oui"?"Oui":p.vfl==="non"?"Non":"À confirmer")+'</p>'+
      '<div class="row-actions">'+action("Choisir la période…","cp-decl-micro-periode")+
        action("Configurer le profil…","cp-decl-micro-profil","",p.frequence?"":"primary")+
        action("Classer un article…","cp-decl-micro-article")+
        (p.frequence?action("Contrôler et estimer…","cp-decl-micro-calcul","","primary"):"")+
        link("Ouvrir mon espace Urssaf",url)+'</div>'+
      '<p class="caption">Seuls les encaissements HT rattachés aux ventes sont proposés. Vérifie les dates réelles, les recettes hors Gestion et les lignes exclues avant de reprendre les montants. Les achats ne sont pas déduits.</p>'+
      table(["Catégorie Urssaf","CA HT repéré dans Gestion"],catOpts(r).map(([k,label])=>'<tr>'+cell(label)+money(t.bases[k])+'</tr>'),"")+
      (valid?'<h3>Montants après contrôle et estimation</h3>'+
        table(["Zone Urssaf","CA HT contrôlé","Taux social","Cotisations","Versement libératoire"],valid.lignes.map(l=>'<tr>'+
          cell(r.categories[l.categorie])+money(l.base)+cell(l.taux==null?"—":l.taux/100+" %")+money(l.social)+money(l.vfl)+'</tr>'),"")+
        '<p>CFP : '+esc(euro(valid.cfp))+' · Autres contributions : '+esc(euro(valid.autres))+
        ' · <strong>Total estimé : '+esc(euro(valid.total))+'</strong></p>'+
        (valid.ecart==null?"":'<p>Portail : '+esc(euro(valid.portail))+' · Écart estimation moins portail : '+esc(euro(valid.ecart))+'</p>')+
        '<p class="caption">Estimation en centimes, arrondis et contributions à comparer au portail. Les ajustements et l’estimation restent sur cet écran ; aucun dépôt, paiement ni modification des écritures.</p>':"")+
      '<details><summary>Encaissements détaillés ('+t.lignes.length+')</summary>'+
        table(["Date enregistrée","Règlement","Facture","Catégorie","HT"],t.lignes.map(l=>'<tr>'+cell(date(l.date))+cell(l.reference)+cell(l.piece)+cell(r.categories[l.categorie])+money(l.ht)+'</tr>'),"Aucun encaissement classé.")+'</details>'+
      '<details '+(t.alertes.length?'open':'')+'><summary>Encaissements à vérifier ('+t.alertes.length+')</summary>'+
        table(["Date","Règlement","Montant","Motif"],t.alertes.map(l=>'<tr>'+cell(date(l.date))+cell(l.reference)+dash(l.ttc)+cell(l.motif)+'</tr>'),"Aucune anomalie repérée dans les règlements analysés.")+'</details>'+
      '<details><summary>Achats de biens retrouvés ('+t.nb_achats+')</summary><p class="caption">Pièces fournisseurs liées par référence article, sur la période et jusqu’à douze mois avant. Au plus 50 lignes affichées. Ce contrôle n’affecte pas le chiffre d’affaires.</p>'+
        table(["Date","Pièce d’achat","Article","HT"],t.achats.map(l=>'<tr>'+cell(date(l.date))+cell(l.piece)+cell(l.article)+dash(l.ht)+'</tr>'),"Aucun achat lié aux articles vendus dans le périmètre.")+'</details>'+
      '<div class="row-actions">'+link("Règles de déclaration",sourceData)+link("Barème social 2026",sourceRates)+'</div>');
  }
  function act(name,r){
    if(!r||r.erreur)return;
    const p=r.profil, annee=Number(r.mois.slice(0,4)), rev=r.revision;
    if(name==="cp-decl-micro-periode")return form("Période micro-entrepreneur",input("mois","Mois de la période",r.mois,"month","required"),async f=>{
      month=f.mois; result=null;await refresh();
    },"Afficher");
    if(name==="cp-decl-micro-profil")return form("Profil micro "+annee,grid(
      opts("frequence","Périodicité sur le portail",[["mensuel","Mensuelle"],["trimestriel","Trimestrielle"]],p.frequence??"","Choisir"),
      opts("vfl","Versement forfaitaire libératoire",[["inconnu","À confirmer"],["oui","Activé"],["non","Non activé"]],p.vfl||"inconnu"),
      opts("situation","Situation de cotisations",[["inconnue","À confirmer"],["standard","Métropole, taux standard"],["accre","ACRE : saisir les taux du portail"],["autre","Autre : saisir les taux du portail"]],p.situation||"inconnue"),
      opts("biens","Articles de type bien",[["biens","Ventes de marchandises"]],p.biens??"","Ne pas classer automatiquement"),
      opts("services","Articles de type service",catOpts(r).filter(([k])=>k!=="biens"),p.services??"","Ne pas classer automatiquement"),
      num("cfp","Taux de formation professionnelle (CFP) %",pct(p.cfp),'min="0" max="100"'))+
      '<p class="caption">Ne sélectionne que les catégories inscrites à l’Urssaf. Un classement par article peut remplacer ces valeurs par défaut. Les taux standards sont proposés uniquement pour 2026 en métropole hors dispositif particulier. En cas d’ACRE, si le taux change pendant la période, le portail doit faire foi.</p>'+
      grid(...catOpts(r).map(([k,l])=>num("taux_"+k,"Taux social confirmé (%) · "+l,pct(p.taux?.[k]),'min="0" max="100"'))),
      async f=>{
        const out=await api("micro-profil",{...f,revision:rev,annee,cfp:read(f.cfp),taux:Object.fromEntries(catOpts(r).map(([k])=>[k,read(f["taux_"+k])]))});
        result=null;await refresh(out.message);
      });
    if(name==="cp-decl-micro-article"){
      if(!r.articles.length)return notify("Aucun article de Gestion à classer.");
      return form("Catégorie Urssaf d’un article",grid(
        opts("article","Article de Gestion",r.articles.map(a=>[a.id,a.libelle+(a.categorie?" · "+r.categories[a.categorie]:"")]),"","Choisir"),
        opts("categorie","Catégorie confirmée",catOpts(r),"","Réutiliser le profil par défaut")),
        async f=>{const out=await api("micro-article",{...f,revision:rev,annee});result=null;await refresh(out.message);});
    }
    if(name==="cp-decl-micro-calcul")return form("Contrôle des bases · "+period(r),
      '<p>Vérifie les encaissements du mois ou du trimestre, notamment les chèques, remboursements et recettes non importées. Saisis seulement l’écart HT par rapport au relevé ci-dessus, sans compter deux fois une recette.</p>'+
      grid(...catOpts(r).map(([k,l])=>num("aj_"+k,"Ajustement HT (€) · "+l,"")))+
      input("justif","Référence des justificatifs / lignes vérifiées","","text",'maxlength="250"')+
      grid(num("autres","Autres contributions du portail (€) : 0 si aucune","",'required min="0"'),
        num("montant_portail","Total affiché par le portail (€), facultatif","","min=\"0\""))+
      '<label class="check"><input type="checkbox" name="controle" required>J’ai rapproché les dates, les catégories et toutes les recettes avec le livre des recettes et le relevé.</label>',
      async f=>{
        const calc=await api("micro-calcul",{revision:rev,mois:r.mois,controle:f.controle==="on",justif:f.justif,
            autres:read(f.autres),montant_portail:read(f.montant_portail),ajustements:Object.fromEntries(catOpts(r).map(([k])=>[k,read(f["aj_"+k])??0]))});
        result={...calc,signature:JSON.stringify(r.resultat)};await refresh("Estimation disponible : compare-la au portail.");
      },"Calculer sans déposer");
  }
  return {load,render,act};
}
