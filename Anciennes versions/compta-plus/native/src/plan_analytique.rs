//! Import d'un plan analytique externe (axes et sections).
//!
//! Le contrat est volontairement minimal et explicite : un CSV à en-tête,
//! une ligne par section, avec le code et le libellé de son axe. Aucune
//! correspondance n'est devinée : un projet inconnu, une section déjà
//! présente avec un autre libellé ou une ligne incomplète bloquent l'import
//! entier. Un réimport strictement identique ne crée aucun doublon.

use crate::model::{Axe, Dossier, Section};
use crate::util::{decode_text, parse_csv, slugify};

/// En-tête recommandé, dans cet ordre. Les colonnes peuvent arriver dans un
/// autre ordre ; `projet` est facultative.
pub const HEADER: &str = "axe;libelle_axe;section;libelle_section;projet";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EtatLigne {
    Nouvelle,
    DejaPresente,
    Conflit,
    Invalide,
}

impl EtatLigne {
    pub fn label(self) -> &'static str {
        match self {
            Self::Nouvelle => "À créer",
            Self::DejaPresente => "Déjà présente",
            Self::Conflit => "Conflit",
            Self::Invalide => "Invalide",
        }
    }
}

#[derive(Clone, Debug)]
pub struct LignePlan {
    pub ligne: usize,
    pub axe: String,
    pub libelle_axe: String,
    pub section: String,
    pub libelle: String,
    pub projet: String,
    pub etat: EtatLigne,
    pub message: String,
}

#[derive(Clone, Debug, Default)]
pub struct PlanAnalytiqueImport {
    pub rows: Vec<LignePlan>,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
    /// Nom du fichier lu, pour l'affichage et l'audit.
    pub source: String,
}

impl PlanAnalytiqueImport {
    pub fn sections_nouvelles(&self) -> usize {
        self.rows.iter().filter(|r| r.etat == EtatLigne::Nouvelle).count()
    }
    pub fn deja_presentes(&self) -> usize {
        self.rows.iter().filter(|r| r.etat == EtatLigne::DejaPresente).count()
    }
    pub fn conflits(&self) -> usize {
        self.rows.iter().filter(|r| r.etat == EtatLigne::Conflit).count()
    }
    pub fn axes_nouveaux(&self) -> usize {
        let mut v: Vec<&str> = self
            .rows
            .iter()
            .filter(|r| r.etat == EtatLigne::Nouvelle)
            .map(|r| r.axe.as_str())
            .collect();
        v.sort_unstable();
        v.dedup();
        v.len()
    }
    pub fn is_applicable(&self) -> bool {
        self.errors.is_empty()
            && !self.rows.is_empty()
            && self.sections_nouvelles() > 0
            && self.conflits() == 0
    }
    /// Une seconde lecture du même fichier ne fait rien : c'est le cas normal
    /// d'un réimport, pas une erreur.
    pub fn is_already_complete(&self) -> bool {
        self.errors.is_empty()
            && !self.rows.is_empty()
            && self.sections_nouvelles() == 0
            && self.conflits() == 0
    }
}

fn header_key(raw: &str) -> String {
    slugify(raw).replace('-', "_")
}

fn column_index(headers: &[String], aliases: &[&str]) -> Option<usize> {
    headers
        .iter()
        .position(|h| aliases.iter().any(|a| h == a))
}

fn split_sections(text: &str) -> Vec<String> {
    text.split(|c| c == ',' || c == ';' || c == '/')
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .collect()
}

/// Lit un fichier et prépare l'aperçu. Ne modifie jamais le dossier.
pub fn preview_bytes(bytes: &[u8], source: &str, d: &Dossier) -> PlanAnalytiqueImport {
    preview_text(&decode_text(bytes), source, d)
}

