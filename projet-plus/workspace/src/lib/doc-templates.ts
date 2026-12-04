import { buildDiagramFigure } from "./diagrams";

export interface DocumentTemplate {
  id: string;
  name: string;
  description: string;
  emoji: string;
  title: string;
  category: "Vierge" | "Professionnel" | "Équipe";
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
];
