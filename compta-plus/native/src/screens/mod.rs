use crate::app::App;
use crate::ui;
use eframe::egui;

pub mod banque;
pub mod cloture;
pub mod etats;
pub mod home;
pub mod pieces;
pub mod reglages;
pub mod saisie;
pub mod saisie_km;
pub mod tiers;
pub mod tva;

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    match app.screen {
        crate::app::Screen::Accueil => home::show(app, ui),
        crate::app::Screen::Saisie => saisie::show(app, ui),
        crate::app::Screen::SaisieKm => saisie_km::show(app, ui),
        crate::app::Screen::Pieces => pieces::show(app, ui),
        crate::app::Screen::Tiers => tiers::show(app, ui),
        crate::app::Screen::Banque => banque::show(app, ui),
        crate::app::Screen::Tva => tva::show(app, ui),
        crate::app::Screen::Etats => etats::show(app, ui),
        crate::app::Screen::Cloture => cloture::show(app, ui),
        crate::app::Screen::Reglages => reglages::show(app, ui),
    }
}

pub fn placeholder(app: &mut App, ui: &mut egui::Ui, name: &str) {
    ui::page_header(ui, name, "Écran en cours de raccordement au moteur comptable.", |_ui| {});
    ui::card_plain(ui, |ui| {
        ui.label(
            egui::RichText::new(format!(
                "Le dossier {} est chargé et isolé. Cet écran sera complété dans la même tranche de livraison.",
                app.dossier.as_ref().map(|d| d.nom.as_str()).unwrap_or("—")
            ))
            .size(13.0)
            .color(ui::MUTED),
        );
    });
}

pub mod modals;