/// Même préparation depuis du texte déjà décodé (UTF-8 ou Windows-1252).
pub fn preview_text(text: &str, source: &str, d: &Dossier) -> PlanAnalytiqueImport {
    let mut out = PlanAnalytiqueImport {
        source: source.to_string(),
        ..Default::default()
    };
    let cleaned = text.trim_start_matches('\u{feff}');
    if cleaned.trim().is_empty() {
        out.errors.push("Le fichier est vide.".into());
        return out;
    }
    let first = cleaned.lines().next().unwrap_or("");
    let sep = if first.contains(';') {
        ';'
    } else if first.contains('\t') {
        '\t'
    } else if first.contains(',') {
        ','
    } else {
        out.errors.push(
            "Séparateur introuvable : utilisez un point-virgule, une tabulation ou une virgule.".into(),
        );
        return out;
    };
    let rows = parse_csv(cleaned, sep);
    let Some(header_row) = rows.first() else {
        out.errors.push("Le fichier est vide.".into());
        return out;
    };
    let headers: Vec<String> = header_row.iter().map(|h| header_key(h)).collect();
    let c_axe = column_index(&headers, &["axe", "code_axe", "axe_code"]);
    let c_lib_axe = column_index(
        &headers,
        &["libelle_axe", "libelleaxe", "axe_libelle", "nom_axe"],
    );
    let c_section = column_index(&headers, &["section", "code_section", "section_code"]);
    let c_lib_section = column_index(
        &headers,
        &["libelle_section", "libellesection", "section_libelle", "libelle"],
    );
    let c_projet = column_index(&headers, &["projet", "code_projet", "projet_plus"]);
    for (label, found) in [
        ("axe", c_axe),
        ("libelle_axe", c_lib_axe),
        ("section", c_section),
        ("libelle_section", c_lib_section),
    ] {
        if found.is_none() {
            out.errors.push(format!(
                "Colonne obligatoire « {label} » absente. En-tête attendu : {HEADER}"
            ));
        }
    }
    if !out.errors.is_empty() {
        return out;
    }
    let (c_axe, c_lib_axe, c_section, c_lib_section) = (
        c_axe.unwrap(),
        c_lib_axe.unwrap(),
        c_section.unwrap(),
        c_lib_section.unwrap(),
    );
    let mut seen: Vec<(String, String)> = Vec::new();
    let mut warned_axes: Vec<String> = Vec::new();
    let mut projects: Vec<String> = d.projets.iter().map(|p| p.code.clone()).collect();
    projects.sort();
    for (i, row) in rows.iter().enumerate().skip(1) {
        let num = i + 1;
        let cell = |idx: usize| row.get(idx).map(|s| s.trim()).unwrap_or("");
        let axe = cell(c_axe).to_string();
        let libelle_axe = cell(c_lib_axe).to_string();
        let section = cell(c_section).to_string();
        let libelle = cell(c_lib_section).to_string();
        let projet = if let Some(idx) = c_projet {
            cell(idx).to_string()
        } else {
            String::new()
        };
        if axe.is_empty()
            && libelle_axe.is_empty()
            && section.is_empty()
            && libelle.is_empty()
            && projet.is_empty()
        {
            continue;
        }
        let mut etat = EtatLigne::Nouvelle;
        let mut messages: Vec<String> = Vec::new();
        if axe.is_empty() {
            messages.push("code d'axe vide".into());
        }
        if section.is_empty() {
            messages.push("code de section vide".into());
        }
        if libelle.is_empty() {
            messages.push("libellé de section vide".into());
        }
        if libelle_axe.is_empty() {
            messages.push("libellé d'axe vide".into());
        }
        if !axe.is_empty() && !axe.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') {
            messages.push(format!("code d'axe « {axe} » non autorisé (lettres, chiffres, - et _)"));
        }
        if !section.is_empty()
            && !section
                .chars()
                .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.')
        {
            messages.push(format!(
                "code de section « {section} » non autorisé (lettres, chiffres, - _ .)"
            ));
        }
        if !section.is_empty() {
            let key = (axe.clone(), section.clone());
            if seen.contains(&key) {
                messages.push("section en double dans le fichier".into());
            } else {
                seen.push(key);
            }
        }
        if !projet.is_empty() && !projects.iter().any(|p| p == &projet) {
            messages.push(format!(
                "projet « {projet} » inconnu dans ce dossier (aucune création automatique)"
            ));
        }
        let existing_axis = d.axes.iter().find(|a| a.id == axe);
        if existing_axis.is_none() && !axe.is_empty() && !libelle_axe.is_empty() {
            if !warned_axes.iter().any(|a| a == &axe) {
                out.warnings.push(format!(
                    "L'axe « {axe} » sera créé avec le libellé « {libelle_axe} »."
                ));
                warned_axes.push(axe.clone());
            }
        } else if let Some(a) = existing_axis {
            if !libelle_axe.is_empty() && a.libelle != libelle_axe && !warned_axes.iter().any(|x| x == &axe) {
                out.warnings.push(format!(
                    "L'axe « {axe} » garde son libellé existant « {} » (le fichier propose « {libelle_axe} »).",
                    a.libelle
                ));
                warned_axes.push(axe.clone());
            }
        }
        if !messages.is_empty() {
            etat = EtatLigne::Invalide;
        } else if let Some(s) = d.sections.iter().find(|s| s.axe == axe && s.id == section) {
            if s.libelle != libelle {
                messages.push(format!(
                    "la section existe déjà avec le libellé « {} » : aucune modification silencieuse",
                    s.libelle
                ));
                etat = EtatLigne::Conflit;
            } else if s.projet != projet {
                messages.push(if s.projet.is_empty() {
                    "la section existe déjà sans projet : rattachement non modifié".to_string()
                } else {
                    format!("la section existe déjà rattachée au projet « {} »", s.projet)
                });
                etat = EtatLigne::Conflit;
            } else {
                etat = EtatLigne::DejaPresente;
            }
        }
        if etat == EtatLigne::Invalide || etat == EtatLigne::Conflit {
            out.errors
                .push(format!("Ligne {num} : {}.", messages.join(" ; ")));
        }
        out.rows.push(LignePlan {
            ligne: num,
            axe,
            libelle_axe,
            section,
            libelle,
            projet,
            etat,
            message: messages.join(" ; "),
        });
    }
    if out.rows.is_empty() && out.errors.is_empty() {
        out.errors
            .push("Aucune section trouvée sous l'en-tête : vérifiez le séparateur et les colonnes.".into());
    }
    out
}

