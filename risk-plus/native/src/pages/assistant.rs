//! Assistant IA: the native ChatGPT panel and the local MCP gateway controls.
//!
//! Everything here is an application extension. The workbook has no ChatGPT or
//! MCP rule; §23 of MECHANICS.md documents each constant used on this screen.

use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, ScrollArea, Sense, Ui, Vec2,
};

use crate::ai;
use crate::app::{combo_string, Btn, RiskApp};
use crate::mcp;
use crate::mcp_server;
use crate::model::{self, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

const QUICK_PROMPTS: [(&str, &str); 5] = [
    (
        "Analyser mon diagnostic",
        "Analyse mon diagnostic qualité : points forts, faiblesses principales et trois priorités d'action. \
Appuie chaque constat sur les questions et les risques du contexte.",
    ),
    (
        "Proposer 3 risques",
        "À partir des non-conformités et du contexte, propose trois risques que je devrais ajouter au registre. \
Pour chacun : intitulé, catégorie, fréquence et impacts social/économique/environnemental (1 à 5), moyens de maîtrise, \
responsable et échéance. Explique la cotation.",
    ),
    (
        "Rédiger un plan d'action",
        "Rédige un plan d'action en cinq étapes pour traiter le risque prioritaire numéro 1 du contexte. \
Pour chaque étape : action concrète, responsable, échéance, indicateur de réussite.",
    ),
    (
        "Résumer pour la direction",
        "Résume la situation qualité et santé-sécurité en dix lignes pour la direction : ce qui va bien, \
ce qui inquiète, ce qui est décidé, ce qui reste à décider. Ton factuel, sans jargon.",
    ),
    (
        "Vérifier mon DUERP",
        "Vérifie la cohérence de mon DUERP : risques non cotés, unités sans risque, actions de prévention \
manquantes, preuves de conformité à compléter. Liste les points à corriger par ordre d'importance.",
    ),
];

impl RiskApp {
    #[cfg(target_arch = "wasm32")]
    pub fn page_assistant(&mut self, ui: &mut Ui) {
        self.page_header(ui, "Assistant IA", "Disponible dans les éditions Windows, Mac et Chromebook.", Page::Assistant);
        ui.hyperlink_to("Télécharger Risk Plus sur ordinateur", "https://alicesavry.github.io/PGI-Plus/#risk-plus");
    }

    #[cfg(not(target_arch = "wasm32"))]
    pub fn page_assistant(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Assistant IA",
            "ChatGPT dans Risk Plus, et une passerelle MCP pour connecter le dossier à vos outils.",
            Page::Assistant,
        );

        ui.horizontal_wrapped(|ui| {
            if self.ai.config.api_key.trim().is_empty() {
                pill(ui, "ChatGPT · clé API à ajouter", Tone::Amber);
            } else {
                pill(ui, "ChatGPT · configuré", Tone::Green);
            }
            if self.gateway.is_some() {
                pill(ui, "Passerelle MCP · active", Tone::Green);
            } else {
                pill(ui, "Passerelle MCP · arrêtée", Tone::Neutral);
            }
            pill(ui, &format!("{} outils MCP", mcp::TOOLS.len()), Tone::Violet);
            pill(ui, "Aucune écriture sans votre accord", Tone::Blue);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Guide OpenAI", Btn::Ghost).clicked() {
                    ai::open_url("https://developers.openai.com/api/docs/guides/secure-mcp-tunnels");
                }
            });
        });
        ui.add_space(6.0);

        ui.columns(2, |cols| {
            self.assistant_chat(&mut cols[0]);
            self.assistant_gateway(&mut cols[1]);
        });

        ui.add_space(12.0);
        self.assistant_footer(ui);
    }

    // ---------------------------------------------------------------- chat

    fn assistant_chat(&mut self, ui: &mut Ui) {
        glass_frame(14, 14, 238).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
                ui.painter().rect_filled(rect, CornerRadius::same(8), violet_soft());
                ui.painter().text(
                    rect.center(),
                    Align2::CENTER_CENTER,
                    "IA",
                    FontId::proportional(10.5),
                    rgb(0x5A49D6),
                );
                ui.add_space(2.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new("Poser une question à ChatGPT").size(14.0).color(ink()));
                    ui.label(
                        RichText::new("Le contexte du dossier actif accompagne votre question.")
                            .size(9.4)
                            .color(muted()),
                    );
                });
            });
            ui.add_space(6.0);

            if self.ai.config.api_key.trim().is_empty() {
                callout(
                    ui,
                    Tone::Amber,
                    "Connectez votre compte ChatGPT",
                    "1. Créez une clé API sur platform.openai.com/api-keys.\n\
2. Collez-la ci-dessous (elle commence par sk-).\n\
3. Enregistrez, puis posez votre question. La facturation se fait sur votre compte OpenAI.",
                );
                ui.horizontal(|ui| {
                    if button(ui, "Ouvrir la page des clés", Btn::Primary).clicked() {
                        ai::open_url("https://platform.openai.com/api-keys");
                    }
                    if button(ui, "Je n'ai pas de clé", Btn::Ghost).clicked() {
                        self.ai.show_context = true;
                        self.toast("Utilisez « Copier le contexte » et collez-le dans chatgpt.com");
                    }
                });
                ui.add_space(6.0);
            }

            field_label(ui, "Clé API OpenAI");
            ui.horizontal(|ui| {
                let w = (ui.available_width() - 90.0).max(120.0);
                ui.add_sized(
                    [w, 26.0],
                    egui::TextEdit::singleline(&mut self.ai.config.api_key)
                        .password(!self.ai.show_key)
                        .hint_text("sk-…"),
                );
                let mut show = self.ai.show_key;
                if ui.checkbox(&mut show, "Afficher").changed() {
                    self.ai.show_key = show;
                }
            });
            ui.add_space(2.0);
            ui.horizontal(|ui| {
                ui.label("La clé reste en mémoire pendant cette session.");
                if button(ui, "Enregistrer", Btn::Glass).clicked() {
                    match ai::save_config(&self.save_path, &self.ai.config) {
                        Ok(()) => self.toast("Clé et réglages ChatGPT enregistrés sur ce poste"),
                        Err(e) => self.toast(e),
                    }
                }
                ui.label(
                    RichText::new("Stockée en clair à côté de la sauvegarde, jamais dans le diagnostic ni dans MCP.")
                        .size(8.4)
                        .color(faint()),
                );
            });

            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("Modèle").size(10.0).color(muted()));
                let models: Vec<String> = ["gpt-6.2-sol", "gpt-6.2-astra", "gpt-6-luna", "gpt-5.2"]
                    .iter()
                    .map(|s| s.to_string())
                    .collect();
                combo_string(ui, &mut self.ai.config.model, &models, 170.0);
                ui.label(
                    RichText::new("modifiable dans les réglages avancés")
                        .size(8.8)
                        .color(faint()),
                );
            });
            egui::CollapsingHeader::new("Réglages avancés")
                .id_salt("chatgpt_advanced")
                .show(ui, |ui| {
                    ui.label(
                        RichText::new("Adresse de l'API (OpenAI Responses, ou un serveur compatible)")
                            .size(9.0)
                            .color(muted()),
                    );
                    ui.add_sized(
                        [ui.available_width().max(120.0), 24.0],
                        egui::TextEdit::singleline(&mut self.ai.config.endpoint),
                    );
                    ui.label(
                        RichText::new("Identifiant de modèle personnalisé")
                            .size(9.0)
                            .color(muted()),
                    );
                    ui.add_sized(
                        [ui.available_width().max(120.0), 24.0],
                        egui::TextEdit::singleline(&mut self.ai.config.model),
                    );
                    ui.add_space(4.0);
                    if button(ui, "Enregistrer les réglages", Btn::Glass).clicked() {
                        match ai::save_config(&self.save_path, &self.ai.config) {
                            Ok(()) => self.toast("Réglages enregistrés"),
                            Err(e) => self.toast(e),
                        }
                    }
                });

            ui.add_space(8.0);
            ui.label(RichText::new("Questions rapides").size(9.4).color(muted()));
            ui.horizontal_wrapped(|ui| {
                for (label, prompt) in QUICK_PROMPTS {
                    if button(ui, label, Btn::Glass).clicked() {
                        self.ai.prompt = prompt.to_string();
                    }
                }
            });
            ui.add_space(6.0);
            field_label(ui, "Votre question");
            ui.add_sized(
                [ui.available_width().max(120.0), 92.0],
                egui::TextEdit::multiline(&mut self.ai.prompt)
                    .hint_text("Ex. : quelles sont les trois actions les plus utiles ce mois-ci ?")
                    .desired_rows(4)
                    .desired_width(f32::INFINITY),
            );

            let context = self.chat_context();
            self.ai.context_chars = context.chars().count();
            let risks = self.state().risks.len();
            let gaps = self.audit_gap_count();
            ui.add_space(3.0);
            ui.horizontal_wrapped(|ui| {
                pill(ui, &format!("{} caractères de contexte", self.ai.context_chars), Tone::Neutral);
                pill(ui, &format!("{risks} risques"), Tone::Peach);
                pill(ui, &format!("{gaps} écarts"), Tone::Amber);
                if button(
                    ui,
                    if self.ai.show_context { "Masquer" } else { "Voir le contexte" },
                    Btn::Ghost,
                )
                .clicked()
                {
                    self.ai.show_context = !self.ai.show_context;
                }
            });
            if self.ai.show_context {
                egui::Frame::new()
                    .fill(rgb(0xF7F9FC))
                    .stroke(egui::Stroke::new(1.0_f32, border_soft()))
                    .corner_radius(CornerRadius::same(8))
                    .inner_margin(egui::Margin::same(8))
                    .show(ui, |ui| {
                        ScrollArea::vertical()
                            .id_salt("chatgpt_context_preview")
                            .max_height(220.0)
                            .show(ui, |ui| {
                                ui.add(
                                    egui::Label::new(
                                        RichText::new(&context).monospace().size(8.6).color(ink_soft()),
                                    )
                                    .selectable(true),
                                );
                            });
                    });
            }

            ui.add_space(6.0);
            ui.horizontal(|ui| {
                let label = if self.ai.busy() {
                    "ChatGPT répond…"
                } else {
                    "Envoyer à ChatGPT"
                };
                if button(ui, label, Btn::Primary).clicked() && !self.ai.busy() {
                    self.send_to_chatgpt();
                }
                if button(ui, "Copier le contexte", Btn::Glass).clicked() {
                    ui.ctx().copy_text(context.clone());
                    self.toast("Contexte copié : collez-le dans chatgpt.com");
                }
                if button(ui, "Exporter", Btn::Ghost).clicked() {
                    self.export_chatgpt_context();
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(
                        RichText::new(if self.ai.last_model.is_empty() {
                            self.ai.config.model.clone()
                        } else {
                            self.ai.last_model.clone()
                        })
                        .size(8.8)
                        .color(faint()),
                    );
                });
            });
            if self.ai.busy() {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label(
                        RichText::new("La fenêtre reste utilisable pendant la réponse.")
                            .size(9.0)
                            .color(muted()),
                    );
                });
            }

            if !self.ai.error.is_empty() {
                ui.add_space(6.0);
                let (fg, bg) = tone_colors(Tone::Red);
                egui::Frame::new()
                    .fill(bg)
                    .stroke(egui::Stroke::new(1.0_f32, rgba(214, 69, 69, 70)))
                    .corner_radius(CornerRadius::same(9))
                    .inner_margin(egui::Margin::same(10))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("La requête n'a pas abouti").size(10.5).color(fg));
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if button(ui, "Effacer", Btn::Ghost).clicked() {
                                    self.ai.error.clear();
                                }
                            });
                        });
                        ui.label(RichText::new(&self.ai.error).size(9.6).color(fg));
                        ui.label(
                            RichText::new(
                                "Vérifiez la clé, le modèle et la connexion. Une adresse locale doit être en http://.",
                            )
                            .size(8.8)
                            .color(fg),
                        );
                    });
            }

            if !self.ai.answer.is_empty() {
                ui.add_space(8.0);
                egui::Frame::new()
                    .fill(rgb(0xFBFCFE))
                    .stroke(egui::Stroke::new(1.0_f32, border()))
                    .corner_radius(CornerRadius::same(10))
                    .inner_margin(egui::Margin::same(11))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            pill(ui, "Réponse de ChatGPT", Tone::Violet);
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if button(ui, "Copier", Btn::Ghost).clicked() {
                                    ui.ctx().copy_text(self.ai.answer.clone());
                                    self.toast("Réponse copiée");
                                }
                                if button(ui, "Enregistrer", Btn::Ghost).clicked() {
                                    self.save_chatgpt_answer();
                                }
                            });
                        });
                        ui.add_space(4.0);
                        ScrollArea::vertical()
                            .id_salt("chatgpt_answer")
                            .max_height(380.0)
                            .show(ui, |ui| {
                                ui.add(
                                    egui::Label::new(
                                        RichText::new(&self.ai.answer).size(10.6).color(ink()),
                                    )
                                    .selectable(true),
                                );
                            });
                    });
            }
        });
    }

    fn chat_context(&self) -> String {
        ai::context_pack(
            &self.ws,
            &self.reference.questions,
            &self.reference.statuses,
            &self.reference.legal,
        )
    }

    fn audit_gap_count(&self) -> usize {
        let st = self.state();
        self.reference
            .questions
            .iter()
            .enumerate()
            .filter(|(i, q)| {
                model::is_active(st, q)
                    && st.audit.get(*i).map(|e| {
                        matches!(
                            e.status.as_str(),
                            "NC majeure" | "NC mineure" | "Amélioration"
                        )
                    }).unwrap_or(false)
            })
            .count()
    }

    pub fn send_to_chatgpt(&mut self) {
        let prompt = self.ai.prompt.trim().to_string();
        if prompt.is_empty() {
            self.toast("Écrivez d'abord une question.");
            return;
        }
        if self.ai.config.api_key.trim().is_empty() {
            self.ai.error = "Ajoutez votre clé API OpenAI ci-dessus, ou utilisez « Copier le contexte »."
                .into();
            return;
        }
        if self.ai.config.model.trim().is_empty() {
            self.ai.error = "Choisissez un modèle (par exemple gpt-6.2-sol).".into();
            return;
        }
        let context = self.chat_context();
        let input = ai::prompt_input(&context, &prompt);
        self.ai.context_chars = input.chars().count();
        self.ai.last_model = self.ai.config.model.clone();
        let request = ai::ChatRequest {
            endpoint: self.ai.config.endpoint.clone(),
            api_key: self.ai.config.api_key.clone(),
            model: self.ai.config.model.clone(),
            instructions: ai::INSTRUCTIONS.to_string(),
            input,
        };
        let _ = ai::save_config(&self.save_path, &self.ai.config);
        self.ai.answer.clear();
        self.ai.error.clear();
        self.ai.pending = Some(ai::start(request));
    }

    fn export_chatgpt_context(&mut self) {
        let dir = self.documents_dir();
        let _ = std::fs::create_dir_all(&dir);
        let name = model::doc_slug(&self.dossier().name);
        let date = model::doc_slug(&crate::date::today_fr());
        let path = dir.join(format!("contexte-chatgpt-{name}-{date}.md"));
        match std::fs::write(&path, self.chat_context()) {
            Ok(()) => self.toast(format!("Contexte exporté : {}", path.display())),
            Err(e) => self.toast(format!("Écriture impossible : {e}")),
        }
    }

    fn save_chatgpt_answer(&mut self) {
        let dir = self.documents_dir();
        let _ = std::fs::create_dir_all(&dir);
        let name = model::doc_slug(&self.dossier().name);
        let date = model::doc_slug(&crate::date::today_fr());
        let path = dir.join(format!("reponse-chatgpt-{name}-{date}.md"));
        let body = format!(
            "# Réponse ChatGPT — {}\n\n{}\n",
            self.dossier().name, self.ai.answer
        );
        match std::fs::write(&path, body) {
            Ok(()) => self.toast(format!("Réponse enregistrée : {}", path.display())),
            Err(e) => self.toast(format!("Écriture impossible : {e}")),
        }
    }

    fn documents_dir(&self) -> std::path::PathBuf {
        let mut dir = std::path::PathBuf::from(&self.save_path);
        dir.pop();
        dir.push("documents");
        dir
    }

    // ------------------------------------------------------------- gateway

    fn assistant_gateway(&mut self, ui: &mut Ui) {
        glass_frame(14, 14, 238).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
                ui.painter().rect_filled(rect, CornerRadius::same(8), mint_soft());
                ui.painter().text(
                    rect.center(),
                    Align2::CENTER_CENTER,
                    "M",
                    FontId::proportional(11.5),
                    rgb(0x1B7A65),
                );
                ui.add_space(2.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new("Passerelle MCP").size(14.0).color(ink()));
                    ui.label(
                        RichText::new("Vos données, exposées en local à ChatGPT et aux clients MCP.")
                            .size(9.4)
                            .color(muted()),
                    );
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let (tone, text) = if self.gateway.is_some() {
                        (Tone::Green, "Active")
                    } else {
                        (Tone::Neutral, "Arrêtée")
                    };
                    pill(ui, text, tone);
                });
            });
            ui.add_space(6.0);

            let endpoint = format!("http://127.0.0.1:{}/mcp", self.ai.config.port);
            ui.horizontal(|ui| {
                pill(ui, if self.gateway.is_some() { "Écoute" } else { "Adresse prévue" }, Tone::Blue);
                ui.label(RichText::new(&endpoint).monospace().size(9.4).color(ink_soft()));
                if button(ui, "Copier", Btn::Ghost).clicked() {
                    ui.ctx().copy_text(endpoint.clone());
                    self.toast("Adresse MCP copiée");
                }
            });
            ui.horizontal(|ui| {
                let token = &self.ai.config.token;
                let tail = if token.len() > 4 {
                    &token[token.len() - 4..]
                } else {
                    "----"
                };
                ui.label(
                    RichText::new(format!("Jeton · ••••{tail}"))
                        .monospace()
                        .size(9.4)
                        .color(muted()),
                );
                if button(ui, "Copier le jeton", Btn::Ghost).clicked() {
                    let _ = ai::save_config(&self.save_path, &self.ai.config);
                    ui.ctx().copy_text(self.ai.config.token.clone());
                    self.toast("Jeton copié : à coller dans l'authentification ChatGPT");
                }
                if self.gateway.is_none() && button(ui, "Régénérer", Btn::Ghost).clicked() {
                    self.ai.config.token = ai::new_token();
                    let _ = ai::save_config(&self.save_path, &self.ai.config);
                    self.toast("Nouveau jeton généré");
                }
            });

            ui.add_space(4.0);
            if self.gateway.is_none() {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Port").size(9.2).color(muted()));
                    let mut port = self.ai.config.port as i64;
                    if ui
                        .add(egui::DragValue::new(&mut port).range(1024..=65535).speed(1.0))
                        .changed()
                    {
                        self.ai.config.port = port as u16;
                    }
                    ui.label("Un jeton est nécessaire pour accéder à la passerelle.");
                    ui.checkbox(&mut self.ai.config.auto_start, "Démarrer avec Risk Plus");
                });
            } else {
                ui.horizontal(|ui| {
                    pill(ui, "Jeton exigé", Tone::Green);
                    pill(ui, "127.0.0.1 uniquement", Tone::Neutral);
                    pill(ui, "Aucune connexion sortante", Tone::Neutral);
                });
            }
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                if self.gateway.is_some() {
                    if button(ui, "Arrêter", Btn::Danger).clicked() {
                        self.stop_gateway();
                    }
                } else if button(ui, "Démarrer la passerelle", Btn::Primary).clicked() {
                    self.start_gateway();
                }
                if button(ui, "Tester", Btn::Glass).clicked() {
                    self.test_gateway();
                }
                if button(ui, "Copier la config HTTP", Btn::Ghost).clicked() {
                    let _ = ai::save_config(&self.save_path, &self.ai.config);
                    let text = self.http_config_json();
                    ui.ctx().copy_text(text);
                    self.toast("Configuration HTTP copiée (URL + jeton)");
                }
                if button(ui, "Config locale", Btn::Ghost).clicked() {
                    let _ = ai::save_config(&self.save_path, &self.ai.config);
                    let text = self.stdio_config_json();
                    ui.ctx().copy_text(text);
                    self.toast("Configuration stdio copiée");
                }
            });

            if !self.gateway_error.is_empty() {
                ui.add_space(4.0);
                callout(ui, Tone::Red, "La passerelle n'a pas démarré", &self.gateway_error);
            }
            if let Some((ok, message)) = &self.gateway_test {
                let tone = if *ok { Tone::Green } else { Tone::Red };
                callout(
                    ui,
                    tone,
                    if *ok { "Test réussi" } else { "Test en échec" },
                    message,
                );
            }

            ui.add_space(7.0);
            hline(ui);
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                let read = mcp::TOOLS.iter().filter(|t| !t.write).count();
                let write = mcp::TOOLS.iter().filter(|t| t.write).count();
                pill(ui, &format!("{read} outils de lecture"), Tone::Blue);
                pill(ui, &format!("{write} outils d'écriture"), Tone::Peach);
            });
            ui.label(
                RichText::new(
                    "Lecture : synthèse, risques, actions, écarts, objectifs, DUERP, recherche, contexte. \
Écriture : créer ou modifier un risque, créer une action, renseigner une question, créer un objectif.",
                )
                .size(9.0)
                .color(muted()),
            );
        });

        ui.add_space(8.0);
        glass_frame(14, 14, 238).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Journal des appels MCP").size(13.0).color(ink()));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    pill(ui, &format!("{} appel(s)", self.gateway_calls.len()), Tone::Neutral);
                });
            });
            ui.add_space(4.0);
            if self.gateway_calls.is_empty() {
                ui.label(
                    RichText::new("Aucun appel pour l'instant. Démarrez la passerelle puis cliquez Tester.")
                        .size(9.4)
                        .color(muted()),
                );
            } else {
                for call in self.gateway_calls.iter().take(7) {
                    ui.horizontal(|ui| {
                        let (fg, bg) = tone_colors(if call.ok { Tone::Green } else { Tone::Red });
                        let (dot, _) = ui.allocate_exact_size(Vec2::splat(9.0), Sense::hover());
                        ui.painter().circle_filled(dot.center(), 3.2, fg);
                        ui.painter().rect_filled(
                            egui::Rect::from_min_size(dot.min, Vec2::new(1.0, 1.0)),
                            0,
                            bg,
                        );
                        ui.label(RichText::new(&call.tool).monospace().size(9.0).color(ink_soft()));
                        ui.label(RichText::new(ago(call.at)).size(8.4).color(faint()));
                    });
                    ui.label(
                        RichText::new(truncate_chars(&call.summary, 96))
                            .size(8.6)
                            .color(muted()),
                    );
                    ui.add_space(2.0);
                }
            }
            ui.add_space(3.0);
            ui.label(
                RichText::new("Les écritures demandées par ChatGPT sont appliquées à la sauvegarde active, puis enregistrées par l'autosauvegarde.")
                    .size(8.6)
                    .color(faint()),
            );
        });

        ui.add_space(8.0);
        glass_frame(14, 14, 238).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Brancher ChatGPT").size(13.0).color(ink()));
            callout(
                ui,
                Tone::Amber,
                "ChatGPT n'appelle pas 127.0.0.1",
                "Le web ChatGPT exige un tunnel sécurisé (Secure MCP Tunnel) ou une URL HTTPS publique. \
Les offres Business, Enterprise et Edu peuvent ajouter un serveur MCP personnalisé.",
            );
            step(
                ui,
                1,
                "Démarrez la passerelle",
                "Le bouton Démarrer ouvre le port local et affiche l'adresse et le jeton.",
            );
            step(
                ui,
                2,
                "Créez le tunnel",
                "Avec OpenAI : tunnel-client pointé sur « risk-plus.exe --mcp-stdio », puis Plugins → Ajouter un serveur MCP → Tunnel.",
            );
            step(
                ui,
                3,
                "Authentifiez et testez",
                "Choisissez l'authentification par clé API / Bearer et collez le jeton Risk Plus. Demandez ensuite « @Risk Plus, résume mon diagnostic ».",
            );
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if button(ui, "Ouvrir ChatGPT Plugins", Btn::Glass).clicked() {
                    ai::open_url("https://chatgpt.com/plugins");
                }
                if button(ui, "Guide du tunnel", Btn::Ghost).clicked() {
                    ai::open_url("https://developers.openai.com/api/docs/guides/secure-mcp-tunnels");
                }
            });
        });

        ui.add_space(8.0);
        glass_frame(14, 14, 238).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Autres clients MCP").size(13.0).color(ink()));
            ui.label(
                RichText::new(
                    "Codex, Cursor ou Claude Desktop lancent la même passerelle en stdio, sans port ni jeton. \
Copiez la configuration locale et collez-la dans le fichier de configuration du client.",
                )
                .size(9.2)
                .color(muted()),
            );
            ui.add_space(4.0);
            egui::Frame::new()
                .fill(rgb(0xF7F9FC))
                .corner_radius(CornerRadius::same(8))
                .inner_margin(egui::Margin::same(8))
                .show(ui, |ui| {
                    ui.add(
                        egui::Label::new(
                            RichText::new(self.stdio_command())
                                .monospace()
                                .size(8.4)
                                .color(ink_soft()),
                        )
                        .selectable(true),
                    );
                });
            if button(ui, "Copier la configuration stdio", Btn::Glass).clicked() {
                let text = self.stdio_config_json();
                ui.ctx().copy_text(text);
                self.toast("Configuration stdio copiée");
            }
        });
    }

    pub fn start_gateway(&mut self) {
        if self.gateway.is_some() {
            return;
        }
        if self.ai.config.port < 1024 {
            self.ai.config.port = ai::DEFAULT_PORT;
        }
        let shared = std::sync::Arc::new(std::sync::Mutex::new(mcp::Shared::new(
            self.ws.clone(),
            self.reference.clone(),
            self.ai.config.token.clone(),
            self.ai.config.require_token,
        )));
        eprintln!(
            "Risk Plus : démarrage de la passerelle MCP sur 127.0.0.1:{}",
            self.ai.config.port
        );
        match mcp_server::start(shared, self.ai.config.port) {
            Ok(server) => {
                eprintln!("Risk Plus : passerelle MCP active sur le port {}", server.port);
                self.gateway = Some(server);
                self.gateway_error.clear();
                self.gateway_test = None;
                let _ = ai::save_config(&self.save_path, &self.ai.config);
                self.toast(format!(
                    "Passerelle MCP active sur http://127.0.0.1:{}/mcp",
                    self.ai.config.port
                ));
            }
            Err(e) => {
                eprintln!("Risk Plus : passerelle MCP impossible — {e}");
                self.gateway_error = e.clone();
                self.toast(format!("Passerelle impossible : {e}"));
            }
        }
    }

    pub fn stop_gateway(&mut self) {
        if self.gateway.take().is_some() {
            self.gateway_calls.clear();
            self.toast("Passerelle MCP arrêtée");
        }
    }

    fn test_gateway(&mut self) {
        let result = match &self.gateway {
            Some(server) => mcp_server::self_test(&server.shared),
            None => {
                let shared = std::sync::Arc::new(std::sync::Mutex::new(mcp::Shared::new(
                    self.ws.clone(),
                    self.reference.clone(),
                    self.ai.config.token.clone(),
                    self.ai.config.require_token,
                )));
                mcp_server::self_test(&shared)
            }
        };
        if result.0 {
            self.toast("Test MCP réussi");
        } else {
            self.toast("Test MCP en échec");
        }
        self.gateway_test = Some(result);
    }

    fn stdio_command(&self) -> String {
        format!("\"{}\" --mcp-stdio", exe_path())
    }

    fn stdio_config_json(&self) -> String {
        format!(
            "{{\n  \"mcpServers\": {{\n    \"risk-plus\": {{\n      \"command\": \"{}\",\n      \"args\": [\"--mcp-stdio\"]\n    }}\n  }}\n}}",
            exe_path().replace('\\', "\\\\")
        )
    }

    fn http_config_json(&self) -> String {
        format!(
            "{{\n  \"mcpServers\": {{\n    \"risk-plus\": {{\n      \"type\": \"http\",\n      \"url\": \"http://127.0.0.1:{}/mcp\",\n      \"headers\": {{\"Authorization\": \"Bearer {}\"}}\n    }}\n  }}\n}}",
            self.ai.config.port, self.ai.config.token
        )
    }

    // -------------------------------------------------------------- footer

    fn assistant_footer(&mut self, ui: &mut Ui) {
        glass_frame(14, 14, 220).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Trois façons de travailler avec ChatGPT").size(14.0).color(ink()));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Copier le contexte pour chatgpt.com", Btn::Primary).clicked() {
                        ui.ctx().copy_text(self.chat_context());
                        self.toast("Contexte copié : collez-le dans une conversation ChatGPT");
                    }
                });
            });
            ui.add_space(5.0);
            ui.columns(3, |cols| {
                footer_item(
                    &mut cols[0],
                    "Assistant intégré",
                    "La clé API reste sur ce poste. Le contexte du dossier actif est envoyé à OpenAI avec votre question ; la réponse n'est jamais appliquée automatiquement.",
                );
                footer_item(
                    &mut cols[1],
                    "Passerelle MCP",
                    "ChatGPT peut lire et créer des risques, actions, constats et objectifs. Chaque écriture est visible dans le journal et enregistrée comme une modification normale.",
                );
                footer_item(
                    &mut cols[2],
                    "Sans clé API",
                    "Copiez le contexte et collez-le dans chatgpt.com : aucune installation, aucun jeton. Vous gardez la main sur ce que vous partagez.",
                );
            });
            ui.add_space(4.0);
            ui.label(
                RichText::new(
                    "Risk Plus ne remplace ni le terrain, ni le service de prévention, ni un conseil juridique. \
Les réponses de ChatGPT sont des propositions à relire.",
                )
                .size(8.8)
                .color(faint()),
            );
        });
    }
}

