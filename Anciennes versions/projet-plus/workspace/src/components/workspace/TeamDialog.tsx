"use client";

import { useEffect, useMemo, useState } from "react";
import {
  MEMBER_COLORS,
  memberInitials,
  uid,
  type Member,
  type Task,
} from "@/lib/workspace-data";
import { WIcon } from "./ws-icons";

/** A short, forgiving validation message for the people who lead the project. */
function clean(member: Member): Member {
  const name = member.name.trim() || "Sans nom";
  return {
    ...member,
    name,
    initials: (member.initials.trim() || memberInitials(name)).slice(0, 3).toUpperCase(),
    role: member.role.trim() || "Membre de l'équipe",
    email: member.email?.trim() || undefined,
  };
}

export function TeamDialog({
  open,
  members,
  leadId,
  tasks,
  onClose,
  onApply,
}: {
  open: boolean;
  members: Member[];
  leadId: string;
  tasks: Task[];
  onClose: () => void;
  onApply: (members: Member[], leadId: string) => void;
}) {
  const [draft, setDraft] = useState<Member[]>(members);
  const [lead, setLead] = useState(leadId);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setDraft(members.map((member) => ({ ...member })));
    setLead(leadId || members.find((member) => member.lead)?.id || members[0]?.id || "");
    setError(null);
  }, [open, members, leadId]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const counts = useMemo(() => {
    const map = new Map<string, number>();
    for (const task of tasks) {
      map.set(task.assignee, (map.get(task.assignee) ?? 0) + 1);
    }
    return map;
  }, [tasks]);

  if (!open) return null;

  const update = (index: number, patch: Partial<Member>) => {
    setDraft((current) =>
      current.map((member, position) =>
        position === index ? { ...member, ...patch } : member,
      ),
    );
    setError(null);
  };

  const add = () => {
    const color = MEMBER_COLORS[draft.length % MEMBER_COLORS.length];
    const member: Member = {
      id: uid("u"),
      name: "Nouveau membre",
      initials: "NM",
      role: "Membre de l'équipe",
      color,
    };
    setDraft((current) => [...current, member]);
    setError(null);
  };

  const remove = (index: number) => {
    if (draft.length <= 1) {
      setError("Gardez au moins une personne dans le projet.");
      return;
    }
    const removed = draft[index];
    const rest = draft.filter((_, position) => position !== index);
    setDraft(rest);
    if (lead === removed.id) {
      const next = rest.find((member) => member.lead) ?? rest[0];
      setLead(next.id);
    }
    setError(
      counts.get(removed.id)
        ? `Les tâches de ${removed.name} seront confiées au responsable principal.`
        : null,
    );
  };

  const save = () => {
    const cleaned = draft.map(clean);
    if (!cleaned.length) {
      setError("Gardez au moins une personne dans le projet.");
      return;
    }
    const main =
      cleaned.find((member) => member.id === lead) ??
      cleaned.find((member) => member.lead) ??
      cleaned[0];
    const normalised = cleaned.map((member) => ({
      ...member,
      lead: member.lead || member.id === main.id,
    }));
    onApply(normalised, main.id);
    onClose();
  };

  const leads = draft.filter((member) => member.lead || member.id === lead).length;

  return (
    <div
      className="pp-dialog-scrim team-scrim"
      role="dialog"
      aria-modal="true"
      aria-labelledby="pp-team-title"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="pp-dialog pp-team-dialog">
        <div className="pp-dialog-head">
          <div>
            <p className="pp-dialog-eyebrow">
              <WIcon name="users" size={13} /> Équipe &amp; responsables
            </p>
            <h2 id="pp-team-title">Personnaliser les responsables du projet</h2>
            <p className="pp-team-sub">
              Changez les noms, rôles, initiales et couleurs. Choisissez qui pilote le projet :
              cette personne apparaît en tête et reçoit les tâches orphelines.
            </p>
          </div>
          <button type="button" className="pp-dialog-close" aria-label="Fermer" onClick={onClose}>
            <WIcon name="close" size={18} />
          </button>
        </div>

        <div className="pp-team-summary">
          <span className="pp-team-summary-mark">
            <WIcon name="flag" size={16} />
          </span>
          <span>
            <strong>
              {draft.length} personne{draft.length > 1 ? "s" : ""} · {leads} responsable
              {leads > 1 ? "s" : ""}
            </strong>
            <small>
              Responsable principal :{" "}
              {draft.find((member) => member.id === lead)?.name ?? "à choisir"}
            </small>
          </span>
          <button type="button" className="pp-team-add" onClick={add}>
            <WIcon name="userPlus" size={15} />
            Ajouter une personne
          </button>
        </div>

        <div className="pp-team-list">
          {draft.map((member, index) => {
            const isLead = member.id === lead;
            const isResponsible = Boolean(member.lead) || isLead;
            return (
              <div
                className={`pp-team-row${isLead ? " is-lead" : ""}`}
                key={member.id}
              >
                <span
                  className="pp-team-avatar"
                  style={{ background: member.color }}
                  aria-hidden="true"
                >
                  {member.initials || memberInitials(member.name)}
                </span>

                <div className="pp-team-fields">
                  <div className="pp-team-line">
                    <label className="pp-team-field pp-team-field--name">
                      <span>Nom</span>
                      <input
                        value={member.name}
                        onChange={(event) => update(index, { name: event.target.value })}
                        placeholder="Prénom Nom"
                        aria-label={`Nom de la personne ${index + 1}`}
                      />
                    </label>
                    <label className="pp-team-field pp-team-field--initials">
                      <span>Initiales</span>
                      <input
                        value={member.initials}
                        maxLength={3}
                        onChange={(event) =>
                          update(index, { initials: event.target.value.toUpperCase() })
                        }
                        placeholder="CD"
                        aria-label={`Initiales de ${member.name || "la personne"}`}
                      />
                    </label>
                    <label className="pp-team-field pp-team-field--role">
                      <span>Rôle</span>
                      <input
                        value={member.role}
                        onChange={(event) => update(index, { role: event.target.value })}
                        placeholder="Chef de projet, designer…"
                        aria-label={`Rôle de ${member.name || "la personne"}`}
                      />
                    </label>
                  </div>
                  <div className="pp-team-line pp-team-line--lower">
                    <label className="pp-team-field pp-team-field--email">
                      <span>Courriel (facultatif)</span>
                      <input
                        type="email"
                        value={member.email ?? ""}
                        onChange={(event) => update(index, { email: event.target.value })}
                        placeholder="prenom.nom@exemple.fr"
                        aria-label={`Courriel de ${member.name || "la personne"}`}
                      />
                    </label>
                    <div className="pp-team-colors" role="group" aria-label={`Couleur de ${member.name}`}>
                      {MEMBER_COLORS.map((color) => (
                        <button
                          key={color}
                          type="button"
                          className={`pp-team-color${member.color === color ? " is-active" : ""}`}
                          style={{ background: color }}
                          aria-pressed={member.color === color}
                          aria-label={`Couleur ${color}`}
                          title={color}
                          onClick={() => update(index, { color })}
                        />
                      ))}
                    </div>
                  </div>
                </div>

                <div className="pp-team-side">
                  <label className={`pp-team-check${isResponsible ? " is-on" : ""}`}>
                    <input
                      type="checkbox"
                      checked={isResponsible}
                      onChange={(event) =>
                        update(index, { lead: event.target.checked })
                      }
                      aria-label={`${member.name} est responsable du projet`}
                    />
                    <span>
                      <WIcon name="star" size={13} />
                      Responsable
                    </span>
                  </label>
                  <button
                    type="button"
                    className={`pp-team-main${isLead ? " is-active" : ""}`}
                    aria-pressed={isLead}
                    onClick={() => setLead(member.id)}
                    title="Désigner comme responsable principal"
                  >
                    <WIcon name="flag" size={13} />
                    {isLead ? "Principal" : "Désigner principal"}
                  </button>
                  <span className="pp-team-count">
                    {counts.get(member.id) ?? 0} tâche{(counts.get(member.id) ?? 0) > 1 ? "s" : ""}
                  </span>
                  <button
                    type="button"
                    className="pp-team-remove"
                    aria-label={`Retirer ${member.name}`}
                    title="Retirer cette personne"
                    onClick={() => remove(index)}
                  >
                    <WIcon name="trash" size={14} />
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        {error && (
          <p className="pp-team-note" role="status">
            <WIcon name="info" size={14} />
            {error}
          </p>
        )}

        <div className="pp-dialog-actions pp-team-actions">
          <span className="pp-team-hint">
            <WIcon name="lock" size={13} />
            Enregistré avec le projet, sur cet ordinateur comme sur le serveur.
          </span>
          <button type="button" className="ws-btn ws-btn--ghost" onClick={onClose}>
            Annuler
          </button>
          <button type="button" className="ws-btn ws-btn--primary" onClick={save}>
            <WIcon name="check" size={15} />
            Enregistrer l&apos;équipe
          </button>
        </div>
      </div>
    </div>
  );
}