/// Applique un aperçu sans erreur. Tout est vérifié avant la moindre écriture :
/// en cas de conflit apparu entre-temps, rien n'est ajouté.
pub fn apply_plan_analytique(plan: &PlanAnalytiqueImport, d: &mut Dossier) -> Result<(usize, usize), String> {
    if !plan.errors.is_empty() {
        return Err("L'aperçu contient des erreurs : corrigez le fichier avant d'importer.".into());
    }
    if plan.rows.is_empty() {
        return Err("Aucune section à importer.".into());
    }
    if plan.conflits() > 0 {
        return Err("Des sections entrent en conflit avec le dossier : rien n'a été modifié.".into());
    }
    // Seconde vérification, au moment exact de l'écriture.
    for r in &plan.rows {
        if let Some(s) = d.sections.iter().find(|s| s.axe == r.axe && s.id == r.section) {
            if s.libelle != r.libelle || s.projet != r.projet {
                return Err(format!(
                    "La section {}/{} a changé depuis l'aperçu : réanalysez le fichier.",
                    r.axe, r.section
                ));
            }
        }
        if !r.projet.is_empty() && !d.projets.iter().any(|p| p.code == r.projet) {
            return Err(format!("Le projet « {} » n'existe plus dans le dossier.", r.projet));
        }
    }
    let mut axes_new = 0;
    let mut sections_new = 0;
    for r in &plan.rows {
        if r.etat != EtatLigne::Nouvelle {
            continue;
        }
        if !d.axes.iter().any(|a| a.id == r.axe) {
            d.axes.push(Axe {
                id: r.axe.clone(),
                libelle: r.libelle_axe.clone(),
                obligatoire: false,
                comptes: vec!["6".into(), "7".into()],
            });
            axes_new += 1;
        }
        if !d.sections.iter().any(|s| s.axe == r.axe && s.id == r.section) {
            d.sections.push(Section {
                axe: r.axe.clone(),
                id: r.section.clone(),
                libelle: r.libelle.clone(),
                projet: r.projet.clone(),
                actif: true,
            });
            sections_new += 1;
        }
    }
    d.audit(
        "import_plan_analytique",
        &plan.source,
        &format!(
            "Plan analytique importé : {axes_new} axe(s) et {sections_new} section(s) créés, {} déjà présente(s), 0 conflit.",
            plan.deja_presentes()
        ),
    );
    Ok((axes_new, sections_new))
}

/// Modèle de fichier, avec un exemple strictement fictif.
pub fn sample_csv() -> String {
    let mut s = String::new();
    s.push_str(HEADER);
    s.push('\n');
    s.push_str("activite;Activité;formation;Formation professionnelle;\n");
    s.push_str("activite;Activité;conseil;Conseil et accompagnement;\n");
    s.push_str("financeur;Financeur;region;Région Nouvelle-Aquitaine;\n");
    s.push_str("projet;Projet;prj-demo;Projet de démonstration;\n");
    s
}

/// Petite aide affichée à côté du bouton d'import.
pub fn help_text() -> &'static str {
    "Un fichier CSV à en-tête, une ligne par section : axe;libelle_axe;section;libelle_section;projet. Le projet est facultatif et doit déjà exister. Aucune correspondance n'est inventée : un libellé différent sur une section existante est un conflit, pas un écrasement."
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_aliases_and_separators_are_understood() {
        let d = Dossier::default();
        let plan = preview_text(
            "Code axe;Libellé axe;Code section;Libellé section\nactivite;Activité;formation;Formation\n",
            "plan.csv",
            &d,
        );
        assert!(plan.errors.is_empty(), "{:?}", plan.errors);
        assert_eq!(plan.rows.len(), 1);
        assert_eq!(plan.rows[0].axe, "activite");
        assert_eq!(plan.rows[0].section, "formation");
        assert!(plan.is_applicable());
    }

    #[test]
    fn unknown_project_blocks_the_whole_import() {
        let d = Dossier::default();
        let plan = preview_text(
            "axe;libelle_axe;section;libelle_section;projet\nactivite;Activité;formation;Formation;INCONNU\n",
            "plan.csv",
            &d,
        );
        assert!(!plan.errors.is_empty());
        assert_eq!(plan.rows[0].etat, EtatLigne::Invalide);
    }
}