// ------------------------------------------------------------------ helpers

fn callout(ui: &mut Ui, tone: Tone, title: &str, body: &str) {
    let (fg, bg) = tone_colors(tone);
    egui::Frame::new()
        .fill(bg)
        .stroke(egui::Stroke::new(1.0_f32, rgba(255, 255, 255, 160)))
        .corner_radius(CornerRadius::same(9))
        .inner_margin(egui::Margin::same(10))
        .show(ui, |ui| {
            ui.label(RichText::new(title).size(10.2).color(fg));
            for line in body.lines() {
                ui.label(RichText::new(line).size(9.0).color(fg));
            }
        });
}

fn step(ui: &mut Ui, n: usize, title: &str, body: &str) {
    ui.horizontal(|ui| {
        let (rect, _) = ui.allocate_exact_size(Vec2::splat(20.0), Sense::hover());
        ui.painter().circle_filled(rect.center(), 10.0, primary_soft());
        ui.painter().text(
            rect.center(),
            Align2::CENTER_CENTER,
            n.to_string(),
            FontId::proportional(9.0),
            orange_dark(),
        );
        ui.vertical(|ui| {
            ui.label(RichText::new(title).size(10.0).color(ink()));
            ui.label(RichText::new(body).size(8.8).color(muted()));
        });
    });
    ui.add_space(2.0);
}

