use serde_json::Value;
use crate::model::*;

const MAX_BACKUP_BYTES: usize = 32 * 1024 * 1024;

pub struct ImportedProject {
    pub project: Workspace,
    pub people: Vec<Person>,
    pub gestion: GestionDb,
}

fn field<'a>(item: &'a Value, key: &str) -> &'a str {
    item[key].as_str().unwrap_or_default()
}

fn value(item: &Value, key: &str) -> String {
    field(item, key).to_owned()
}

fn entries<'a>(item: &'a Value, key: &str) -> &'a [Value] {
    item[key].as_array().map(Vec::as_slice).unwrap_or_default()
}

fn qualified(project_id: &str, id: &str) -> String {
    if id.is_empty() { String::new() } else { format!("{project_id}-{id}") }
}

fn object_id(item: &Value, prefix: &str) -> String {
    match field(item, "id") {
        "" => new_id(prefix),
        id => id.to_owned(),
    }
}

fn choose_id<T>(selection: &str, items: &[T], id: impl Fn(&T) -> &str) -> String {
    items.iter().find(|item| id(item) == selection).or_else(|| items.first())
        .map(|item| id(item).to_owned()).unwrap_or_default()
}

fn task(item: &Value, project_id: &str, people: &[Value]) -> Task {
    let gp = &item["gp"];
    let mut t = Task::new(Status::from_key(field(item, "status")));
    t.id = object_id(item, "t");
    t.title = value(item, "title");
    t.priority = Priority::from_label(field(item, "priority"));
    let assignee = field(item, "assignee");
    t.assignee = if people.iter().any(|person| field(person, "id") == assignee) {
        qualified(project_id, assignee)
    } else { assignee.into() };
    t.tag = value(item, "tag");
    t.start = value(item, "start");
    t.end = value(item, "end");
    t.progress = item["progress"].as_i64().unwrap_or_default().clamp(0, 100) as i32;
    t.budget = item["budget"].as_i64().unwrap_or_default();
    t.deps = entries(item, "deps").iter().filter_map(Value::as_str).map(str::to_owned).collect();
    t.parent = value(item, "parent");
    t.notes = value(item, "notes");
    t.updated_at = item["updatedAt"].as_i64().unwrap_or_else(now_ms);
    t.attachments = entries(item, "attachments").iter().filter_map(|a| {
        let id = a["refId"].as_str().or(a["id"].as_str())?;
        Some(Attachment { kind: AttachKind::from_key(field(a, "kind")), id: id.into() })
    }).collect();
    t.gp = GpLink { client: value(gp, "client"), produit: value(gp, "produit"), devis: value(gp, "devis"), url: value(gp, "url") };
    t.client_id = qualified(project_id, field(item, "clientId"));
    t.product_id = qualified(project_id, field(item, "productId"));
    t.quote_id = qualified(project_id, field(item, "quoteId"));
    t
}

fn page(item: &Value) -> Page {
    let body = item["body"].as_str().map(str::to_owned)
        .unwrap_or_else(|| html2md::parse_html(field(item, "html")));
    Page {
        id: object_id(item, "p"), title: value(item, "title"), emoji: value(item, "emoji"),
        updated_at: item["updatedAt"].as_i64().unwrap_or_else(now_ms), body,
    }
}

fn deck(item: &Value) -> Deck {
    let slides: Vec<_> = entries(item, "slides").iter().map(|slide| {
        let body = if field(slide, "body").is_empty() { value(slide, "alt") } else { value(slide, "body") };
        Slide {
            id: object_id(slide, "s"), layout: value(slide, "layout"),
            title: value(slide, "title"), notes: value(slide, "notes"), body,
        }
    }).collect();
    let selected_slide_id = choose_id(field(item, "selectedSlideId"), &slides, |slide| &slide.id);
    Deck {
        id: object_id(item, "d"), title: value(item, "title"), theme: value(item, "theme"), slides,
        selected_slide_id, updated_at: item["updatedAt"].as_i64().unwrap_or_else(now_ms),
        transition: item["transition"].as_str().unwrap_or("fade").into(),
    }
}

fn feed_item(item: &Value) -> FeedItem {
    let status = match field(item, "status") {
        "kept" => Curation::Retenu,
        "reading" => Curation::AExplorer,
        "archived" => Curation::Ecarte,
        "inbox" => Curation::AQualifier,
        status => Curation::from_key(status),
    };
    FeedItem {
        id: object_id(item, "item"), title: value(item, "title"),
        link: item["link"].as_str().unwrap_or(field(item, "url")).into(),
        summary: item["summary"].as_str().unwrap_or(field(item, "excerpt")).into(),
        published: item["published"].as_str().unwrap_or(field(item, "publishedAt")).into(),
        status, score: item["score"].as_i64().or(item["relevance"].as_i64()).unwrap_or(0) as i32,
        note: item["note"].as_str().unwrap_or(field(item, "notes")).into(),
        added_at: item["createdAt"].as_i64().unwrap_or_else(now_ms),
    }
}

