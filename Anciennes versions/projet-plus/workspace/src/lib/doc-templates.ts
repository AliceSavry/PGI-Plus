import { buildDiagramFigure } from "./diagrams";

export interface DocumentTemplate {
  id: string;
  name: string;
  description: string;
  emoji: string;
  title: string;
  category: "Vierge" | "Professionnel" | "Équipe" | "Vente" | "Risque";
  html: string;
}

export const DOCUMENT_TEMPLATES: DocumentTemplate[] = [
  {
    id: "diagram",
    name: "Dossier avec diagrammes",
    description: "Un cycle projet et un organigramme, prêts à adapter.",
    emoji: "🧭",
    title: "Diagramme de projet",
    category: "Professionnel",
    html: `<h2>Notre démarche</h2>
<p>Ce dossier présente la démarche du projet sous forme de diagramme. Double-cliquez sur un diagramme pour changer son modèle, ses couleurs ou ses textes.</p>
${buildDiagramFigure(
  "cycle-basic",
  ["Cadrer", "Concevoir", "Réaliser", "Tester", "Lancer", "Améliorer"],
  "navy",
)}
<h2>Qui fait quoi</h2>
<p>La hiérarchie ci-dessous rappelle les trois équipes rattachées au projet.</p>
${buildDiagramFigure(
  "hierarchy-basic",
  ["Projet Plus", "Équipe produit", "Équipe technique", "Équipe design"],
  "orange",
)}
<h2>Prochaines étapes</h2>
<ol>
<li>Valider le diagramme avec l'équipe.</li>
<li>Adapter les textes et les couleurs.</li>
<li>Partager le document ou l'exporter en PDF.</li>
</ol>`,
  },
  {
    id: "blank",
    name: "Document vierge",
    description: "Une page blanche, prête à écrire.",
    emoji: "📄",
    title: "Document sans titre",
    category: "Vierge",
    html: "<p><br></p>",
  },
  {
    id: "report",
    name: "Rapport de projet",
    description: "Résumé, contexte, résultats et recommandations.",
    emoji: "📊",
    title: "Rapport de projet",
    category: "Professionnel",
    html: `<h2>Résumé exécutif</h2>
<p>En quelques lignes, présentez l'objectif du rapport, les résultats principaux et la décision attendue.</p>
<h2>Contexte</h2>
<p>Décrivez le projet, son périmètre et les raisons de ce point d'étape.</p>
<h2>Réalisations</h2>
<ul>
<li>Livrable 1 — état, date, responsable.</li>
<li>Livrable 2 — état, date, responsable.</li>
<li>Livrable 3 — état, date, responsable.</li>
</ul>
<h2>Indicateurs</h2>
<table><thead><tr><th>Indicateur</th><th>Cible</th><th>Réalisé</th></tr></thead><tbody><tr><td>Avancement</td><td>100 %</td><td>—</td></tr><tr><td>Budget consommé</td><td>—</td><td>—</td></tr><tr><td>Satisfaction</td><td>8 / 10</td><td>—</td></tr></tbody></table>
<h2>Points de vigilance</h2>
<p>Listez les risques, les dépendances et les décisions à prendre.</p>
<h2>Recommandations</h2>
<ol>
<li>Prochaine action, responsable et échéance.</li>
<li>Prochaine action, responsable et échéance.</li>
</ol>`,
  },
  {
    id: "minutes",
    name: "Compte-rendu de réunion",
    description: "Participants, décisions et actions à suivre.",
    emoji: "📝",
    title: "Compte-rendu de réunion",
    category: "Équipe",
    html: `<p><strong>Date :</strong> — &nbsp;&nbsp;<strong>Durée :</strong> — &nbsp;&nbsp;<strong>Lieu :</strong> —</p>
<p><strong>Présents :</strong> —</p>
<p><strong>Absents / excusés :</strong> —</p>
<h2>Ordre du jour</h2>
<ol>
<li>Point d'avancement</li>
<li>Décisions à prendre</li>
<li>Prochaines étapes</li>
</ol>
<h2>Décisions</h2>
<ul>
<li>Décision 1 — justification et portée.</li>
<li>Décision 2 — justification et portée.</li>
</ul>
<h2>Actions</h2>
<table><thead><tr><th>Action</th><th>Responsable</th><th>Échéance</th></tr></thead><tbody><tr><td>—</td><td>—</td><td>—</td></tr><tr><td>—</td><td>—</td><td>—</td></tr></tbody></table>
<blockquote>Prochaine réunion : —</blockquote>`,
  },
  {
    id: "letter",
    name: "Lettre",
    description: "Une lettre formelle avec objet et signature.",
    emoji: "✉️",
    title: "Lettre",
    category: "Professionnel",
    html: `<p style="text-align:right">Paris, le —</p>
<p><strong>Destinataire</strong><br>Adresse<br>Code postal, ville</p>
<h2>Objet : —</h2>
<p>Madame, Monsieur,</p>
<p>Rédigez ici l'introduction de votre lettre : le contexte et la raison de votre prise de contact.</p>
<p>Développez ensuite votre demande ou votre proposition, en allant à l'essentiel.</p>
<p>Nous restons à votre disposition pour en discuter.</p>
<p>Veuillez agréer, Madame, Monsieur, l'expression de nos salutations distinguées.</p>
<p><strong>Prénom Nom</strong><br>Fonction<br>Organisation</p>`,
  },
  {
    id: "plan",
    name: "Plan de projet",
    description: "Objectifs, périmètre, jalons et risques.",
    emoji: "🗺️",
    title: "Plan de projet",
    category: "Professionnel",
    html: `<h2>Objectif</h2>
<p>Décrivez le résultat attendu et la valeur qu'il apporte.</p>
<h2>Périmètre</h2>
<ul>
<li><strong>Inclus :</strong> —</li>
<li><strong>Exclu :</strong> —</li>
<li><strong>Dépendances :</strong> —</li>
</ul>
<h2>Jalons</h2>
<table><thead><tr><th>Jalon</th><th>Date</th><th>Responsable</th></tr></thead><tbody><tr><td>Cadrage</td><td>—</td><td>—</td></tr><tr><td>Pilote</td><td>—</td><td>—</td></tr><tr><td>Lancement</td><td>—</td><td>—</td></tr></tbody></table>
<h2>Risques</h2>
<p>Identifiez les principaux risques et la réponse prévue.</p>
<h2>Prochaines étapes</h2>
<ol>
<li>—</li>
<li>—</li>
</ol>`,
  },
  {
    id: "cahier",
    name: "Cahier des charges",
    description: "Besoin, périmètre, exigences et critères de recette.",
    emoji: "📘",
    title: "Cahier des charges",
    category: "Professionnel",
    html: `<h2>1. Contexte et besoin</h2>
<p>Décrivez le problème à résoudre, les utilisateurs concernés et le résultat attendu.</p>
<h2>2. Périmètre</h2>
<table><thead><tr><th>Inclus</th><th>Exclu</th></tr></thead><tbody><tr><td>—</td><td>—</td></tr><tr><td>—</td><td>—</td></tr></tbody></table>
<h2>3. Exigences fonctionnelles</h2>
<ol>
<li><strong>EF-01</strong> — Description, priorité, critère d'acceptation.</li>
<li><strong>EF-02</strong> — Description, priorité, critère d'acceptation.</li>
<li><strong>EF-03</strong> — Description, priorité, critère d'acceptation.</li>
</ol>
<h2>4. Contraintes techniques</h2>
<p>Environnement, performance, sécurité, accessibilité, compatibilité.</p>
<h2>5. Critères de recette</h2>
<ul class="checklist">
<li data-checked="false">Scénario 1 validé</li>
<li data-checked="false">Scénario 2 validé</li>
<li data-checked="false">Documentation livrée</li>
</ul>
<h2>6. Planning et budget</h2>
<p>Jalons, charges et enveloppe budgétaire.</p>`,
  },
  {
    id: "cadrage",
    name: "Note de cadrage",
    description: "Objectifs, acteurs, jalons et gouvernance en une page.",
    emoji: "🧭",
    title: "Note de cadrage",
    category: "Professionnel",
    html: `<h2>Objectif du projet</h2>
<p>En une phrase, décrivez la valeur attendue et la décision que ce projet doit permettre.</p>
<h2>Acteurs</h2>
<table><thead><tr><th>Rôle</th><th>Personne</th><th>Responsabilité</th></tr></thead><tbody><tr><td>Sponsor</td><td>—</td><td>Arbitre et finance</td></tr><tr><td>Chef de projet</td><td>—</td><td>Planifie et coordonne</td></tr><tr><td>Équipe</td><td>—</td><td>Réalise et teste</td></tr></tbody></table>
<h2>Jalons</h2>
<ol>
<li>Cadrage validé — date</li>
<li>Prototype prêt — date</li>
<li>Pilote lancé — date</li>
</ol>
<h2>Points de vigilance</h2>
<ul>
<li>Dépendance externe : —</li>
<li>Risque principal : —</li>
</ul>
<blockquote>Décision attendue : valider le périmètre et les dates ci-dessus.</blockquote>`,
  },
  {
    id: "procedure",
    name: "Procédure interne",
    description: "Étapes, responsables et contrôles d'un processus.",
    emoji: "📋",
    title: "Procédure interne",
    category: "Équipe",
    html: `<h2>Objet et champ d'application</h2>
<p>Cette procédure s'applique à … Elle vise à …</p>
<h2>Rôles</h2>
<ul>
<li><strong>Demandeur :</strong> —</li>
<li><strong>Valideur :</strong> —</li>
<li><strong>Exécutant :</strong> —</li>
</ul>
<h2>Étapes</h2>
<table><thead><tr><th>N°</th><th>Action</th><th>Responsable</th><th>Contrôle</th></tr></thead><tbody><tr><td>1</td><td>—</td><td>—</td><td>—</td></tr><tr><td>2</td><td>—</td><td>—</td><td>—</td></tr><tr><td>3</td><td>—</td><td>—</td><td>—</td></tr></tbody></table>
<h2>En cas d'anomalie</h2>
<p>Décrivez l'escalade, le délai de réponse et la personne à prévenir.</p>
<blockquote>Version 1.0 · à réviser chaque année.</blockquote>`,
  },
  {
    id: "risk",
    name: "Fiche de risque",
    description: "Description, criticité, plan de réduction et suivi.",
    emoji: "🛡️",
    title: "Fiche de risque",
    category: "Risque",
    html: `<h2>Identification</h2>
<table><thead><tr><th>Risque</th><th>Probabilité</th><th>Impact</th><th>Criticité</th></tr></thead><tbody><tr><td>—</td><td>Faible / Moyenne / Forte</td><td>Faible / Moyen / Fort</td><td>—</td></tr></tbody></table>
<h2>Description</h2>
<p>Que pourrait-il se passer ? Quelles seraient les conséquences pour le projet, les clients et l'équipe ?</p>
<h2>Plan de réduction</h2>
<ul>
<li>Action préventive : —</li>
<li>Responsable : —</li>
<li>Échéance : —</li>
</ul>
<h2>Plan de repli</h2>
<p>Si le risque se réalise, quelle est la première action ? Qui décide ?</p>
<h2>Suivi</h2>
<ul class="checklist">
<li data-checked="false">Revue au prochain comité</li>
<li data-checked="false">Indicateur d'alerte défini</li>
</ul>`,
  },
  {
    id: "sales",
    name: "Proposition commerciale",
    description: "Besoin, solution, tarifs et prochaines étapes.",
    emoji: "💼",
    title: "Proposition commerciale",
    category: "Vente",
    html: `<p style="text-align:right">Date : — &nbsp;·&nbsp; Validité : 30 jours</p>
<p><strong>Pour :</strong> Société, contact<br>Adresse</p>
<h2>Votre besoin</h2>
<p>Reformulez le contexte et les enjeux exprimés par le client.</p>
<h2>Notre proposition</h2>
<ul>
<li><strong>Solution :</strong> —</li>
<li><strong>Périmètre :</strong> —</li>
<li><strong>Délai :</strong> —</li>
</ul>
<h2>Tarifs</h2>
<table><thead><tr><th>Prestation</th><th>Quantité</th><th>Prix unitaire</th><th>Total</th></tr></thead><tbody><tr><td>—</td><td>—</td><td>—</td><td>—</td></tr><tr><td>—</td><td>—</td><td>—</td><td>—</td></tr></tbody></table>
<p style="text-align:right"><strong>Total HT : — €</strong></p>
<h2>Prochaines étapes</h2>
<ol>
<li>Validation de la proposition</li>
<li>Atelier de lancement</li>
<li>Démarrage</li>
</ol>
<p><strong>Prénom Nom</strong><br>Fonction · Téléphone · E-mail</p>`,
  },
  {
    id: "decision",
    name: "Journal de décision",
    description: "Contexte, options, décision et conséquences.",
    emoji: "⚖️",
    title: "Journal de décision",
    category: "Équipe",
    html: `<p><strong>Date :</strong> — &nbsp;&nbsp;<strong>Décideur :</strong> — &nbsp;&nbsp;<strong>Statut :</strong> proposée / validée / annulée</p>
<h2>Contexte</h2>
<p>Quel problème doit être tranché ? Quelles contraintes pèsent sur la décision ?</p>
<h2>Options étudiées</h2>
<table><thead><tr><th>Option</th><th>Avantages</th><th>Limites</th></tr></thead><tbody><tr><td>A</td><td>—</td><td>—</td></tr><tr><td>B</td><td>—</td><td>—</td></tr></tbody></table>
<h2>Décision</h2>
<p>Option retenue, justification et portée.</p>
<h2>Conséquences</h2>
<ul>
<li>Ce qui change : —</li>
<li>Ce qui doit être suivi : —</li>
<li>Date de revue : —</li>
</ul>`,
  },
  {
    id: "guide",
    name: "Guide utilisateur",
    description: "Prise en main pas à pas, avec conseils et FAQ.",
    emoji: "🧑‍🏫",
    title: "Guide utilisateur",
    category: "Professionnel",
    html: `<h2>Bienvenue</h2>
<p>Ce guide vous accompagne dans vos premières minutes. Aucun prérequis.</p>
<h2>1. Créer votre premier projet</h2>
<ol>
<li>Ouvrez le menu <strong>Fichier</strong> puis <strong>Nouveau projet</strong>.</li>
<li>Donnez un nom, choisissez un modèle et validez.</li>
<li>Ajoutez vos premières tâches dans le Kanban.</li>
</ol>
<h2>2. Suivre l'avancement</h2>
<p>Mettez à jour le pourcentage de chaque tâche : le tableau de bord et le Gantt se recalculent automatiquement.</p>
<h2>3. Partager</h2>
<p>Exportez une copie du projet ou imprimez-le en PDF depuis le menu Fichier.</p>
<h2>Questions fréquentes</h2>
<p><strong>Où sont mes données ?</strong> Sur cet ordinateur, dans le stockage du navigateur.</p>
<p><strong>Puis-je revenir en arrière ?</strong> Oui, avec Ctrl+Z.</p>
<blockquote>Astuce : ajoutez cette page à vos favoris pour la retrouver vite.</blockquote>`,
  },
  {
    id: "retro",
    name: "Rétrospective d'équipe",
    description: "Ce qui a marché, ce qui bloque et les actions.",
    emoji: "🔄",
    title: "Rétrospective d'équipe",
    category: "Équipe",
    html: `<p><strong>Date :</strong> — &nbsp;&nbsp;<strong>Participants :</strong> —</p>
<h2>Ce qui a bien fonctionné</h2>
<ul>
<li>—</li>
<li>—</li>
</ul>
<h2>Ce qui a moins bien fonctionné</h2>
<ul>
<li>—</li>
<li>—</li>
</ul>
<h2>Ce que nous apprenons</h2>
<p>Deux ou trois enseignements concrets, sans désigner de coupable.</p>
<h2>Actions décidées</h2>
<table><thead><tr><th>Action</th><th>Responsable</th><th>Échéance</th></tr></thead><tbody><tr><td>—</td><td>—</td><td>—</td></tr><tr><td>—</td><td>—</td><td>—</td></tr></tbody></table>
<blockquote>Prochaine rétrospective : —</blockquote>`,
  },
  {
    id: "launch",
    name: "Checklist de lancement",
    description: "Les contrôles à passer avant d'ouvrir au public.",
    emoji: "🚦",
    title: "Checklist de lancement",
    category: "Équipe",
    html: `<h2>Produit</h2>
<ul class="checklist">
<li data-checked="false">Parcours principal testé sur desktop et mobile</li>
<li data-checked="false">Textes relus et traductions vérifiées</li>
<li data-checked="false">États vides et erreurs vérifiés</li>
<li data-checked="false">Sauvegarde et restauration testées</li>
</ul>
<h2>Communication</h2>
<ul class="checklist">
<li data-checked="false">Annonce prête</li>
<li data-checked="false">Page d'aide publiée</li>
<li data-checked="false">Équipe support briefée</li>
</ul>
<h2>Suivi</h2>
<ul class="checklist">
<li data-checked="false">Indicateurs de succès définis</li>
<li data-checked="false">Point de revue planifié à J+7</li>
</ul>
<h2>Décision de lancement</h2>
<p>Nom du valideur, date et éventuelles réserves.</p>`,
  },
];