fn footer_item(ui: &mut Ui, title: &str, body: &str) {
    egui::Frame::new()
        .fill(rgb(0xF7F9FC))
        .corner_radius(CornerRadius::same(9))
        .inner_margin(egui::Margin::same(9))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new(title).size(10.2).color(ink_soft()));
            ui.label(RichText::new(body).size(8.9).color(muted()));
        });
}

fn exe_path() -> String {
    std::env::current_exe()
        .map(|p| p.display().to_string())
        .unwrap_or_else(|_| "risk-plus.exe".into())
}

fn truncate_chars(text: &str, max: usize) -> String {
    if text.chars().count() <= max {
        text.to_string()
    } else {
        let kept: String = text.chars().take(max.saturating_sub(1)).collect();
        format!("{kept}…")
    }
}

fn ago(at: std::time::SystemTime) -> String {
    let Ok(elapsed) = at.elapsed() else {
        return "à l'instant".into();
    };
    let secs = elapsed.as_secs();
    if secs < 5 {
        "à l'instant".into()
    } else if secs < 60 {
        format!("il y a {secs} s")
    } else if secs < 3600 {
        format!("il y a {} min", secs / 60)
    } else if secs < 86_400 {
        format!("il y a {} h", secs / 3600)
    } else {
        format!("il y a {} j", secs / 86_400)
    }
}