fn gestion(root: &Value, id: &str) -> GestionDb {
    GestionDb {
        clients: entries(root, "clients").iter().map(|client| CrmClient {
            id: qualified(id, &object_id(client, "c")), name: value(client,"name"), contact: value(client,"contact"),
            email: value(client,"email"), phone: value(client,"phone"), city: value(client,"city"),
            segment: value(client,"segment"), color: value(client,"color"),
        }).collect(),
        products: entries(root, "products").iter().map(|product| CrmProduct {
            id: qualified(id, &object_id(product, "pr")), name: value(product,"name"), category: value(product,"category"),
            unit: value(product,"unit"), description: value(product,"description"),
            price: product["price"].as_f64().unwrap_or_default(),
        }).collect(),
        quotes: entries(root, "quotes").iter().map(|quote| CrmQuote {
            id: qualified(id, &object_id(quote, "q")), number: value(quote,"number"),
            client_id: qualified(id, field(quote,"clientId")), project_id: id.into(), title: value(quote,"title"),
            status: QuoteStatus::from_key(field(quote,"status")), date: value(quote,"date"),
            valid_until: value(quote,"validUntil"), notes: value(quote,"notes"),
            lines: entries(quote,"lines").iter().map(|line| QuoteLine {
                id: object_id(line,"ql"), product_id: qualified(id, field(line,"productId")), label: value(line,"label"),
                qty: line["qty"].as_i64().unwrap_or_default(), unit_price: line["unitPrice"].as_f64().unwrap_or_default(),
                discount: line["discount"].as_f64().unwrap_or_default(),
            }).collect(),
        }).collect(),
        ..GestionDb::default()
    }
}

pub fn import_json(text: &str) -> Result<ImportedProject, String> {
    if text.len() > MAX_BACKUP_BYTES { return Err("La copie JSON dépasse 32 Mo.".into()); }
    let root: Value = serde_json::from_str(text.trim_start_matches('\u{feff}'))
        .map_err(|_| "Le fichier JSON est illisible.")?;
    let name = field(&root, "projectName").trim();
    if name.is_empty() || !root["tasks"].is_array() {
        return Err("Ce fichier JSON ne contient pas une sauvegarde Projet Plus.".into());
    }
    let mut project = blank_workspace(name);
    let id = project.id.clone();
    let old_people = entries(&root, "members");
    project.project_description = value(&root, "projectDescription");
    let manager = root["leadId"].as_str().unwrap_or(field(&root, "manager"));
    if !manager.is_empty() {
        project.manager_id = if old_people.iter().any(|p| field(p, "id") == manager) { qualified(&id, manager) } else { manager.into() };
    }
    project.client_id = qualified(&id, field(&root, "clientId"));
    project.client_name = value(&root, "client");
    project.reference = value(&root, "reference");
    project.gp_url = value(&root, "gestionPlusUrl");
    project.tasks = entries(&root, "tasks").iter().filter(|item| item.is_object()).map(|item| task(item, &id, old_people)).collect();
    project.pages = entries(&root, "pages").iter().filter(|item| item.is_object()).map(page).collect();
    project.selected_page_id = choose_id(field(&root, "selectedPageId"), &project.pages, |page| &page.id);
    project.formulas = entries(&root, "formulas").iter().map(|formula| Formula {
        id: object_id(formula,"f"), name: value(formula,"name"),
        expression: value(formula,"expression"), format: value(formula,"format"),
    }).collect();
    project.decks = entries(&root, "decks").iter().map(deck).collect();
    project.selected_deck_id = choose_id(field(&root, "selectedDeckId"), &project.decks, |deck| &deck.id);
    project.watch_objective = value(&root, "watchObjective");
    project.watch_cadence = value(&root, "watchCadence");
    let old_items = entries(&root, "watchItems");
    project.feeds = entries(&root, "feeds").iter().chain(entries(&root, "watchFeeds")).map(|item| {
        let id = object_id(item,"fl");
        let items = entries(item,"items").iter().chain(old_items.iter().filter(|record| field(record,"feedId") == id))
            .map(feed_item).collect();
        Feed {
            id, title: item["title"].as_str().unwrap_or(field(item, "name")).into(),
            url: value(item,"url"), category: value(item,"category"), last_sync: item["lastSync"].as_i64().unwrap_or_default(),
            last_error: String::new(), items,
        }
    }).collect();
    project.selected_feed_id = choose_id("", &project.feeds, |feed| &feed.id);
    let people = old_people.iter().map(|person| Person {
        id: qualified(&id,&object_id(person,"u")), name: value(person,"name"), role: value(person,"role"),
        initials: person["initials"].as_str().map(str::to_owned).unwrap_or_else(|| initials(field(person,"name"))),
        color: person["color"].as_str().unwrap_or("#d8d3f0").into(),
    }).collect();
    Ok(ImportedProject { project, people, gestion: gestion(&root, &id) })
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn imports_native_json_and_keeps_gantt_steps() {
        let mut ws = blank_workspace("Projet sauvegardé");
        let mut step = Task::new(Status::Todo);
        step.parent = "parent".into();
        ws.tasks.push(step);
        let imported = import_json(&export_json(&ws)).unwrap();
        assert_eq!(imported.project.project_name, ws.project_name);
        assert_eq!(imported.project.tasks[0].parent, "parent");
        assert_eq!(imported.project.pages[0].body, ws.pages[0].body);
    }
    #[test]
    fn migrates_old_browser_projects() {
        let source = r#"{"projectName":"Un projet","tasks":[{"id":"t1","assignee":"u1","title":"Cadrage","clientId":"c1","attachments":[{"kind":"doc","refId":"d1","id":"a1"}]}],"pages":[{"id":"d1","title":"Compte rendu","html":"<h2>Réunion</h2><p>Décision &amp; actions</p>"}],"members":[{"id":"u1","name":"Équipe"}],"clients":[{"id":"c1","name":"Client exemple"}],"leadId":"u1"}"#;
        let imported = import_json(source).unwrap();
        let task = &imported.project.tasks[0];
        assert_eq!(task.assignee, imported.people[0].id);
        assert_eq!(task.client_id, imported.gestion.clients[0].id);
        assert_eq!(task.attachments[0].id, "d1");
        assert!(imported.project.pages[0].body.contains("Décision & actions"));
        assert!(import_json("{\"dossiers\":[]}").is_err());
    }
}
